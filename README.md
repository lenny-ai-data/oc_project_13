# Agent IA d'apprentissage des ouvertures aux échecs

POC pour la Fédération Française des Échecs (FFE) : un agent IA qui guide les jeunes joueurs sur les ouvertures
à partir de la position en cours (coups théoriques, contexte de l'ouverture, vidéos, évaluation par un moteur).

## Architecture

```
P13/
├── backend/
│   ├── Dockerfile        # image de l'API (Python 3.13 + uv)
│   └── main.py           # application FastAPI
├── docker-compose.yml    # orchestration des services
├── .env.example          # variables d'environnement à copier dans .env
├── pyproject.toml        # dépendances Python (uv)
└── uv.lock
```

## Installation

Prérequis : [uv](https://docs.astral.sh/uv/) et Docker Desktop.

```powershell
uv sync
Copy-Item .env.example .env
```

## Commandes

Lancer l'API avec Docker :

```powershell
docker compose up -d --build
curl http://localhost:8000/api/v1/healthcheck
```

Lancer l'API en local, sans Docker :

```powershell
uv run uvicorn main:app --app-dir backend --reload
```

Documentation interactive (Swagger) : http://localhost:8000/docs
