"""Fonctions de sécurité : mots de passe et jetons d'accès JWT."""
import os
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from passlib.context import CryptContext
from dotenv import load_dotenv

# Chargement des variables d'environnement depuis le fichier .env
load_dotenv()

_WEAK_KEYS = {
    "",
    "change-me-before-deployment",
    "changez-cette-cle-avec-une-longue-valeur-aleatoire",
    "secret",
    "dev",
}


def get_secret_key() -> str:
    """Valide et retourne la clé secrète JWT depuis l'environnement."""
    key = os.getenv("SECRET_KEY", "").strip()
    if not key or key in _WEAK_KEYS or len(key) < 32:
        raise RuntimeError(
            "Configuration JWT invalide : la variable d'environnement SECRET_KEY est absente ou trop faible "
            "(minimum 32 caractères aléatoires requis). "
            "Générez une clé avec : python -c \"import secrets; print(secrets.token_urlsafe(48))\" "
            "et ajoutez-la dans votre fichier .env."
        )
    return key


SECRET_KEY = get_secret_key()
ALGORITHM = "HS256"
TOKEN_MINUTES = 60 * 24

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hache un mot de passe en clair avec l'algorithme bcrypt et un sel aléatoire."""
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Compare de manière sécurisée un mot de passe saisi à son empreinte enregistrée."""
    return pwd_context.verify(password, password_hash)


def create_access_token(subject: str) -> str:
    """Génère un jeton d'accès JWT signé contenant l'identifiant de l'utilisateur."""
    expires = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_MINUTES)
    payload = {"sub": subject, "exp": expires}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def read_access_token(token: str) -> str | None:
    """Valide et déchiffre un jeton JWT pour extraire l'identifiant utilisateur."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        subject = payload.get("sub")
        return subject if isinstance(subject, str) else None
    except JWTError:
        return None
