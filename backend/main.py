"""API FastAPI de l'agent IA d'ouvertures aux échecs."""

# --- IMPORT MODULES ----------------------------------
from fastapi import FastAPI

# --- CONSTANTES ----------------------------------
API_PREFIX = "/api/v1"

app = FastAPI(title="Agent IA ouvertures FFE")


# --- FONCTIONS ----------------------------------
@app.get(f"{API_PREFIX}/healthcheck")
def healthcheck() -> dict:
    """Indique que l'API répond."""
    return {"status": "ok"}
