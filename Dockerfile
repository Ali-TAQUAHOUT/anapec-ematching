# Image de production : multi-étapes, utilisateur non root, sonde de santé.
FROM python:3.12-slim AS builder
WORKDIR /build
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.12-slim
RUN useradd --create-home --uid 10001 app \
    && mkdir /data && chown app /data
COPY --from=builder /install /usr/local
WORKDIR /app
# Poids du score et distribution de référence produits par la chaîne MLflow
COPY models ./models
ENV EMATCHING_ENV=prod \
    EMATCHING_DB=/data/ematching.db \
    EMATCHING_WEIGHTS_FILE=/app/models/scoring_weights.json \
    EMATCHING_REFERENCE_SCORES=/app/models/reference_scores.json \
    PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
    CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health')"
# Un seul worker : les compteurs Prometheus sont propres à chaque processus.
# EMATCHING_API_KEYS est obligatoire en production (voir .env.example)
CMD ["uvicorn", "--factory", "ematching.api:app_factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
