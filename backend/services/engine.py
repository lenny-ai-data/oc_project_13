"""Évaluation d'une position par le moteur Stockfish."""

# --- IMPORT MODULES ----------------------------------
import os

import chess
from stockfish import Stockfish, StockfishException

# --- CONSTANTES ----------------------------------
# Moteur
DEFAULT_STOCKFISH_PATH = "/usr/games/stockfish"
DEPTH = 15


# --- FONCTIONS ----------------------------------
class EngineError(Exception):
    """Erreur lors de l'appel au moteur Stockfish."""


def evaluate_position(board: chess.Board) -> dict:
    """Retourne l'évaluation (du point de vue des Blancs) et le meilleur coup de la position."""
    path = os.getenv("STOCKFISH_PATH", DEFAULT_STOCKFISH_PATH)

    try:
        engine = Stockfish(path=path, depth=DEPTH, turn_perspective=False)
    except OSError as error:
        raise EngineError(f"Moteur Stockfish introuvable : {path}") from error

    try:
        engine.set_fen_position(board.fen())
        evaluation = engine.get_evaluation()
        best_move_uci = engine.get_best_move()
    except StockfishException as error:
        raise EngineError("Le moteur Stockfish s'est arrêté") from error
    finally:
        engine.send_quit_command()

    # Aucun meilleur coup si la partie est terminée (mat ou pat)
    best_move = None
    if best_move_uci is not None:
        move = chess.Move.from_uci(best_move_uci)
        best_move = {"uci": best_move_uci, "san": board.san(move)}

    return {"evaluation": evaluation, "best_move": best_move}
