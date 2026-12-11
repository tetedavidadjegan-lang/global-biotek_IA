"""Point d'entrée FastAPI du Conseiller IA Médical Global Biotek.

Ce fichier gère l'API REST complète :
- Initialisation et migration de la base SQLite
- Gestion des utilisateurs (inscription, connexion, jetons JWT)
- Gestion des thématiques médicales
- Contrôle strict du quota journalier (10 questions max par jour)
- Routage du chat et persistance des messages
"""
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.security import hash_password, verify_password, create_access_token, read_access_token
from backend.ai_service import (
    MEDICAL_REFUSAL,
    answer_question,
    detect_medical_emergency,
    is_medical_question,
    sanitize_ai_response,
)

# Chargement des variables d'environnement
load_dotenv()

# Chemins absolus vers la racine, l'interface HTML et la base SQLite
ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend" / "index.html"
DB_PATH = Path(os.getenv("DATABASE_PATH", "data/global_biotek.db"))
if not DB_PATH.is_absolute():
    DB_PATH = ROOT / DB_PATH
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# Instanciation de l'application FastAPI
app = FastAPI(
    title=os.getenv("APP_NAME", "Global Biotek – Assistant Médical IA"),
    version="1.0.0",
    description="Assistant exclusivement spécialisé dans l'information, l'éducation et l'orientation médicales."
)

# Limite journalière de questions posées par utilisateur (défaut : 10)
MAX_QUESTIONS_PER_DAY = int(os.getenv("MAX_QUESTIONS_PER_DAY", "10"))


def connect_db() -> sqlite3.Connection:
    """Ouvre une connexion à la base de données SQLite locale.
    
    Retourne :
        sqlite3.Connection : Objet de connexion avec row_factory configuré en Row
                             pour permettre l'accès aux colonnes par leur nom.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Initialise la structure de la base de données SQLite et applique les migrations automatiques.
    
    Tables créées :
        - users : identifiant, nom, téléphone (unique), empreinte du mot de passe
        - messages : historique des échanges (utilisateur et assistant) avec thématique
        - thematiques : catalogue des domaines de santé (Médecine générale, Nutrition, etc.)
    """
    with connect_db() as conn:
        # 1. Table des utilisateurs
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nom TEXT NOT NULL,
            telephone TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")

        # 2. Table des messages
        conn.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user','assistant')),
            content TEXT NOT NULL,
            thematique TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )""")

        # Migration automatique : ajoute la colonne 'thematique' si elle manquait dans une ancienne version
        cols = [col[1] for col in conn.execute("PRAGMA table_info(messages)").fetchall()]
        if "thematique" not in cols:
            conn.execute("ALTER TABLE messages ADD COLUMN thematique TEXT")

        # 3. Table des thématiques médicales
        conn.execute("""CREATE TABLE IF NOT EXISTS thematiques (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nom TEXT NOT NULL UNIQUE,
            description TEXT,
            icone TEXT DEFAULT '🏥',
            is_default INTEGER NOT NULL DEFAULT 1
        )""")

        # Les anciennes thématiques restent conservées : aucune donnée ne doit être
        # supprimée automatiquement lors de l'initialisation.

# Initialisation de la base dès le chargement du module
init_db()


# --- Modèles de validation des requêtes (Pydantic) ---

class RegisterIn(BaseModel):
    """Données requises pour l'inscription d'un nouvel utilisateur."""
    nom: str = Field(min_length=2, max_length=80, description="Nom complet de l'utilisateur")
    telephone: str = Field(min_length=6, max_length=24, description="Numéro de téléphone unique")
    mot_de_passe: str = Field(min_length=8, max_length=128, description="Mot de passe sécurisé (8 car. min)")


class LoginIn(BaseModel):
    """Données requises pour la connexion."""
    telephone: str = Field(min_length=6, max_length=24, description="Numéro de téléphone du compte")
    mot_de_passe: str = Field(min_length=8, max_length=128, description="Mot de passe du compte")


class ChatIn(BaseModel):
    """Données reçues lors de l'envoi d'une question dans le chat."""
    question: str = Field(min_length=1, max_length=4000, description="Texte de la question médicale")
    thematique: str | None = Field(default=None, max_length=120, description="Thématique médicale optionnelle")


class ThematiqueIn(BaseModel):
    """Ancien modèle conservé uniquement pour la compatibilité technique de l'API obsolète."""
    nom: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    icone: str | None = Field(default=None, max_length=10)


