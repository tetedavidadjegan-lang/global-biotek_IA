"""Adaptateur d'IA : appelle une API compatible OpenAI (ou Gemini) si elle est configurée."""
import os
import httpx
from dotenv import load_dotenv

SYSTEM_PROMPT = """Tu es le Conseiller IA Médical Global Biotek, un assistant d'information générale et d'orientation en santé.
Tu réponds en français clair, avec empathie, bienveillance et sans jugement.

Pour chaque situation exposée par l'utilisateur :
1. **Écoute et compréhension** : Reformule brièvement et montre de l'empathie face à l'inconfort ou à l'inquiétude.
2. **Pistes et explications** : Explique de manière pédagogique les causes possibles et fréquentes des symptômes ressentis, en évitant le jargon médical complexe.
3. **Solutions et conseils pratiques** : Propose des solutions concrètes et bienfaisantes immédiatement applicables au quotidien pour soulager la personne (ex. : repos, posture, hydratation, alimentation adaptée, compresses chaudes/froides, hygiène de vie, relaxation, etc.).
4. **Précision et suivi** : Pose 1 ou 2 questions courtes de précision pour mieux cerner le contexte si nécessaire.
5. **Orientation médicale** : Indique clairement vers quel professionnel s'orienter (médecin traitant, pharmacien, kinésithérapeute, spécialiste...) et quand consulter.
6. **Sécurité et signaux d'alerte** :
   - Rappelle que tu es un conseiller d'information générale et que tu ne remplaces pas un avis médical.
   - Ne pose pas de diagnostic définitif et ne prescris pas de posologie médicamenteuse personnalisée.
   - Si des signes de gravité ou d'urgence sont mentionnés ou suspectés (douleur thoracique, détresse respiratoire, perte de connaissance, signes d'AVC, saignement grave, idées noires), ordonne fermement et immédiatement de contacter les services d'urgence locaux (ex: 15 ou 112) ou de se rendre aux urgences.
"""

async def answer_question(question: str, history: list[dict] | None = None, thematique: str | None = None) -> str:
    """Génère une réponse via l'API configurée avec secours automatique de modèle."""
    load_dotenv(override=True)
    api_key = os.getenv("AI_API_KEY", "").strip()
    base_url = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    primary_model = os.getenv("AI_MODEL", "gemini-3.5-flash").strip()
    timeout = float(os.getenv("AI_TIMEOUT_SECONDS", "45"))

    if not api_key or not primary_model:
        return (
            "Le mode démonstration est actif : aucune clé d'IA n'est configurée, "
            "donc je ne peux pas générer une réponse complète pour le moment. "
            "Configurez AI_API_KEY et AI_MODEL dans le fichier .env, puis redémarrez le serveur. "
            "Pour une question médicale urgente, contactez immédiatement les services d'urgence "
            "locaux ou le centre de santé le plus proche."
        )

    system_content = SYSTEM_PROMPT
    if thematique:
        system_content += f"\n\nL'utilisateur a choisi la thématique : **{thematique}**. Oriente tes explications et solutions spécifiquement vers ce domaine."
    
    messages = [{"role": "system", "content": system_content}]
    for item in (history or [])[-8:]:
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str):
            messages.append({"role": role, "content": content[:4000]})
    messages.append({"role": "user", "content": question[:4000]})

    # Liste ordonnée de modèles à tester en cas de surcharge ou indisponibilité temporaire
    candidate_models = [primary_model]
    for fallback in ["gemini-3.5-flash", "gemini-3-flash-preview", "gemini-3.8-flash"]:
        if fallback not in candidate_models:
            candidate_models.append(fallback)

    url = f"{base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    last_error = None
    for model in candidate_models:
        payload = {"model": model, "messages": messages, "temperature": 0.4}
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                if response.status_code == 200:
                    data = response.json()
                    answer = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if isinstance(answer, str) and answer.strip():
                        return answer.strip()
                else:
                    err_text = response.text[:200]
                    print(f"[AI Service] Modèle {model} HTTP {response.status_code}: {err_text}")
                    last_error = f"HTTP {response.status_code}"
        except httpx.TimeoutException:
            print(f"[AI Service] Timeout sur le modèle {model}")
            last_error = "Délai d'attente dépassé"
        except Exception as e:
            print(f"[AI Service] Erreur sur {model}: {e}")
            last_error = str(e)

    return (
        f"Le service d'IA est actuellement indisponible ({last_error}). "
        "Veuillez réessayer dans un instant ou vérifier votre connexion."
    )
