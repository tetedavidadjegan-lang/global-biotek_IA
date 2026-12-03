"""Tests unitaires des fonctions de sécurité (hachage et vérification de mot de passe)."""
import os
import sys

# Permet d'exécuter le script directement sans configuration préalable de PYTHONPATH
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.security import hash_password, verify_password


def test_password_hash_roundtrip():
    """Vérifie le cycle complet de sécurisation d'un mot de passe :
    1. Le hachage doit être différent du mot de passe original.
    2. Le bon mot de passe doit être validé avec succès.
    3. Un mot de passe erroné doit être systématiquement rejeté.
    """
    original = "MotDePasse-Test-2026"
    hashed = hash_password(original)

    # Le mot de passe ne doit jamais être stocké en clair
    assert hashed != original, "L'empreinte ne doit pas être égale au mot de passe en clair."

    # Le hachage doit valider le mot de passe original
    assert verify_password(original, hashed), "La vérification du bon mot de passe doit réussir."

    # Un mauvais mot de passe doit être rejeté
    assert not verify_password("mauvais-mot-de-passe", hashed), "Un mot de passe erroné doit échouer."


if __name__ == "__main__":
    test_password_hash_roundtrip()
    print("Tous les tests de sécurité ont réussi avec succès !")
