"""Tests des endpoints FastAPI, services simulés."""

# --- IMPORT MODULES ----------------------------------
import main
from fastapi.testclient import TestClient

# --- CONSTANTES ----------------------------------
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

client = TestClient(main.app)


# --- FONCTIONS ----------------------------------
def test_healthcheck_and_invalid_fen():
    """L'API répond ; un FEN invalide est refusé en 400 sur chaque endpoint."""
    assert client.get("/api/v1/healthcheck").json() == {"status": "ok"}

    assert client.get("/api/v1/moves/abc").status_code == 400
    assert client.get("/api/v1/evaluate/abc").status_code == 400
    assert client.post("/api/v1/agent", json={"fen": "abc"}).status_code == 400


def test_endpoints_with_mocked_services(monkeypatch):
    """Les endpoints renvoient le résultat des services ; l'agent crée un thread_id s'il manque."""
    monkeypatch.setattr(main, "get_theory_moves", lambda fen: {"opening": None, "moves": []})
    monkeypatch.setattr(main, "evaluate_position", lambda board: {"evaluation": {"type": "cp", "value": 39}})
    agent_result = {"answer": "ok", "tools_used": [], "videos": []}
    monkeypatch.setattr(main, "run_agent", lambda board, question, thread_id: agent_result)
    monkeypatch.setattr(main, "search_articles", lambda query, limit: [{"title": "Défense sicilienne"}])
    monkeypatch.setattr(main, "search_videos", lambda opening: [])

    response = client.get(f"/api/v1/moves/{START_FEN}")
    assert response.status_code == 200
    assert response.json()["moves"] == []

    response = client.get(f"/api/v1/evaluate/{START_FEN}")
    assert response.json()["evaluation"]["value"] == 39

    first = client.post("/api/v1/agent", json={"fen": START_FEN}).json()
    assert len(first["thread_id"]) == 32
    following = client.post("/api/v1/agent", json={"fen": START_FEN, "thread_id": "partie-1"}).json()
    assert following["thread_id"] == "partie-1"

    response = client.get("/api/v1/vector-search", params={"query": "sicilienne"})
    assert response.json()["results"][0]["title"] == "Défense sicilienne"

    # Aucune vidéo trouvée : réponse normale avec une liste vide
    response = client.get("/api/v1/videos/Italian Game")
    assert response.json() == {"opening": "Italian Game", "videos": []}

    # Panne d'un service -> 502 pour Lichess, l'agent et YouTube, 503 pour le moteur et la recherche
    def raise_error(error):
        def fake_service(*args):
            raise error

        return fake_service

    monkeypatch.setattr(main, "get_theory_moves", raise_error(main.LichessError("panne")))
    monkeypatch.setattr(main, "evaluate_position", raise_error(main.EngineError("panne")))
    monkeypatch.setattr(main, "run_agent", raise_error(main.AgentError("panne")))
    monkeypatch.setattr(main, "search_articles", raise_error(main.RagError("panne")))
    monkeypatch.setattr(main, "search_videos", raise_error(main.YoutubeError("panne")))
    assert client.get(f"/api/v1/moves/{START_FEN}").status_code == 502
    assert client.get(f"/api/v1/evaluate/{START_FEN}").status_code == 503
    assert client.post("/api/v1/agent", json={"fen": START_FEN}).status_code == 502
    assert client.get("/api/v1/vector-search", params={"query": "sicilienne"}).status_code == 503
    assert client.get("/api/v1/videos/Italian Game").status_code == 502
