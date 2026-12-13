"""Collecte des articles de Wikipédia FR sur les ouvertures d'échecs, via l'API MediaWiki.

Lancement dans le conteneur backend : docker compose exec backend python backend/rag/collect_wikipedia.py
"""

# --- IMPORT MODULES ----------------------------------
import json
import logging
import time
from pathlib import Path
from urllib.parse import quote

import httpx

# --- CONSTANTES ----------------------------------
# API Wikipédia : User-Agent avec contact, exigé par la politique de Wikimedia
API_URL = "https://fr.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "P13-agent-echecs/0.1 (https://github.com/lenny-ai-data/oc_project_13)"}
TIMEOUT_SECONDS = 30
PAUSE_SECONDS = 1

# Périmètre : la catégorie racine et ses sous-catégories
ROOT_CATEGORY = "Catégorie:Ouverture d'échecs"
MAX_DEPTH = 3
# Tableaux ECO sans explication, qui pollueraient la recherche vectorielle
EXCLUDED_CATEGORY = "Catégorie:Liste d'ouvertures d'échecs"

# Sortie
OUTPUT_PATH = Path("data/wikipedia/articles.json")
LICENSE = "CC BY-SA 4.0"

# Logger propre au module, réglable indépendamment des autres
logger = logging.getLogger(__name__)


# --- FONCTIONS ----------------------------------
def call_api(params: dict) -> dict:
    """Appelle l'API une requête à la fois, en respectant le Retry-After en cas de limite atteinte."""
    params = {**params, "format": "json"}
    while True:
        response = httpx.get(API_URL, params=params, headers=HEADERS, timeout=TIMEOUT_SECONDS)
        if response.status_code != 429:
            break
        wait = int(response.headers.get("retry-after", 30))
        logger.warning("Limite Wikimedia atteinte, pause de %s s", wait)
        time.sleep(wait)

    response.raise_for_status()
    time.sleep(PAUSE_SECONDS)
    return response.json()


def list_articles() -> dict:
    """Parcourt les catégories en largeur ; retourne {titre de l'article: catégorie}."""
    articles = {}
    seen = set()
    queue = [(ROOT_CATEGORY, 0)]

    while queue:
        category, depth = queue.pop(0)
        if category in seen or category == EXCLUDED_CATEGORY or depth > MAX_DEPTH:
            continue
        seen.add(category)

        params = {"action": "query", "list": "categorymembers", "cmtitle": category, "cmlimit": 500}
        members = call_api(params)["query"]["categorymembers"]
        for member in members:
            # ns 0 = article, ns 14 = sous-catégorie
            if member["ns"] == 0:
                articles.setdefault(member["title"], category)
            elif member["ns"] == 14:
                queue.append((member["title"], depth + 1))

    return articles


def fetch_text(title: str) -> str:
    """Retourne le texte brut d'un article, titres de sections conservés (== Section ==)."""
    params = {"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "titles": title}
    pages = call_api(params)["query"]["pages"]
    page = next(iter(pages.values()))
    return page.get("extract", "")


def article_url(title: str) -> str:
    """URL publique de l'article, gardée pour l'attribution exigée par la licence."""
    return f"https://fr.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"


def collect() -> list:
    """Collecte tous les articles du périmètre ; un article en échec est journalisé puis ignoré."""
    articles = list_articles()
    logger.info("%s articles à collecter", len(articles))

    records = []
    for title, category in articles.items():
        try:
            text = fetch_text(title)
        except httpx.HTTPError as error:
            logger.warning("Échec pour %s : %s", title, error)
            continue

        if not text:
            logger.warning("Article vide : %s", title)
            continue

        records.append(
            {
                "title": title,
                "url": article_url(title),
                "category": category.removeprefix("Catégorie:"),
                "license": LICENSE,
                "text": text,
            }
        )
        logger.info("%s/%s %s (%s caractères)", len(records), len(articles), title, len(text))

    return records


# --- MAIN ----------------------------------
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Masque le log de chaque requête HTTP, déjà suivi article par article
    logging.getLogger("httpx").setLevel(logging.WARNING)
    records = collect()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    logger.info("%s articles enregistrés dans %s", len(records), OUTPUT_PATH)
