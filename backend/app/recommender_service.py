"""Small local embedding service, isolated from the main API dependencies."""

import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="LivrUSP Local Recommender", docs_url=None, redoc_url=None)
logger = logging.getLogger(__name__)
_rerank_lock = Lock()


class EmbeddingRequest(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=256)


class RerankRequest(BaseModel):
    query: str = Field(min_length=1, max_length=300)
    documents: list[str] = Field(min_length=1, max_length=30)


@lru_cache(maxsize=1)
def _encoder():
    from fastembed import TextEmbedding

    return TextEmbedding(
        model_name=os.environ.get("RECOMMENDER_MODEL_ID", "sentence-transformers/all-MiniLM-L6-v2"),
        cache_dir=os.environ.get("FASTEMBED_CACHE_PATH", "/models/fastembed"),
        local_files_only=True,
    )


@lru_cache(maxsize=1)
def _reranker():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    directory = Path(os.environ.get("RERANKER_CACHE_PATH", "/models/reranker"))
    manifest = json.loads((directory / "livrusp-model.json").read_text())
    model_file = manifest.get("model_file")
    if model_file not in {"onnx/model_quint8_avx2.onnx", "onnx/model.onnx"}:
        raise ValueError("Unknown reranker model file")
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=256)
    tokenizer.enable_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(
        str(directory / model_file), sess_options=options, providers=["CPUExecutionProvider"]
    )
    return tokenizer, session


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    try:
        _encoder()
        _reranker()
    except Exception as error:
        logger.exception("Local recommendation model failed to initialize")
        raise HTTPException(503, "Local recommendation model is not ready") from error
    return {"status": "ready"}


@app.post("/v1/embeddings")
def embeddings(request: EmbeddingRequest) -> dict:
    if any(not text.strip() or len(text) > 4000 for text in request.texts):
        raise HTTPException(422, "Texts must contain 1 to 4000 characters")
    try:
        vectors = [vector.tolist() for vector in _encoder().embed(request.texts)]
    except Exception as error:
        logger.exception("Local recommendation model inference failed")
        raise HTTPException(503, "Local recommendation model is not ready") from error
    return {
        "model_id": os.environ.get(
            "RECOMMENDER_MODEL_ID", "sentence-transformers/all-MiniLM-L6-v2"
        ),
        "embeddings": vectors,
    }


@app.post("/v1/rerank")
def rerank(request: RerankRequest) -> dict:
    import numpy as np

    if not request.query.strip() or any(
        not text.strip() or len(text) > 4000 for text in request.documents
    ):
        raise HTTPException(422, "Query and documents must not be empty or too long")
    try:
        with _rerank_lock:
            tokenizer, session = _reranker()
            inputs = tokenizer.encode_batch([(request.query, text) for text in request.documents])
            values = {
                "input_ids": np.asarray([item.ids for item in inputs], dtype=np.int64),
                "attention_mask": np.asarray(
                    [item.attention_mask for item in inputs], dtype=np.int64
                ),
                "token_type_ids": np.asarray([item.type_ids for item in inputs], dtype=np.int64),
            }
            model_inputs = {item.name: values[item.name] for item in session.get_inputs()}
            logits = np.asarray(session.run(None, model_inputs)[0]).reshape(-1)
            scores = (1 / (1 + np.exp(-np.clip(logits, -40, 40)))).tolist()
    except Exception as error:
        logger.exception("Local reranker inference failed")
        raise HTTPException(503, "The local reranker is unavailable") from error
    if len(scores) != len(request.documents) or not all(np.isfinite(score) for score in scores):
        raise HTTPException(503, "The local reranker returned an invalid response")
    return {"scores": scores}
