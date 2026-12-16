FROM node:22-slim AS frontend-build

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LIKES999_DATABASE_URL=sqlite:////data/likes999.db \
    LIKES999_DRY_RUN=true

WORKDIR /app

# ffmpeg/ffprobe miden la duracion y recomprimen los clips de video. Sin ellos
# la app sigue aceptando videos, pero no puede optimizarlos.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY --from=frontend-build /frontend/dist ./frontend/dist

# Item catalog for the read-only profile explorer (GALAXY). Without this the
# backend still starts, but /api/catalog/* reports available=false.
COPY backend/catalog ./catalog

# Alembic. Render runs with rootDir: backend and therefore finds these files;
# the image must ship them too, or LIKES999_AUTO_MIGRATE=true aborts startup
# with "Path doesn't exist: /app/alembic".
COPY backend/alembic.ini ./alembic.ini
COPY backend/alembic ./alembic

# Sonda de diagnóstico de credenciales, invocada como
# ``PYTHONPATH=/app python /app/tools/ff_probe.py``. Solo se copia este script.
COPY tools/ff_probe.py ./tools/ff_probe.py

# Mapa de endpoints de Garena (sin secretos: usa el marcador {access_token}).
# Sin este fichero la sonda no encuentra ``login`` y responde CONFIG.
COPY config ./config

# Contratos de transporte (ADR-0007). WirePipeline y LikesFFXAdapter los leen
# en tiempo de ejecucion; sin ellos el despacho falla cerrado.
COPY contracts ./contracts

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /app /data
USER appuser

EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
