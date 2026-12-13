# Interface Angular

Interface de l'agent IA d'ouvertures : un échiquier interactif, sur lequel on joue les coups de la partie,
les coups théoriques ou l'évaluation Stockfish de la position, et le conseil de l'agent avec ses vidéos.
Le projet complet est décrit dans le [README racine](../README.md).

## Lancer l'interface

L'interface appelle l'API par des adresses relatives (`/api/v1/...`), relayées au backend par le serveur qui
la sert.

**Avec Docker** (démonstration) : `docker compose up -d --build` à la racine, voir le README racine.
Le `Dockerfile` compile l'application avec Node 22, puis nginx sert les fichiers compilés sur http://localhost
et relaie `/api` au service backend (`nginx.conf`).

**En développement**, avec rechargement à chaud. Prérequis : Node.js (testé avec la version 24).

```powershell
npm ci
npm start
```

L'interface est servie sur http://localhost:4200. Le serveur de développement relaie `/api` vers le backend
sur http://localhost:8000 (`proxy.conf.json`) : les services Docker doivent donc être lancés.

## Origine

La base est le dépôt [material-chessboard](https://github.com/OpenClassrooms-Student-Center/material-chessboard)
fourni par OpenClassrooms.

L'échiquier est la librairie [ngx-chess-board](https://github.com/grzegorz103/ngx-chess-board) (licence MIT,
fichier `LICENSE`). Ses sources sont dans `projects/ngx-chess-board/`, avec son README d'origine qui décrit
les entrées, les sorties et les méthodes du composant.

## Allègement de la base

La base d'OpenClassrooms garde les restes d'une application plus large. Avant d'y brancher l'agent, tout ce
que l'application n'utilise pas a été retiré :

- **Dépendances jamais importées** : Firebase, PWA et service worker, Azure, HuggingFace, axios, Bootstrap,
  chart.js, chess.js.
- **Fichiers jamais chargés** : composants `actions`, `moves` et `settings`, dossier `public/`, manifest,
  environnements Firebase vides.
- **Tests** : specs écrites pour d'anciens composants, qui ne compilaient plus, et leur outillage (Karma,
  Jasmine, Protractor, TSLint). L'interface est vérifiée dans le navigateur, les tests automatisés portent
  sur le backend.
- **Code mort du composant de l'échiquier** : méthodes jamais appelées, drapeaux toujours à `false`, panneau
  latéral vide, bouton « coup suivant » sans effet, routeur à une seule route.
- **En-têtes `Cross-Origin-Embedder-Policy` de `ng serve`** : prévus pour un Stockfish exécuté dans le
  navigateur, ils auraient bloqué les vidéos YouTube intégrées. Ici, Stockfish tourne dans le backend.

| | Base d'origine | Après allègement |
|---|---|---|
| Fichiers suivis dans `frontend/` | 146 | 112 |
| dont hors librairie de l'échiquier | 65 | 31 |
| Dépendances npm directes | 50 | 23 |
| Paquets installés par `npm ci` | 2 252 | 1 101 |
| Composant de l'échiquier (`.ts`) | 492 lignes | 288 lignes |
| Bundle de production | 1,01 Mo | 761 Ko |

La librairie `projects/ngx-chess-board/` et le système de build n'ont pas été modifiés. Le détail est dans
l'historique git, à partir du commit `bea16d8` qui contient la base d'origine.
