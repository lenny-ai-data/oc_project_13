"""Recherche vectorielle dans les articles Wikipédia indexés dans Milvus (RAG)."""

# --- IMPORT MODULES ----------------------------------
import os

import httpx
from langchain_mistralai import MistralAIEmbeddings
from pymilvus import MilvusClient, MilvusException

# --- CONSTANTES ----------------------------------
# Mêmes modèle et collection que le script backend/rag/index_wikipedia.py
EMBEDDING_MODEL = "mistral-embed"
DEFAULT_MILVUS_URI = "http://localhost:19530"
COLLECTION = "wikipedia_openings"

DEFAULT_LIMIT = 5
OUTPUT_FIELDS = ["text", "title", "section", "url", "license"]


# --- FONCTIONS ----------------------------------
class RagError(Exception):
    """Erreur lors de la recherche vectorielle (embedding ou Milvus)."""


def search_articles(query: str, limit: int = DEFAULT_LIMIT) -> list:
    """Retourne les morceaux d'articles les plus proches de la requête, du plus au moins similaire."""
    try:
        vector = MistralAIEmbeddings(model=EMBEDDING_MODEL).embed_query(query)
    except httpx.HTTPError as error:
        raise RagError(f"Erreur d'appel à l'API d'embedding Mistral : {error}") from error

    try:
        client = MilvusClient(uri=os.getenv("MILVUS_URI", DEFAULT_MILVUS_URI))
        # Sans effet si la collection est déjà chargée en mémoire
        client.load_collection(COLLECTION)
        hits = client.search(COLLECTION, [vector], limit=limit, output_fields=OUTPUT_FIELDS)
        client.close()
    except MilvusException as error:
        raise RagError(f"La base vectorielle Milvus est indisponible : {error.message}") from error

    # Une seule requête envoyée, donc une seule liste de résultats ; distance = similarité cosinus
    results = []
    for hit in hits[0]:
        results.append({"score": round(hit["distance"], 3), **hit["entity"]})
    return results
