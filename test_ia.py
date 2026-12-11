"""Script de diagnostic autonome pour tester la connexion directe à l'API IA (Google Gemini).

Ce script permet de tester la validité de la clé API sans avoir besoin de lancer
le serveur FastAPI complet ni d'installer des dépendances supplémentaires.
"""
import json
import os
import urllib.error
import urllib.request


def load_env_variables() -> dict[str, str]:
    """Lit manuellement les fichiers .env pour récupérer les paramètres sans dépendance externe."""
    env = {}
    for chemin in (".env", "backend/.env"):
        if os.path.exists(chemin):
            with open(chemin, encoding="utf-8") as f:
                for ligne in f:
                    if "=" in ligne and not ligne.strip().startswith("#"):
                        k, v = ligne.strip().split("=", 1)
                        env[k] = v
            print("Fichier de configuration lu :", chemin)
    return env


def test_ia_connection() -> None:
    """Envoie une requête minimale de test à l'API du modèle de langage."""
    env = load_env_variables()
    cle = env.get("AI_API_KEY", "")
    modele = env.get("AI_MODEL", "")
    base = env.get("AI_BASE_URL", "").rstrip("/")

    print("--- Diagnostic Configuration IA ---")
    print("Clé API : configurée =", bool(cle), "| longueur =", len(cle))
    print("Modèle configuré :", repr(modele))
    print("URL de base :", repr(base))
    print("-----------------------------------")

    # Préparation de la requête HTTP brute (compatible OpenAI / Gemini)
    url = f"{base}/chat/completions"
    payload = {
        "model": modele,
        "max_tokens": 5,
        "messages": [{"role": "user", "content": "Bonjour"}]
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cle}"
    }

    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers)
    
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"✅ SUCCÈS ! Code HTTP {r.status} : la clé API et le modèle sont valides et opérationnels.")
    except urllib.error.HTTPError as e:
        print(f"❌ ERREUR HTTP {e.code} :", e.read().decode("utf-8", errors="ignore")[:400])
    except Exception as e:
        print("❌ ERREUR RÉSEAU :", e)


if __name__ == "__main__":
    test_ia_connection()
