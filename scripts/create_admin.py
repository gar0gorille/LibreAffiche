"""Create an admin account from the command line.

The very first admin can't be invited (nobody can invite yet), so it is
created here, directly in the database:

    uv run python -m scripts.create_admin
    uv run python -m scripts.create_admin --username Alice

The password is typed without being displayed (getpass) and never appears
in the shell history.
"""

import argparse
import getpass
import re
import sys

from app.repositories.user import UsernameTakenError, create_user
from app.schemas.user import USERNAME_PATTERN
from app.security import hash_password


def ask_password() -> str:
    while True:
        password = getpass.getpass("Mot de passe (8 caractères minimum) : ")
        if len(password) < 8:
            print("Trop court.")
            continue
        if getpass.getpass("Confirme le mot de passe : ") != password:
            print("Les deux mots de passe sont différents.")
            continue
        return password


def main() -> int:
    parser = argparse.ArgumentParser(description="Créer un compte administrateur.")
    parser.add_argument("--username", help="Nom d'utilisateur (demandé sinon)")
    args = parser.parse_args()

    username = (args.username or input("Nom d'utilisateur : ")).strip()
    if not re.fullmatch(USERNAME_PATTERN, username):
        print("Nom invalide : 3 à 30 caractères, lettres, chiffres, _ ou -.")
        return 1

    try:
        user = create_user(username, hash_password(ask_password()), role="ADMIN")
    except UsernameTakenError:
        print(f"« {username} » existe déjà.")
        return 1

    print(f"Administrateur « {user['username']} » créé. Connecte-toi sur /login.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
