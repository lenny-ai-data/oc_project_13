"""Indexation des articles Wikipédia dans Milvus : découpage par section, embeddings, insertion.

Lancement dans le conteneur backend, juste après la collecte :
docker compose exec backend python backend/rag/index_wikipedia.py
"""

# --- IMPORT MODULES ----------------------------------
import json
import logging
import os
import re
from pathlib import Path

from langchain_mistralai import MistralAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pymilvus import DataType, MilvusClient

# --- CONSTANTES ----------------------------------
INPUT_PATH = Path("data/wikipedia/articles.json")

# Taille maximale d'un morceau, environ 400 tokens : assez précis pour la recherche, assez long pour le contexte
CHUNK_SIZE = 1500
# Recouvrement entre deux morceaux voisins, pour ne pas perdre une idée coupée en deux
CHUNK_OVERLAP = 150
# Titre de section Wikipédia en texte brut : « == Variantes == », « === Gambit Evans === »
HEADING_PATTERN = re.compile(r"^=+\s*(.+?)\s*=+$", re.MULTILINE)
# Sections sans contenu échiquéen
EXCLUDED_SECTIONS = {
    "Notes et références",
    "Références",
    "Bibliographie",
    "Liens externes",
    "Liens internes",
    "Voir aussi",
    "Articles connexes",
}

# Embeddings Mistral : vecteurs de 1024 dimensions
EMBEDDING_MODEL = "mistral-embed"
EMBEDDING_DIM = 1024

# Milvus : port publié par le compose, collection recréée à chaque indexation
DEFAULT_MILVUS_URI = "http://localhost:19530"
COLLECTION = "wikipedia_openings"

# Coupe d'abord entre paragraphes, puis entre lignes, puis entre phrases si nécessaire
splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)

# Logger propre au module, réglable indépendamment des autres
logger = logging.getLogger(__name__)


# --- FONCTIONS ----------------------------------
def split_sections(text: str) -> list:
    """Découpe un article en (titre de section, texte) ; l'introduction n'a pas de titre de section."""
    sections = []
    parts = HEADING_PATTERN.split(text)
    # split avec un groupe capturant : [intro, titre 1, texte 1, titre 2, texte 2, ...]
    sections.append(("Introduction", parts[0]))
    for index in range(1, len(parts), 2):
        sections.append((parts[index], parts[index + 1]))
    return sections


def chunk_article(article: dict) -> list:
    """Morceaux d'un article, préfixés par « titre — section » pour garder le contexte, avec les métadonnées."""
    chunks = []
    for section, text in split_sections(article["text"]):
        if section in EXCLUDED_SECTIONS:
            continue
        for piece in splitter.split_text(text):
            chunks.append(
                {
                    "text": f"{article['title']} — {section}\n{piece}",
                    "title": article["title"],
                    "section": section,
                    "url": article["url"],
                    "category": article["category"],
                    "license": article["license"],
                }
            )
    return chunks


def create_collection(client: MilvusClient) -> None:
    """Crée la collection : un vecteur et le texte du morceau avec ses métadonnées, index en similarité cosinus."""
    if client.has_collection(COLLECTION):
        client.drop_collection(COLLECTION)

    schema = MilvusClient.create_schema(auto_id=True)
    schema.add_field("id", DataType.INT64, is_primary=True)
    schema.add_field("vector", DataType.FLOAT_VECTOR, dim=EMBEDDING_DIM)
    schema.add_field("text", DataType.VARCHAR, max_length=4096)
    schema.add_field("title", DataType.VARCHAR, max_length=256)
    schema.add_field("section", DataType.VARCHAR, max_length=512)
    schema.add_field("url", DataType.VARCHAR, max_length=1024)
    schema.add_field("category", DataType.VARCHAR, max_length=256)
    schema.add_field("license", DataType.VARCHAR, max_length=32)

    # AUTOINDEX : Milvus choisit lui-même le type d'index adapté au volume
    index_params = MilvusClient.prepare_index_params()
    index_params.add_index("vector", index_type="AUTOINDEX", metric_type="COSINE")

    client.create_collection(COLLECTION, schema=schema, index_params=index_params)


def index_chunks(chunks: list) -> None:
    """Calcule les embeddings des morceaux, puis les insère dans une collection Milvus neuve."""
    embeddings = MistralAIEmbeddings(model=EMBEDDING_MODEL)
    texts = [chunk["text"] for chunk in chunks]
    # embed_documents découpe lui-même les textes en lots de requêtes
    vectors = embeddings.embed_documents(texts)
    logger.info("%s embeddings calculés", len(vectors))

    rows = []
    for chunk, vector in zip(chunks, vectors):
        rows.append({**chunk, "vector": vector})

    client = MilvusClient(uri=os.getenv("MILVUS_URI", DEFAULT_MILVUS_URI))
    create_collection(client)
    result = client.insert(COLLECTION, rows)
    logger.info("%s morceaux insérés dans la collection %s", result["insert_count"], COLLECTION)
    client.close()


# --- MAIN ----------------------------------
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Masque le log de chaque requête d'embedding
    logging.getLogger("httpx").setLevel(logging.WARNING)
    articles = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    chunks = []
    for article in articles:
        chunks.extend(chunk_article(article))

    sizes = sorted(len(chunk["text"]) for chunk in chunks)
    logger.info("%s articles -> %s morceaux", len(articles), len(chunks))
    logger.info("Taille : min %s, médiane %s, max %s caractères", sizes[0], sizes[len(sizes) // 2], sizes[-1])
    index_chunks(chunks)
