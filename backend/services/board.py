"""Validation des positions d'échecs avec python-chess."""

# --- IMPORT MODULES ----------------------------------
import chess


# --- FONCTIONS ----------------------------------
def validate_fen(fen: str) -> chess.Board:
    """Construit l'échiquier, lève ValueError si le FEN est mal formé ou la position impossible."""
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError(f"Position impossible : {board.status()!r}")
    return board
