# Stage 1: build the web app. Node exists only in this stage; it never runs on the Pi at runtime.
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: the API image, with only the built files copied in.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# Dependencies first: this layer is rebuilt only when pyproject.toml changes, not on every code edit.
COPY pyproject.toml ./
RUN mkdir -p src/mailroom && touch src/mailroom/__init__.py && pip install . && pip uninstall -y mailroom

COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
# drop setuptools' build cache from the stub install above, or it can reuse the empty stub package
RUN rm -rf build src/*.egg-info && pip install --no-deps .

COPY --from=frontend /build/dist /app/frontend
ENV MAILROOM_FRONTEND_DIR=/app/frontend

RUN useradd --system --uid 1000 mailroom
RUN mkdir -p /data/storage && chown -R mailroom /data   # a named volume mounted here inherits this ownership
USER mailroom
EXPOSE 8000
CMD ["uvicorn", "mailroom.main:app", "--host", "0.0.0.0", "--port", "8000"]
