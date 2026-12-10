"""API FastAPI de l'agent IA d'ouvertures aux échecs."""

# --- IMPORT MODULES ----------------------------------
import uuid

import chess
from agent import DEFAULT_QUESTION, AgentError, run_agent
from fastapi import APIRouter, FastAPI, HTTPException
from pydantic import BaseModel
from services.board import validate_fen
from services.engine import EngineError, evaluate_position
from services.lichess import LichessError, get_theory_moves
from services.rag import DEFAULT_LIMIT, RagError, search_articles
from services.youtube import YoutubeError, search_videos

# --- CONSTANTES ----------------------------------
app = FastAPI(title="Agent IA ouvertures FFE")
router = APIRouter(prefix="/api/v1")


class AgentRequest(BaseModel):
    """Corps de la requête envoyée à l'agent."""

    fen: str
    question: str = DEFAULT_QUESTION
    # Identifiant de la conversation
    thread_id: str | None = None


# --- FONCTIONS ----------------------------------
def parse_fen(fen: str) -> chess.Board:
    """Valide le FEN reçu, sinon renvoie une erreur 400 au client."""
    try:
        return validate_fen(fen)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=f"FEN invalide : {error}")


@router.get("/healthcheck")
def healthcheck() -> dict:
    """Indique que l'API répond."""
    return {"status": "ok"}


@router.get("/moves/{fen:path}")
def moves(fen: str) -> dict:
    """Retourne les coups théoriques de Lichess pour une position FEN."""
    board = parse_fen(fen)

    try:
        theory = get_theory_moves(board.fen())
    except LichessError as error:
        raise HTTPException(status_code=502, detail=str(error))

    return {"fen": board.fen(), **theory}


@router.get("/evaluate/{fen:path}")
def evaluate(fen: str) -> dict:
    """Retourne l'évaluation Stockfish et le meilleur coup pour une position FEN."""
    board = parse_fen(fen)

    try:
        analysis = evaluate_position(board)
    except EngineError as error:
        raise HTTPException(status_code=503, detail=str(error))

    return {"fen": board.fen(), **analysis}


@router.get("/vector-search")
def vector_search(query: str, limit: int = DEFAULT_LIMIT) -> dict:
    """Retourne les extraits d'articles Wikipédia les plus pertinents pour la requête (ex. une ouverture)."""
    try:
        results = search_articles(query, limit)
    except RagError as error:
        raise HTTPException(status_code=503, detail=str(error))

    return {"query": query, "results": results}


@router.get("/videos/{opening}")
def videos(opening: str) -> dict:
    """Retourne des vidéos YouTube explicatives sur l'ouverture ; liste vide si aucune ne passe le filtre."""
    try:
        found = search_videos(opening)
    except YoutubeError as error:
        raise HTTPException(status_code=502, detail=str(error))

    return {"opening": opening, "videos": found}


@router.post("/agent")
def ask_agent(request: AgentRequest) -> dict:
    """Interroge l'agent : il choisit ses outils puis rédige un conseil, accompagné des vidéos qu'il a trouvées."""
    board = parse_fen(request.fen)
    # Nouvelle conversation si le client n'en fournit pas
    thread_id = request.thread_id or uuid.uuid4().hex

    try:
        result = run_agent(board, request.question, thread_id)
    except AgentError as error:
        raise HTTPException(status_code=502, detail=str(error))

    return {"fen": board.fen(), "thread_id": thread_id, **result}


# --- MAIN ----------------------------------
app.include_router(router)
