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
│   ├── services/
│   │   ├── board.py      # validation des positions FEN (python-chess)
│   │   ├── lichess.py    # coups théoriques (explorer Lichess, base masters)
│   │   ├── engine.py     # évaluation par le moteur Stockfish
│   │   ├── rag.py        # recherche vectorielle dans Milvus
│   │   └── youtube.py    # vidéos explicatives (YouTube Data API v3)
│   └── rag/
│       ├── collect_wikipedia.py  # collecte des articles Wikipédia FR sur les ouvertures
│       └── index_wikipedia.py    # découpage, embeddings mistral-embed, chargement dans Milvus
├── frontend/             # interface Angular (voir frontend/README.md)
│   ├── proxy.conf.json   # relais de /api vers le backend pendant le développement
│   └── src/app/
│       ├── chessboard/   # composant principal : échiquier, analyse et conseil de l'agent
│       └── services/
│           └── api.service.ts  # appels à l'API
├── tests/                # tests pytest, sans réseau
├── docker-compose.yml    # services frontend, backend, mongodb, milvus (+ etcd, minio)
├── .env.example          # variables d'environnement à copier dans .env
├── pyproject.toml        # dépendances Python (uv)
└── uv.lock
```

## Installation

Prérequis : [uv](https://docs.astral.sh/uv/), Docker Desktop et, pour l'interface, Node.js (testé avec la version 24).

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
| `YOUTUBE_API_KEY` | clé de l'API YouTube Data v3 (Google Cloud Console), restreinte à cette API |
| `MONGO_USER`, `MONGO_PASSWORD` | compte administrateur de MongoDB, créé au premier démarrage |

## Endpoints

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/api/v1/healthcheck` | vérifie que l'API répond |
| GET | `/api/v1/moves/{fen}` | ouverture et coups théoriques joués par les maîtres (Lichess) |
| GET | `/api/v1/evaluate/{fen}` | évaluation Stockfish (point de vue des Blancs) et meilleur coup |
| GET | `/api/v1/vector-search?query=...&limit=5` | extraits d'articles Wikipédia les plus proches de la requête (ex. une ouverture) |
| GET | `/api/v1/videos/{opening}` | vidéos YouTube explicatives (liens de lecture et d'intégration) ; liste vide si aucune |
| POST | `/api/v1/agent` | conseil de l'agent ; corps `{"fen", "question", "thread_id"}`, seul `fen` est obligatoire ; renvoie la réponse, les outils utilisés et les vidéos trouvées |

L'agent renvoie un `thread_id` : le renvoyer dans la requête suivante pour continuer la même conversation.

Quota YouTube : 10 000 unités par jour, une recherche en coûte 101 ; les résultats sont gardés en cache par
ouverture tant que le conteneur tourne.

## Commandes

Lancer les services avec Docker :

```powershell
docker compose up -d --build
curl http://localhost:8000/api/v1/healthcheck
```

Documentation interactive (Swagger) : http://localhost:8000/docs

Constituer la base de connaissances du RAG (une fois, services lancés), dans le conteneur backend :

```powershell
# Collecte des articles Wikipédia FR dans data/wikipedia/articles.json du conteneur (environ 5 min)
docker compose exec backend python backend/rag/collect_wikipedia.py
# Découpage, embeddings mistral-embed et chargement dans Milvus (collection recréée, environ 30 s)
docker compose exec backend python backend/rag/index_wikipedia.py
```

La base reste dans le volume de Milvus : inutile de relancer ces commandes après un redémarrage.

Les textes viennent de Wikipédia (licence CC BY-SA 4.0) : chaque extrait garde l'URL de son article.

Lancer les tests avec la couverture :

```powershell
uv run pytest --cov=backend --cov-report=term-missing
```

## Interface

Les services Docker lancés, dans `frontend/` :

```powershell
npm ci
npm start
```

L'interface est servie sur http://localhost:4200 :

- **Coups théoriques** de la position (Lichess), cliquables pour les jouer.
- **Hors théorie** : évaluation Stockfish, avec une jauge à côté de l'échiquier et le meilleur coup.
- **Conseil de l'agent**, à la demande (bouton ou question libre) : réponse en une dizaine de secondes, sources
  consultées, et vidéos YouTube proposées par l'agent, lisibles dans la page. La conversation est gardée
  jusqu'à la réinitialisation de la partie.
