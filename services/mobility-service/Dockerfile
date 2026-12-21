FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY tests ./tests
COPY pytest.ini .

RUN useradd --create-home --uid 10001 appuser

# Semantic search: bake the multilingual embedding model (~220 MB) into the image so the
# service works offline. If the download fails the build goes on and search falls back to text.
ENV SEMANTIC_CACHE_DIR=/opt/models
RUN mkdir -p /opt/models && \
    (python -c "from fastembed import TextEmbedding; TextEmbedding('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2', cache_dir='/opt/models')" \
     || echo "WARNING: embedding model not downloaded; semantic search will use text matching") && \
    chown -R appuser /opt/models
USER appuser

EXPOSE 8000
# Single worker on purpose: the APScheduler ingestion jobs run in-process.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
