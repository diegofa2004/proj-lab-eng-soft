FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts

EXPOSE 8000

# Keep ONNX model inference and its runtime dependencies out of the main API
# image, so the backend doesn't pull in PyTorch or ONNX Runtime.
FROM python:3.12-slim AS recommender-runtime
WORKDIR /app
RUN python -m pip install --no-cache-dir fastembed==0.9.1 fastapi==0.162.0 uvicorn==0.54.0
COPY app/recommender_service.py ./recommender_service.py
ENV RECOMMENDER_MODEL_ID=sentence-transformers/all-MiniLM-L6-v2 \
    FASTEMBED_CACHE_PATH=/models/fastembed
EXPOSE 8001

FROM recommender-runtime AS model-downloader
COPY scripts/download_recommender_model.py ./download_recommender_model.py
CMD ["python", "download_recommender_model.py"]

FROM recommender-runtime AS recommender-service
CMD ["python", "-m", "uvicorn", "recommender_service:app", "--host", "0.0.0.0", "--port", "8001"]

FROM base AS development
COPY requirements-dev.txt ./
COPY pyproject.toml ./
COPY tests ./tests
COPY integration ./integration
COPY dev-entrypoint.sh ./
RUN python -m pip install --no-cache-dir -r requirements-dev.txt
CMD ["sh", "./dev-entrypoint.sh"]

FROM base AS production
CMD ["sh", "-c", "alembic upgrade head && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"]
