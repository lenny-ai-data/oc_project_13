"""Coups théoriques depuis l'explorer d'ouvertures de Lichess (base masters)."""

# --- IMPORT MODULES ----------------------------------
import os

import httpx

# --- CONSTANTES ----------------------------------
# API Lichess
EXPLORER_URL = "https://explorer.lichess.ovh/masters"
TIMEOUT_SECONDS = 10
MAX_MOVES = 5


# --- FONCTIONS ----------------------------------
class LichessError(Exception):
    """Erreur lors de l'appel à l'explorer Lichess."""


def format_move(move: dict) -> dict:
    """Garde l'essentiel d'un coup et convertit les résultats en pourcentages."""
    games = move["white"] + move["draws"] + move["black"]
    return {
        "san": move["san"],
        "uci": move["uci"],
        "games": games,
        "white_pct": round(100 * move["white"] / games),
        "draws_pct": round(100 * move["draws"] / games),
        "black_pct": round(100 * move["black"] / games),
    }


def get_theory_moves(fen: str) -> dict:
    """Retourne l'ouverture et les coups théoriques joués par les maîtres dans cette position."""
    token = os.getenv("LICHESS_TOKEN", "")
    headers = {"Authorization": f"Bearer {token}"}
    params = {"fen": fen, "moves": MAX_MOVES, "topGames": 0}

    try:
        response = httpx.get(EXPLORER_URL, params=params, headers=headers, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
    except httpx.TimeoutException as error:
        raise LichessError("Lichess n'a pas répondu à temps") from error
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 429:
            raise LichessError("Limite de requêtes Lichess atteinte, réessayer dans une minute") from error
        raise LichessError(f"Lichess a répondu {error.response.status_code}") from error
    except httpx.RequestError as error:
        raise LichessError("Lichess est injoignable") from error

    data = response.json()
    moves = [format_move(move) for move in data["moves"]]
    return {"opening": data["opening"], "moves": moves}
