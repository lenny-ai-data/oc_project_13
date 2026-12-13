# Agent IA d'apprentissage des ouvertures aux échecs

POC pour la Fédération Française des Échecs (FFE) : un agent IA qui guide les jeunes joueurs sur les ouvertures
à partir de la position en cours (coups théoriques, contexte de l'ouverture, vidéos, évaluation par un moteur).

## Architecture

Six services lancés par `docker compose` ; seuls l'interface et l'API sont publiés sur la machine.

```
Navigateur ──▶ frontend (nginx, port 80) ──/api──▶ backend (FastAPI, port 8000) ──▶ mongodb : mémoire de l'agent
                                                     │                            └─▶ milvus (+ etcd, minio) : RAG
                                                     └─▶ API externes : Mistral, Lichess, YouTube
```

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
│   ├── Dockerfile        # build Angular (Node 22), puis fichiers servis par nginx
│   ├── nginx.conf        # sert l'interface et relaie /api au backend
│   ├── proxy.conf.json   # même relais pour ng serve, pendant le développement
│   └── src/app/
│       ├── chessboard/   # composant principal : échiquier, analyse et conseil de l'agent
│       └── services/
│           └── api.service.ts  # appels à l'API
├── tests/                # tests pytest, sans réseau
├── docker-compose.yml    # services, healthchecks et volumes
├── .env.example          # variables d'environnement à copier dans .env
├── pyproject.toml        # dépendances Python (uv)
└── uv.lock
```

## Installation

Prérequis : Docker Desktop (seul outil nécessaire pour lancer l'application).

```powershell
git clone https://github.com/lenny-ai-data/oc_project_13.git
cd oc_project_13
Copy-Item .env.example .env
```

Renseigner ensuite dans `.env` ; le compose refuse de démarrer si une clé manque :

| Variable | Rôle |
|---|---|
| `FRONTEND_PORT` | port de l'interface sur la machine (80 par défaut) |
| `BACKEND_PORT` | port de l'API sur la machine (8000 par défaut) |
| `LICHESS_TOKEN` | token personnel Lichess, créé sans permission sur lichess.org/account/oauth/token |
| `MISTRAL_API_KEY` | clé de l'API Mistral (console.mistral.ai) |
| `YOUTUBE_API_KEY` | clé de l'API YouTube Data v3 (Google Cloud Console), restreinte à cette API |
| `MONGO_USER`, `MONGO_PASSWORD` | compte administrateur de MongoDB, créé au premier démarrage |

## Démarrage

```powershell
# Construction des images (environ 2 min la première fois) et lancement des services
docker compose up -d --build
```

La commande rend la main quand tout est prêt (environ 25 s) : chaque service attend que le précédent réponde
à son healthcheck (MongoDB et Milvus, puis le backend, puis l'interface).

À la première installation, constituer la base de connaissances du RAG, dans le conteneur backend :

```powershell
# Collecte des articles Wikipédia FR sur les ouvertures (217 articles, environ 5 min)
docker compose exec backend python backend/rag/collect_wikipedia.py
# Découpage, embeddings mistral-embed et chargement dans Milvus (environ 1 400 morceaux, 30 s)
docker compose exec backend python backend/rag/index_wikipedia.py
```

La base reste dans le volume de Milvus : inutile de relancer ces commandes après un redémarrage. Les textes
viennent de Wikipédia (licence CC BY-SA 4.0) : chaque extrait garde l'URL de son article.

L'application est alors ouverte sur :

- **Interface** : http://localhost
- **Documentation de l'API** (Swagger) : http://localhost:8000/docs
- **Depuis une autre machine du même réseau** (téléphone, PC) : `http://<IP du PC>`, l'adresse IPv4 étant
  donnée par `ipconfig`. Docker Desktop autorise déjà ces connexions dans le pare-feu Windows.

## Interface

- **Coups théoriques** de la position (Lichess, parties de maîtres), cliquables pour les jouer.
- **Hors théorie** : évaluation Stockfish, avec une jauge à côté de l'échiquier et le meilleur coup.
- **Conseil de l'agent**, à la demande (bouton ou question libre) : réponse en une dizaine de secondes, sources
  consultées, et vidéos YouTube proposées par l'agent, lisibles dans la page. La conversation est gardée
  jusqu'à la réinitialisation de la partie.

## Positions pour la démonstration

Coups à jouer sur l'échiquier depuis la position de départ (notation anglaise, celle des coups théoriques
affichés) ; la FEN sert à tester les endpoints dans Swagger.

| Position | Coups | Ce qu'elle montre |
|---|---|---|
| Défense Caro-Kann | 1.e4 c6 | nom de l'ouverture et coups des maîtres dès le 1er coup ; jouer la suite en cliquant les coups théoriques |
| Partie espagnole | 1.e4 e5 2.Nf3 Nc6 3.Bb5 | conseil de l'agent sur une ouverture classique, avec ses vidéos |
| Gambit dame refusé | 1.d4 d5 2.c4 e6 | même parcours sur une ouverture du pion dame |
| Sicilienne Najdorf | 1.e4 c5 2.Nf3 d6 3.d4 cxd4 4.Nxd4 Nf6 5.Nc3 a6 | l'agent consulte Lichess, Wikipédia et YouTube ; demander ensuite « Quel est le plan des Blancs après le coup que tu m'as conseillé ? » pour montrer la mémoire de la conversation |
| Coup du berger | 1.e4 e5 2.Qh5 Nc6 3.Bc4 Nf6 | hors théorie : jauge Stockfish à mat en 1 (Qxf7#), que l'agent explique |

FEN des positions :

```
Caro-Kann            rnbqkbnr/pp1ppppp/2p5/8/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2
Partie espagnole     r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3
Gambit dame refusé   rnbqkbnr/ppp2ppp/4p3/3p4/2PP4/8/PP2PPPP/RNBQKBNR w KQkq - 0 3
Sicilienne Najdorf   rnbqkb1r/1p2pppp/p2p1n2/8/3NP3/2N5/PPP2PPP/R1BQKB1R w KQkq - 0 6
Coup du berger       r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4
```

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

## Exploitation

```powershell
# État des services et journaux de l'API
docker compose ps
docker compose logs -f backend
# Arrêt : conteneurs supprimés, données gardées dans les volumes (mémoire de l'agent, base du RAG)
docker compose down
docker volume ls
```

`docker compose down -v` supprime aussi les volumes : la mémoire de l'agent est perdue et la base du RAG est à
reconstruire.

nginx lit l'adresse du backend à son démarrage : si le backend est recréé seul, recréer aussi l'interface
(`docker compose up -d --force-recreate frontend`).

## Développement

Outils en plus de Docker : [uv](https://docs.astral.sh/uv/) et Node.js (testé avec la version 24).

```powershell
# Environnement Python et tests avec la couverture
uv sync
uv run pytest --cov=backend --cov-report=term-missing
```

Interface avec rechargement à chaud sur http://localhost:4200, les services Docker lancés : dans `frontend/`,
`npm ci` puis `npm start` (les appels `/api` sont relayés au backend sur le port 8000).
