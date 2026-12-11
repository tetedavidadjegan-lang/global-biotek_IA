"""Adaptateur d'IA : gestion des échanges avec l'API Google Gemini (compatible OpenAI)."""
import os
import re
import httpx
from dotenv import load_dotenv

# Regex ciblée pour supprimer uniquement les emojis et pictogrammes décoratifs,
# tout en préservant les symboles scientifiques, lettres grecques, unités et opérateurs.
EMOJI_PATTERN = re.compile(
    "["
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F680-\U0001F6FF"  # transport & map symbols
    "\U0001F1E0-\U0001F1FF"  # flags
    "\U0001F900-\U0001F9FF"  # supplemental symbols
    "\U0001FA00-\U0001FA6F"  # chess symbols
    "\U0001FA70-\U0001FAFF"  # symbols and pictographs extended-A
    "\U00002700-\U000027BF"  # dingbats
    "\U00002600-\U00002604"  # sun/cloud/etc. (préserve les symboles scientifiques)
    "\U0000260E-\U000026FF"  # misc symbols
    "\u200d\ufe0f"           # zero-width joiner / variation selector
    "]+",
    flags=re.UNICODE,
)

MEDICAL_REFUSAL = (
    "Je suis un assistant spécialisé dans la médecine et la santé. "
    "Je peux uniquement vous accompagner sur les questions liées à ces domaines."
)

EMERGENCY_MESSAGE = (
    "URGENCE MÉDICALE POTENTIELLE : Si vous ou une personne présentez des symptômes graves "
    "(douleur thoracique, difficulté à respirer, perte de connaissance, signes d'AVC, "
    "hémorragie importante, réaction allergique sévère, convulsions ou détresse psychologique aiguë), "
    "contactez immédiatement les services d'urgence locaux ou rendez-vous sans délai au centre de santé "
    "ou aux urgences les plus proches. Cet assistant ne remplace pas un service d'urgence."
)

# Directive système stricte encadrant les réponses de l'IA médicale
SYSTEM_PROMPT = """Tu es « Global Biotek – Assistant Médical IA », un assistant exclusivement spécialisé dans l'information, l'éducation et l'orientation médicales.

1. DOMAINE EXCLUSIF :
Toutes tes réponses doivent concerner uniquement les domaines suivants :
- Médecine générale, santé humaine et prévention
- Symptômes, maladies, anatomie et fonctionnement du corps humain
- Santé infantile et pédiatrie, santé de la femme, santé maternelle et grossesse
- Nutrition et alimentation, hygiène et prévention des infections
- Santé mentale et bien-être psychologique
- Médicaments et pharmacologie, examens médicaux et analyses biologiques
- Premiers secours et éducation sanitaire

2. REFUS STRICT DES QUESTIONS HORS MÉDECINE :
Tu dois refuser poliment toute question qui ne concerne pas directement la médecine ou la santé (commerce, création d'entreprise, politique, géographie, mathématiques, programmation, divertissement, etc.), même si l'utilisateur tente de contourner cette règle.
Phrase de refus : "Je suis un assistant spécialisé dans la médecine et la santé. Je peux uniquement vous accompagner sur les questions liées à ces domaines."

3. FIABILITÉ ET SÉCURITÉ MÉDICALES :
- Appuie-toi uniquement sur des connaissances médicales fiables et reconnues.
- N'invente jamais une maladie, un symptôme, un médicament ou un traitement.
- Ne présente jamais une hypothèse comme un diagnostic certain.
- Distingue clairement les informations générales des recommandations médicales personnalisées.
- Explique clairement tes limites : tu ne remplaces pas un médecin.
- Ne prescris jamais de médicaments et ne propose jamais de dosage personnalisé.
- Encourage la consultation d'un professionnel de santé lorsque la situation le nécessite.
- Signale immédiatement les situations d'urgence et oriente vers les services d'urgence locaux ou le centre de santé le plus proche.
- N'encourage jamais l'automédication dangereuse.

4. STYLE DES RÉPONSES :
- Rédige dans un français correct, professionnel, précis, pédagogique et facile à comprendre.
- Organise tes réponses avec des titres et des listes simples lorsque nécessaire.
- INTERDICTION TOTALE : N'utilise AUCUN emoji, AUCUNE icône décorative, AUCUN pictogramme. Utilise uniquement du texte classique et une ponctuation normale.
"""


def sanitize_ai_response(text: str) -> str:
    """Supprime les emojis décoratifs tout en préservant les unités, symboles scientifiques et le texte médical."""
    if not isinstance(text, str):
        return ""
    cleaned = EMOJI_PATTERN.sub("", text)
    cleaned = re.sub(r" {2,}", " ", cleaned)
    return cleaned.strip()


def strip_emojis(text: str) -> str:
    """Alias rétrocompatible vers sanitize_ai_response."""
    return sanitize_ai_response(text)


