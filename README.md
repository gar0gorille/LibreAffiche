# LibreAffiche

Carte collaborative des panneaux d'affichage libre en France : repérer les
panneaux, savoir s'ils sont libres ou recouverts, et signaler leur état.

Stack : FastAPI + PostgreSQL/PostGIS (SQLAlchemy, Alembic) côté serveur,
MapLibre GL côté navigateur.

## Lancer le projet en local

Prérequis : [uv](https://docs.astral.sh/uv/) et Docker.

```bash
# 1. Base PostgreSQL/PostGIS
docker compose up -d

# 2. Dépendances Python (crée .venv)
uv sync

# 3. Schéma de la base
uv run alembic upgrade head

# 4. Données initiales (fichiers GeoJSON à placer dans data/, non versionnés)
uv run --group scripts python -m scripts.import_communes
uv run --group scripts python -m scripts.import_roubaix_panels

# 5. Premier compte administrateur (demande un nom et un mot de passe)
uv run python -m scripts.create_admin

# 6. Serveur
uv run uvicorn app.main:app --reload
```

La carte est sur http://localhost:8000 et la doc de l'API sur
http://localhost:8000/docs.

La connexion à la base se règle avec la variable `DATABASE_URL` (voir
`.env.example`). Sans elle, l'application utilise la base du
`docker-compose.yml`.

## Comptes et accès

Toute l'application est privée : sans connexion, la carte redirige vers
`/login` et l'API répond 401 (photos comprises).

- **Admin** (menu en haut à droite → « Équipe et invitations ») : crée des
  liens d'invitation (usage unique, valables 7 jours), voit l'équipe, nomme
  d'autres admins, désactive un compte (accès coupé immédiatement).
- **Membre** : carte, signalements, ajout et modification de panneaux.
- Mots de passe stockés en hash Argon2, session dans un cookie signé
  (30 jours).

En production, définir `SESSION_SECRET` (clé de signature des cookies) et
`COOKIE_SECURE=true` (HTTPS). En local, une clé est générée automatiquement
dans `data/.session_secret`.

## Tests

```bash
uv run pytest
```

Les tests de l'API remplacent les fonctions des repositories par des fausses
données : ils ne nécessitent pas de base de données.

## Organisation du code

```
app/
  api/           Routes FastAPI : paramètres, codes HTTP
  repositories/  Requêtes SQL / PostGIS
  mappers/       Lignes SQL -> format de réponse (dont GeoJSON)
  schemas/       Modèles Pydantic : validation des entrées et sorties
  auth.py        Qui fait la requête ? (dépendances FastAPI, rôles)
  security.py    Mots de passe, codes d'invitation, clé de session
  storage.py     Photos : traitement et stockage sur disque
  models/        Modèles SQLAlchemy, utilisés par Alembic pour les migrations
  static/, templates/  Frontend (carte MapLibre)
alembic/         Migrations de la base
scripts/         Imports ponctuels de données
tests/
```

Modifier la structure de la base = modifier `app/models/` puis générer une
migration : `uv run alembic revision --autogenerate -m "..."`.
