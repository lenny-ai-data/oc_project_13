"""Test du découpage des articles Wikipédia avant indexation (sans Mistral ni Milvus)."""

# --- IMPORT MODULES ----------------------------------
from rag.index_wikipedia import CHUNK_SIZE, chunk_article

# --- CONSTANTES ----------------------------------
ARTICLE = {
    "title": "Gambit Evans",
    "url": "https://fr.wikipedia.org/wiki/Gambit_Evans",
    "category": "Ouverture ouverte",
    "license": "CC BY-SA 4.0",
    "text": (
        "Le gambit Evans s'obtient après 1. e4 e5 2. Cf3 Cc6 3. Fc4 Fc5 4. b4.\n\n"
        "== Histoire ==\n"
        + "Joué par Evans en 1827. " * 100
        + "\n\n== Notes et références ==\n"
        "Référence sans intérêt pour la recherche."
    ),
}


# --- FONCTIONS ----------------------------------
def test_chunk_article():
    """Un morceau par section (sections longues redécoupées), préfixé du titre ; références exclues."""
    chunks = chunk_article(ARTICLE)
    sections = [chunk["section"] for chunk in chunks]

    assert sections[0] == "Introduction"
    assert sections.count("Histoire") > 1
    assert "Notes et références" not in sections

    assert chunks[1]["text"].startswith("Gambit Evans — Histoire\n")
    assert chunks[1]["url"] == ARTICLE["url"]
    # Taille limitée à CHUNK_SIZE, préfixe « titre — section » en plus
    assert max(len(chunk["text"]) for chunk in chunks) <= CHUNK_SIZE + len("Gambit Evans — Histoire\n")
