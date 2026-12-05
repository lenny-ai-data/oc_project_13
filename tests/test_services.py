"""Tests des services métier : FEN, Lichess, Stockfish, RAG et YouTube (services externes simulés)."""

# --- IMPORT MODULES ----------------------------------
import httplib2
import httpx
import pytest
from googleapiclient.errors import HttpError
from pymilvus import MilvusException
from services import lichess, rag, youtube
from services.board import validate_fen
from services.engine import EngineError, evaluate_position

# --- CONSTANTES ----------------------------------
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

LICHESS_RESPONSE = {
    "opening": {"eco": "B00", "name": "King's Pawn Game"},
    "moves": [{"san": "c5", "uci": "c7c5", "white": 30, "draws": 50, "black": 20}],
}

# Deux résultats de recherche YouTube, le second trop peu vu pour passer le filtre de qualité
YOUTUBE_SEARCH = {
    "items": [
        {
            "id": {"videoId": f"video-{index}"},
            "snippet": {
                "title": f"Italian Game {index}",
                "channelTitle": "Chess Club",
                "publishedAt": "2025-01-01T00:00:00Z",
                "thumbnails": {"medium": {"url": "https://i.ytimg.com/miniature.jpg"}},
            },
        }
        for index in [1, 2]
    ]
}
YOUTUBE_STATISTICS = {
    "items": [
        {"id": "video-1", "statistics": {"viewCount": "50000"}},
        {"id": "video-2", "statistics": {"viewCount": "500"}},
    ]
}


# --- FONCTIONS ----------------------------------
def fake_response(status_code: int, json: dict | None = None) -> httpx.Response:
    """Réponse HTTP factice, liée à une requête pour que raise_for_status fonctionne."""
    request = httpx.Request("GET", lichess.EXPLORER_URL)
    return httpx.Response(status_code, json=json, request=request)


class FakeEmbeddings:
    """Embeddings simulés : un vecteur fixe, sans appel à Mistral."""

    def __init__(self, **kwargs):
        pass

    def embed_query(self, query):
        return [0.1, 0.2, 0.3]


class FakeMilvusClient:
    """Client Milvus simulé : renvoie un seul résultat, au format de pymilvus."""

    def __init__(self, uri):
        pass

    def load_collection(self, collection):
        pass

    def search(self, collection, vectors, limit, output_fields):
        return [[{"distance": 0.87654, "entity": {"title": "Gambit Evans", "section": "Histoire"}}]]

    def close(self):
        pass


class FakeYoutubeRequest:
    """Requête YouTube simulée : execute() renvoie la réponse prévue, ou lève l'erreur prévue."""

    def __init__(self, result, error=None):
        self.result = result
        self.error = error

    def execute(self):
        if self.error:
            raise self.error
        return self.result


class FakeYoutube:
    """Client YouTube simulé : youtube.search().list(...) et youtube.videos().list(...)."""

    def __init__(self, error=None):
        self.error = error
        self.result = None

    def search(self):
        self.result = YOUTUBE_SEARCH
        return self

    def videos(self):
        self.result = YOUTUBE_STATISTICS
        return self

    def list(self, **kwargs):
        return FakeYoutubeRequest(self.result, self.error)


def test_validate_fen():
    """Un FEN correct donne un échiquier ; un FEN mal formé ou une position impossible lèvent ValueError."""
    board = validate_fen(START_FEN)
    assert board.fen() == START_FEN

    for bad_fen in ["nimportequoi", "8/8/8/8/8/8/8/K7 w - - 0 1"]:
        with pytest.raises(ValueError):
            validate_fen(bad_fen)


def test_get_theory_moves(monkeypatch):
    """Les coups sont mis en forme en pourcentages ; les erreurs réseau deviennent des LichessError."""
    monkeypatch.setattr(lichess.httpx, "get", lambda *args, **kwargs: fake_response(200, LICHESS_RESPONSE))
    result = lichess.get_theory_moves(START_FEN)
    assert result["opening"]["eco"] == "B00"
    assert result["moves"][0] == {
        "san": "c5",
        "uci": "c7c5",
        "games": 100,
        "white_pct": 30,
        "draws_pct": 50,
        "black_pct": 20,
    }

    # Erreur attendue -> morceau du message
    errors = {
        httpx.TimeoutException("délai dépassé"): "à temps",
        httpx.ConnectError("hors ligne"): "injoignable",
    }
    for error, message in errors.items():

        def raise_error(*args, error=error, **kwargs):
            raise error

        monkeypatch.setattr(lichess.httpx, "get", raise_error)
        with pytest.raises(lichess.LichessError, match=message):
            lichess.get_theory_moves(START_FEN)

    monkeypatch.setattr(lichess.httpx, "get", lambda *args, **kwargs: fake_response(429))
    with pytest.raises(lichess.LichessError, match="Limite"):
        lichess.get_theory_moves(START_FEN)


def test_evaluate_position_without_engine(monkeypatch):
    """Un moteur introuvable lève une EngineError (Stockfish n'est installé que dans le conteneur)."""
    monkeypatch.setenv("STOCKFISH_PATH", "/chemin/inexistant/stockfish")
    with pytest.raises(EngineError, match="introuvable"):
        evaluate_position(validate_fen(START_FEN))


def test_search_articles(monkeypatch):
    """Les résultats Milvus sont aplatis avec un score arrondi ; Milvus indisponible lève une RagError."""
    monkeypatch.setattr(rag, "MistralAIEmbeddings", FakeEmbeddings)
    monkeypatch.setattr(rag, "MilvusClient", FakeMilvusClient)
    results = rag.search_articles("gambit Evans")
    assert results == [{"score": 0.877, "title": "Gambit Evans", "section": "Histoire"}]

    def unavailable_milvus(uri):
        raise MilvusException(message="hors ligne")

    monkeypatch.setattr(rag, "MilvusClient", unavailable_milvus)
    with pytest.raises(rag.RagError, match="indisponible"):
        rag.search_articles("gambit Evans")


def test_search_videos(monkeypatch):
    """Les vidéos trop peu vues sont écartées ; clé absente et quota atteint lèvent une YoutubeError."""
    monkeypatch.setenv("YOUTUBE_API_KEY", "cle-de-test")
    monkeypatch.setattr(youtube, "build", lambda *args, **kwargs: FakeYoutube())
    # Vide le cache entre les tests, sinon la même ouverture ne rappellerait pas l'API
    youtube.search_videos.cache_clear()

    videos = youtube.search_videos("Italian Game")
    assert [video["title"] for video in videos] == ["Italian Game 1"]
    assert videos[0]["views"] == 50000
    assert videos[0]["embed_url"] == "https://www.youtube.com/embed/video-1"

    quota_error = HttpError(httplib2.Response({"status": 403}), b"")
    monkeypatch.setattr(youtube, "build", lambda *args, **kwargs: FakeYoutube(quota_error))
    with pytest.raises(youtube.YoutubeError, match="Quota"):
        youtube.search_videos("Ruy Lopez")

    monkeypatch.delenv("YOUTUBE_API_KEY")
    with pytest.raises(youtube.YoutubeError, match="absente"):
        youtube.search_videos("Sicilian Defense")
    youtube.search_videos.cache_clear()
