# Agent IA d'apprentissage des ouvertures aux échecs

POC pour la Fédération Française des Échecs (FFE) : un agent IA qui guide les jeunes joueurs sur les ouvertures
à partir de la position en cours (coups théoriques, contexte de l'ouverture, vidéos, évaluation par un moteur).

## Architecture

```
P13/
├── backend/
│   ├── Dockerfile        # image de l'API (Python 3.13 + uv + Stockfish)
│   ├── main.py           # application FastAPI (endpoints)
│   ├── agent.py          # agent LangGraph (Mistral + outils + mémoire MongoDB)
│   └── services/
│       ├── board.py      # validation des positions FEN (python-chess)
│       ├── lichess.py    # coups théoriques (explorer Lichess, base masters)
│       └── engine.py     # évaluation par le moteur Stockfish
├── tests/                # tests pytest, sans réseau
├── docker-compose.yml    # services backend et mongodb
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

Renseigner ensuite dans `.env` :

| Variable | Rôle |
|---|---|
| `BACKEND_PORT` | port de l'API sur la machine (8000 par défaut) |
| `LICHESS_TOKEN` | token personnel Lichess, créé sans permission sur lichess.org/account/oauth/token |
| `MISTRAL_API_KEY` | clé de l'API Mistral |
| `MONGO_USER`, `MONGO_PASSWORD` | compte administrateur de MongoDB, créé au premier démarrage |

## Endpoints

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/v1/healthcheck` | vérifie que l'API répond |
| GET | `/api/v1/moves/{fen}` | ouverture et coups théoriques joués par les maîtres (Lichess) |
| GET | `/api/v1/evaluate/{fen}` | évaluation Stockfish (point de vue des Blancs) et meilleur coup |
| POST | `/api/v1/agent` | conseil de l'agent ; corps `{"fen", "question", "thread_id"}`, seul `fen` est obligatoire |

L'agent renvoie un `thread_id` : le renvoyer dans la requête suivante pour continuer la même conversation.

## Commandes

Lancer les services avec Docker :

```powershell
docker compose up -d --build
curl http://localhost:8000/api/v1/healthcheck
```

Documentation interactive (Swagger) : http://localhost:8000/docs

Lancer les tests avec la couverture :

```powershell
uv run pytest --cov=backend --cov-report=term-missing
```
