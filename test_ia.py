import json, os, urllib.request, urllib.error

env = {}
for chemin in (".env", "backend/.env"):
    if os.path.exists(chemin):
        for ligne in open(chemin, encoding="utf-8"):
            if "=" in ligne and not ligne.strip().startswith("#"):
                k, v = ligne.strip().split("=", 1)
                env[k] = v
        print("Fichier lu :", chemin)

cle = env.get("AI_API_KEY", "")
modele = env.get("AI_MODEL", "")
base = env.get("AI_BASE_URL", "").rstrip("/")
print("Clé : longueur", len(cle), "| commence par", cle[:7],
      "| guillemets/espaces :", cle != cle.strip().strip('"').strip("'"))
print("Modèle :", repr(modele))
print("Base :", repr(base))

req = urllib.request.Request(
    base + "/chat/completions",
    data=json.dumps({"model": modele, "max_tokens": 5,
                     "messages": [{"role": "user", "content": "Bonjour"}]}).encode(),
    headers={"Content-Type": "application/json", "Authorization": "Bearer " + cle},
)
try:
    r = urllib.request.urlopen(req, timeout=30)
    print("SUCCÈS", r.status)
except urllib.error.HTTPError as e:
    print("ERREUR HTTP", e.code, e.read().decode()[:400])
except Exception as e:
    print("ERREUR RÉSEAU", e)