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

# 5. Serveur
uv run uvicorn app.main:app --reload
```

La carte est sur http://localhost:8000 et la doc de l'API sur
http://localhost:8000/docs.

La connexion à la base se règle avec la variable `DATABASE_URL` (voir
`.env.example`). Sans elle, l'application utilise la base du
`docker-compose.yml`.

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
  models/        Modèles SQLAlchemy, utilisés par Alembic pour les migrations
  static/, templates/  Frontend (carte MapLibre)
alembic/         Migrations de la base
scripts/         Imports ponctuels de données
tests/
```

Modifier la structure de la base = modifier `app/models/` puis générer une
migration : `uv run alembic revision --autogenerate -m "..."`.
