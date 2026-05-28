# ── Build stage ───────────────────────────────────────────────────────────
FROM python:3.11-slim AS base

WORKDIR /app

# System deps (for chromadb/SQLite native libs)
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        g++ \
        build-essential \
        libsqlite3-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY requirements.txt .
ENV PIP_DEFAULT_TIMEOUT=100
ENV PIP_RETRIES=10
RUN pip install --no-cache-dir -r requirements.txt

# ── App stage ─────────────────────────────────────────────────────────────
FROM base AS app

WORKDIR /app
COPY . .

# Streamlit config — disable browser auto-open
ENV STREAMLIT_SERVER_HEADLESS=true
ENV STREAMLIT_SERVER_PORT=8080
ENV STREAMLIT_SERVER_ENABLE_CORS=false
ENV STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

# Azure App Service expects port 8080
EXPOSE 8080

# Use the app subdirectory entry point
CMD ["streamlit", "run", "mainapp.py", \
     "--server.port=8080", \
     "--server.address=0.0.0.0", \
     "--server.headless=true"]
