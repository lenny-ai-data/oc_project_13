"""API FastAPI de l'agent IA d'ouvertures aux échecs."""

# --- IMPORT MODULES ----------------------------------
import chess
from fastapi import APIRouter, FastAPI, HTTPException
from services.board import validate_fen
from services.engine import EngineError, evaluate_position
from services.lichess import LichessError, get_theory_moves

# --- CONSTANTES ----------------------------------
app = FastAPI(title="Agent IA ouvertures FFE")
router = APIRouter(prefix="/api/v1")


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


# --- MAIN ----------------------------------
app.include_router(router)
