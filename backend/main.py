"""API FastAPI de l'agent IA d'ouvertures aux échecs."""

# --- IMPORT MODULES ----------------------------------
from fastapi import APIRouter, FastAPI, HTTPException
from services.board import validate_fen
from services.lichess import LichessError, get_theory_moves

# --- CONSTANTES ----------------------------------
app = FastAPI(title="Agent IA ouvertures FFE")
router = APIRouter(prefix="/api/v1")


# --- FONCTIONS ----------------------------------
@router.get("/healthcheck")
def healthcheck() -> dict:
    """Indique que l'API répond."""
    return {"status": "ok"}


@router.get("/moves/{fen:path}")
def moves(fen: str) -> dict:
    """Retourne les coups théoriques de Lichess pour une position FEN."""
    try:
        board = validate_fen(fen)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=f"FEN invalide : {error}")

    try:
        theory = get_theory_moves(board.fen())
    except LichessError as error:
        raise HTTPException(status_code=502, detail=str(error))

    return {"fen": board.fen(), **theory}


# --- MAIN ----------------------------------
app.include_router(router)