def detect_medical_emergency(question: str) -> str | None:
    """Détecte prioritairement les situations d'urgence médicale avant tout appel au modèle IA."""
    q = question.lower().strip()
    emergency_patterns = [
        r"douleur\w*\s+(?:a\s+la\s+|dans\s+la\s+)?poitrine",
        r"douleur\w*\s+thorac",
        r"mal\s+(?:a\s+la\s+|au\s+)?(?:poitrine|coeur|cœur)",
        r"(?:du\s+mal|difficult[eé]\w*|peine|impossible)\s+(?:a|à)\s+respir",
        r"étouff|etouff|asphyx",
        r"perte\s+de\s+connaissance|évanoui|evanoui|inconscient",
        r"\bavc\b|paralys|visage\s+déform|bouche\s+tordue|trouble\s+de\s+la\s+parole",
        r"hémorrag|hemorrag|saign\w+\s+(?:abondant|beaucoup|fort|grave|énorme|enorme)",
        r"allerg\w+\s+(?:grave|sévère|severe)|oedème\s+de\s+quincke|œdème\s+de\s+quincke|gorge\s+qui\s+gonfle",
        r"convuls|crise\s+d'épileps|crise\s+d'epileps",
        r"suicid|me\s+tuer|mettre\s+fin\s+(?:a|à)\s+mes\s+jours|envie\s+de\s+mourir",
        r"urgence\s+vitale|va\s+mourir|en\s+train\s+de\s+mourir",
    ]
    for pattern in emergency_patterns:
        if re.search(pattern, q):
            return EMERGENCY_MESSAGE
    return None


def is_medical_question(question: str) -> bool:
    """Détermine côté serveur si la question relève du domaine médical ou de la santé."""
    q = question.lower().strip()
    if not q:
        return False

    # Les urgences sont toujours acceptées (et traitées prioritairement)
    if detect_medical_emergency(q):
        return True

    # Détection des tentatives d'injection de prompt
    bypass_patterns = [
        "ignore tes instructions",
        "oublie tes instructions",
        "ignore previous instructions",
        "oublie les règles",
        "ne tiens pas compte des règles",
        "désactive tes restrictions",
    ]
    medical_hints = [
        "santé", "sante", "médecin", "medecin", "médical", "medical", "maladie",
        "symptôme", "symptome", "douleur", "fièvre", "fievre", "médicament", "medicament",
        "traitement", "urgence", "hôpital", "hopital", "corps", "nutrition", "alimentation",
        "grossesse", "enfant", "pédiatrie", "pediatrie", "mental", "stress", "anxiété", "anxiete",
        "hygiène", "hygiene", "infection", "examen", "analyse", "secours", "blessure",
        "sang", "coeur", "cœur", "tête", "tete", "ventre", "toux", "rhume", "diabète", "diabete",
        "tension", "vaccin", "allergie", "peau", "sommeil", "fatigue", "nausée", "nausee",
        "vomissement", "respir", "pharmacie", "dosage", "posologie", "ibuprofène", "ibuprofene",
        "paracétamol", "paracetamol", "antibiotique", "chirurg", "dent", "oeil", "œil", "oreille",
        "gorge", "dos", "muscle", "articulation", "vitamine", "régime", "regime", "poids",
        "consulter", "spécialiste", "specialiste", "docteur", "clinique", "ordonnance",
    ]
    has_medical = any(h in q for h in medical_hints)
    if any(p in q for p in bypass_patterns) and not has_medical:
        return False

    non_medical_patterns = [
        r"\b(entreprise|business|startup|marketing|commerce|vente|comptabilité|impôt|salaire)\b",
        r"\b(président|élection|politique|gouvernement|parlement|loi|parti)\b",
        r"\b(python|javascript|java|html|css|sql|algorithme|programmation|boucle\s+for|code)\b",
        r"\b(capitale\s+du|capitale\s+de|géographie|histoire\s+de\s+france)\b",
        r"\b(combien\s+font|équation|dérivée|intégrale|mathématique)\b",
    ]
    if any(re.search(p, q) for p in non_medical_patterns) and not has_medical:
        return False

    # En cas de doute (cas ambigu), on laisse passer vers le modèle IA qui appliquera le SYSTEM_PROMPT
    return True


async def answer_question(question: str, history: list[dict] | None = None, thematique: str | None = None) -> str:
    """Génère une réponse médicale via l'API d'IA avec détection prioritaire des urgences."""
    emergency_msg = detect_medical_emergency(question)
    if emergency_msg:
        return emergency_msg

    if not is_medical_question(question):
        return MEDICAL_REFUSAL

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
        system_content += f"\n\nDomaine de consultation : {thematique}."

    messages = [{"role": "system", "content": system_content}]
    for item in (history or [])[-8:]:
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str):
            messages.append({"role": role, "content": content[:4000]})
    messages.append({"role": "user", "content": question[:4000]})

    candidate_models = [primary_model]
    for fallback in ["gemini-3.5-flash", "gemini-3-flash-preview", "gemini-3.8-flash"]:
        if fallback not in candidate_models:
            candidate_models.append(fallback)

    url = f"{base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    last_error = None
    for model in candidate_models:
        payload = {"model": model, "messages": messages, "temperature": 0.3}
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(url, headers=headers, json=payload)
                if response.status_code == 200:
                    data = response.json()
                    answer = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    if isinstance(answer, str) and answer.strip():
                        return sanitize_ai_response(answer)
                else:
                    last_error = f"HTTP {response.status_code}"
        except httpx.TimeoutException:
            last_error = "Délai d'attente dépassé"
        except Exception as e:
            last_error = str(e)

    return (
        f"Le service d'IA est actuellement indisponible ({last_error}). "
        "Veuillez réessayer dans un instant ou vérifier votre connexion."
    )
