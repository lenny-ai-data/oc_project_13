"""Vidéos YouTube explicatives sur une ouverture (YouTube Data API v3)."""

# --- IMPORT MODULES ----------------------------------
import os
from functools import lru_cache

import httplib2
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# --- CONSTANTES ----------------------------------
# Mots-clés ajoutés au nom de l'ouverture pour viser les vidéos pédagogiques
KEYWORDS = "chess opening explanation tutorial"
TIMEOUT_SECONDS = 10
# Candidats demandés à la recherche, puis vidéos gardées après le filtre de qualité
SEARCH_RESULTS = 10
MAX_VIDEOS = 5
MIN_VIEWS = 10_000


# --- FONCTIONS ----------------------------------
class YoutubeError(Exception):
    """Erreur lors de l'appel à l'API YouTube."""


def format_video(item: dict, views: int) -> dict:
    """Garde l'essentiel d'un résultat de recherche, avec les liens de lecture et d'intégration."""
    video_id = item["id"]["videoId"]
    snippet = item["snippet"]
    return {
        "title": snippet["title"],
        "channel": snippet["channelTitle"],
        "published_at": snippet["publishedAt"],
        "views": views,
        "thumbnail": snippet["thumbnails"]["medium"]["url"],
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "embed_url": f"https://www.youtube.com/embed/{video_id}",
    }


# Résultats gardés en mémoire par ouverture : une recherche coûte 100 unités sur les 10 000 du quota quotidien
@lru_cache(maxsize=256)
def search_videos(opening: str) -> list:
    """Retourne les vidéos les plus pertinentes sur l'ouverture, intégrables, de durée moyenne et assez vues."""
    api_key = os.getenv("YOUTUBE_API_KEY", "")
    if not api_key:
        raise YoutubeError("Clé de l'API YouTube absente (YOUTUBE_API_KEY)")

    youtube = build(
        "youtube",
        "v3",
        developerKey=api_key,
        http=httplib2.Http(timeout=TIMEOUT_SECONDS),
        cache_discovery=False,
    )

    try:
        # Recherche (100 unités) : vidéos lisibles dans une page, de 4 à 20 minutes (ni Shorts ni lives de 3 h)
        search = youtube.search().list(
            q=f"{opening} {KEYWORDS}",
            part="snippet",
            type="video",
            maxResults=SEARCH_RESULTS,
            videoEmbeddable="true",
            videoDuration="medium",
            safeSearch="strict",
        )
        items = search.execute()["items"]
        if not items:
            return []

        # Statistiques (1 unité) : nombre de vues, indice de qualité absent des résultats de recherche
        ids = [item["id"]["videoId"] for item in items]
        statistics = youtube.videos().list(id=",".join(ids), part="statistics").execute()["items"]
    except HttpError as error:
        if error.status_code == 403:
            raise YoutubeError("Quota YouTube atteint ou clé refusée") from error
        raise YoutubeError(f"YouTube a répondu {error.status_code}") from error
    except (OSError, httplib2.HttpLib2Error) as error:
        raise YoutubeError("YouTube est injoignable") from error

    views_by_id = {}
    for video in statistics:
        views_by_id[video["id"]] = int(video["statistics"].get("viewCount", 0))

    # Ordre de pertinence de YouTube conservé, les vues ne servent que de seuil de qualité
    videos = []
    for item in items:
        views = views_by_id.get(item["id"]["videoId"], 0)
        if views >= MIN_VIEWS:
            videos.append(format_video(item, views))
    return videos[:MAX_VIDEOS]
