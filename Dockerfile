# Dockerfile for Telegram Memory Bot
FROM node:20-alpine AS frontend-builder

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS builder

WORKDIR /app
RUN pip install --no-cache-dir uv==0.11.1

# Copy project files for dependency installation
COPY README.md pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev --no-install-project

# Copy source code and tools, then sync again to include them
COPY src/ src/
COPY tools/ tools/
RUN uv sync --frozen --no-dev

FROM python:3.12-slim

WORKDIR /app

# Create a non-root user
RUN groupadd -r botuser && useradd -r -g botuser botuser

# Copy virtual environment, source code, and tools from builder
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src
COPY --from=builder /app/tools /app/tools
COPY --from=frontend-builder /frontend/dist frontend/dist
COPY alembic.ini .
COPY alembic/ alembic/
COPY prompts/ prompts/

# Ensure the virtual environment is in PATH and src/root are in PYTHONPATH
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src:/app"

# Run as non-root user
USER botuser

CMD ["python", "-m", "bot"]