# --- Dépendances et fonctions utilitaires ---

def current_user(authorization: Annotated[str | None, Header()] = None) -> dict:
    """Dépendance FastAPI : valide le jeton JWT et retourne l'utilisateur connecté.
    
    Paramètres :
        authorization (str | None) : En-tête HTTP 'Authorization: Bearer <jeton>'.
        
    Lève :
        HTTPException(401) : Si le jeton est manquant, invalide, expiré ou si l'utilisateur n'existe plus.
        
    Retourne :
        dict : Dictionnaire contenant les informations du compte {'id': int, 'nom': str, 'telephone': str}.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Connectez-vous pour continuer.")
    
    token = authorization.split(" ", 1)[1].strip()
    user_id = read_access_token(token)
    if not user_id:
        raise HTTPException(status_code=401, detail="Session invalide ou expirée.")
        
    with connect_db() as conn:
        user = conn.execute("SELECT id, nom, telephone FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        raise HTTPException(status_code=401, detail="Compte introuvable.")
        
    return dict(user)


def get_user_question_count_today(user_id: int) -> int:
    """Calcule le nombre de questions posées par un utilisateur durant la journée en cours.
    
    Paramètres :
        user_id (int) : Identifiant numérique de l'utilisateur.
        
    Retourne :
        int : Nombre total de messages avec role='user' enregistrés à la date du jour.
    """
    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with connect_db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) as total FROM messages WHERE user_id=? AND role='user' AND strftime('%Y-%m-%d', created_at)=?",
            (user_id, today_utc)
        ).fetchone()
        return row["total"] if row else 0


# --- Endpoints de l'application ---

@app.get("/", summary="Affichage de l'interface web")
def home():
    """Renvoie le fichier HTML complet du frontend."""
    if not FRONTEND.exists():
        raise HTTPException(status_code=404, detail="Interface frontend introuvable.")
    return FileResponse(FRONTEND)


@app.get("/api/health", summary="Vérification de l'état du serveur")
def health():
    """Sonde de santé simple indiquant que le serveur fonctionne correctement."""
    return {"ok": True, "app": app.title}


@app.post("/api/auth/inscription", status_code=201, summary="Création d'un nouveau compte")
def register(data: RegisterIn):
    """Inscrit un nouvel utilisateur, hache son mot de passe et génère un jeton JWT."""
    nom = data.nom.strip()
    telephone = "".join(data.telephone.split())
    if not nom or not telephone:
        raise HTTPException(status_code=422, detail="Nom et téléphone obligatoires.")
        
    with connect_db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE telephone=?", (telephone,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Ce numéro est déjà inscrit.")
            
        cursor = conn.execute(
            "INSERT INTO users(nom, telephone, password_hash) VALUES(?,?,?)",
            (nom, telephone, hash_password(data.mot_de_passe))
        )
        user_id = str(cursor.lastrowid)
        
    return {
        "message": "Compte créé avec succès.",
        "access_token": create_access_token(user_id),
        "token_type": "bearer"
    }


@app.post("/api/auth/connexion", summary="Connexion d'un utilisateur")
def login(data: LoginIn):
    """Vérifie les identifiants de l'utilisateur et délivre un jeton JWT valide 24h."""
    telephone = "".join(data.telephone.split())
    with connect_db() as conn:
        user = conn.execute("SELECT id, password_hash FROM users WHERE telephone=?", (telephone,)).fetchone()
        
    if not user or not verify_password(data.mot_de_passe, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Téléphone ou mot de passe incorrect.")
        
    return {
        "message": "Connexion réussie.",
        "access_token": create_access_token(str(user["id"])),
        "token_type": "bearer"
    }


@app.get("/api/auth/me", summary="Profil et solde de questions de l'utilisateur connecté")
def me(user=Depends(current_user)):
    """Retourne les détails de l'utilisateur connecté ainsi que son suivi de quota journalier."""
    count = get_user_question_count_today(user["id"])
    return {
        "id": user["id"],
        "nom": user["nom"],
        "telephone": user["telephone"],
        "questions_today": count,
        "max_questions_per_day": MAX_QUESTIONS_PER_DAY,
        "questions_remaining": max(0, MAX_QUESTIONS_PER_DAY - count),
        "timezone": "UTC",
    }


@app.get("/api/thematiques", summary="Liste des thématiques médicales")
def list_thematiques():
    """Retourne aucune ancienne catégorie : le domaine est désormais exclusivement médical."""
    return {"thematiques": []}


@app.post("/api/thematiques", status_code=201, summary="Ajout d'une thématique personnalisée")
def add_thematique(data: ThematiqueIn, user=Depends(current_user)):
    """Les anciennes catégories personnalisées ne sont plus acceptées."""
    raise HTTPException(status_code=410, detail="Les thématiques ont été supprimées. Le domaine est uniquement médical.")


@app.get("/api/chat/historique", summary="Historique des échanges de l'utilisateur")
def history(user=Depends(current_user)):
    """Renvoie les 30 derniers messages de l'utilisateur pour reconstituer le chat."""
    with connect_db() as conn:
        rows = conn.execute(
            "SELECT role, content, thematique, created_at FROM messages WHERE user_id=? ORDER BY id DESC LIMIT 30",
            (user["id"],)
        ).fetchall()
    messages = []
    for row in reversed(rows):
        item = dict(row)
        item["thematique"] = None
        messages.append(item)
    return {"messages": messages}


@app.post("/api/chat", summary="Envoi d'une question médicale et réponse de l'IA")
async def chat(data: ChatIn, user=Depends(current_user)):
    """Traite une question médicale :
    - Vérifie le quota journalier de façon atomique (BEGIN IMMEDIATE) pour éviter les dépassements simultanés.
    - Compte toutes les questions (y compris hors sujet) dans le quota pour éviter tout contournement.
    - Traite les urgences médicales en priorité sans appel au modèle IA.
    - Fuseau horaire : UTC. L'enregistrement UTC est utilisé par toutes les routes.
    - Toute tentative validée consomme une question, y compris hors-sujet ou refusée.
      Une erreur du fournisseur IA consomme aussi la question : une nouvelle tentative
      doit utiliser une nouvelle requête utilisateur et ne doit pas être comptée deux fois.
    """
    question = data.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Écrivez une question.")

    # 1. Vérification atomique du quota et enregistrement de la question
    conn = connect_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        row = conn.execute(
            "SELECT COUNT(*) as total FROM messages WHERE user_id=? AND role='user' AND strftime('%Y-%m-%d', created_at)=?",
            (user["id"], today_utc),
        ).fetchone()
        count_today = row["total"] if row else 0
        if count_today >= MAX_QUESTIONS_PER_DAY:
            conn.rollback()
            raise HTTPException(
                status_code=429,
                detail=f"Limite atteinte : vous avez atteint le maximum de {MAX_QUESTIONS_PER_DAY} questions autorisées par jour. Revenez demain !",
            )

        rows = conn.execute(
            "SELECT role, content FROM messages WHERE user_id=? ORDER BY id DESC LIMIT 8",
            (user["id"],),
        ).fetchall()
        history_items = [dict(r) for r in reversed(rows)]

        conn.execute(
            "INSERT INTO messages(user_id, role, content, thematique) VALUES(?,?,?,?)",
            (user["id"], "user", question, None),
        )
        conn.commit()
    except HTTPException:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    # 2. Détection prioritaire des urgences (avant filtrage général et avant appel IA)
    emergency_msg = detect_medical_emergency(question)
    if emergency_msg:
        answer = emergency_msg
    elif not is_medical_question(question):
        answer = MEDICAL_REFUSAL
    else:
        answer = sanitize_ai_response(await answer_question(question, history_items, thematique=None))

    # 3. Enregistrement de la réponse de l'assistant
    with connect_db() as conn_resp:
        conn_resp.execute(
            "INSERT INTO messages(user_id, role, content, thematique) VALUES(?,?,?,?)",
            (user["id"], "assistant", answer, None),
        )

    new_count = count_today + 1
    return {
        "answer": answer,
        "thematique": None,
        "questions_today": new_count,
        "questions_remaining": max(0, MAX_QUESTIONS_PER_DAY - new_count),
        "max_questions_per_day": MAX_QUESTIONS_PER_DAY,
        "timezone": "UTC",
    }


if __name__ == "__main__":
    import uvicorn
    # Lancement direct du serveur en local avec rechargement automatique
    uvicorn.run("backend.main:app", host="127.0.0.1", port=8000, reload=True)
