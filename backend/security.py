"""Fonctions de sécurité : mots de passe et jetons d'accès JWT."""
import os
from datetime import datetime, timedelta, timezone
from jose import jwt, JWTError
from passlib.context import CryptContext
from dotenv import load_dotenv

# Chargement des variables d'environnement depuis le fichier .env
load_dotenv()

# Clé secrète utilisée pour signer cryptographiquement les jetons JWT
SECRET_KEY = os.getenv("SECRET_KEY", "change-me-before-deployment")

# Algorithme de signature standard HMAC avec SHA-256
ALGORITHM = "HS256"

# Durée de validité d'un jeton d'accès (24 heures = 1440 minutes)
TOKEN_MINUTES = 60 * 24

# Contexte de chiffrement utilisant l'algorithme robuste bcrypt avec salage automatique
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hache un mot de passe en clair avec l'algorithme bcrypt et un sel aléatoire.
    
    Paramètres :
        password (str) : Le mot de passe saisi par l'utilisateur lors de l'inscription.
        
    Retourne :
        str : L'empreinte sécurisée (hash) à enregistrer dans la base SQLite.
              Le mot de passe en clair n'est ainsi jamais sauvegardé.
    """
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Compare de manière sécurisée un mot de passe saisi à son empreinte enregistrée.
    
    Paramètres :
        password (str) : Le mot de passe en clair fourni lors de la connexion.
        password_hash (str) : Le hachage stocké dans la base de données.
        
    Retourne :
        bool : True si le mot de passe correspond, False sinon.
               La comparaison résiste aux attaques temporelles (timing attacks).
    """
    return pwd_context.verify(password, password_hash)


def create_access_token(subject: str) -> str:
    """Génère un jeton d'accès JWT signé contenant l'identifiant de l'utilisateur.
    
    Paramètres :
        subject (str) : L'identifiant utilisateur (user_id) à encapsuler dans le jeton.
        
    Retourne :
        str : Le jeton JWT encodé et signé, valide pendant 24 heures.
    """
    # Calcul de la date d'expiration en heure UTC universelle
    expires = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_MINUTES)
    
    # Données encapsulées dans le jeton (sub = sujet/id, exp = expiration)
    payload = {"sub": subject, "exp": expires}
    
    # Signature cryptographique avec la clé secrète
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def read_access_token(token: str) -> str | None:
    """Valide et déchiffre un jeton JWT pour extraire l'identifiant utilisateur.
    
    Paramètres :
        token (str) : Le jeton JWT reçu dans l'en-tête HTTP 'Authorization: Bearer <token>'.
        
    Retourne :
        str | None : L'identifiant utilisateur si le jeton est valide et non expiré,
                     ou None si le jeton est corrompu, modifié ou expiré.
    """
    try:
        # Vérification de la signature et de la date d'expiration
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        subject = payload.get("sub")
        return subject if isinstance(subject, str) else None
    except JWTError:
        # En cas d'erreur de décodage (jeton faux ou expiré), on refuse l'accès
        return None
