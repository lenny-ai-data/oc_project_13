# Image Python fixée pour la reproductibilité
FROM python:3.13-slim

# uv copié depuis son image officielle, version fixée
COPY --from=ghcr.io/astral-sh/uv:0.12.6 /uv /bin/uv

# Moteur Stockfish, version du paquet Debian fixée
RUN apt-get update \
    && apt-get install -y --no-install-recommends stockfish=17-1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Dépendances installées d'après le lock, avant le code (cache Docker)
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY backend/ ./backend/

# Environnement virtuel créé par uv placé en tête du PATH
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000
CMD ["uvicorn", "main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
