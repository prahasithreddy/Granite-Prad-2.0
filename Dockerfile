# ==========================================
# Stage 1: Build the React SPA Frontend
# ==========================================
FROM node:24-slim AS frontend-builder
WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# ==========================================
# Stage 2: Python Backend Runtime
# ==========================================
FROM python:3.12-slim AS runtime

# System utilities for healthcheck and database maintenance
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    sqlite3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend

# The backend expects to run from its own directory (BACKEND_ROOT is derived
# from the source path), so it is installed in editable mode.
COPY backend/pyproject.toml ./
RUN mkdir -p app && touch app/__init__.py \
    && pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -e .

# Copy backend source code and migrations
COPY backend/ ./

# Copy prebuilt frontend assets from Stage 1 into /app/frontend/dist
COPY --from=frontend-builder /app/frontend/dist /app/frontend/dist

# Ensure persistent data directory exists
RUN mkdir -p /app/backend/data

# Setup entrypoint and backup scripts
COPY entrypoint.sh backup-loop.sh /app/
RUN chmod +x /app/entrypoint.sh /app/backup-loop.sh

# Environment settings
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/backend
ENV GRANITE_DATABASE_PATH=data/granite.sqlite3
ENV PORT=8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/health || exit 1

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["all"]
