"""Warm FastEmbed's persistent model cache in the shared volume."""

import json
import os
import platform
import sys
from pathlib import Path

from fastembed import TextEmbedding

RERANKER_ID = "cross-encoder/ms-marco-MiniLM-L6-v2"
RERANKER_REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"


def prepare_reranker() -> None:
    from huggingface_hub import hf_hub_download

    destination = Path(os.environ.get("RERANKER_CACHE_PATH", "/models/reranker"))
    manifest = destination / "livrusp-model.json"
    cpuinfo = Path("/proc/cpuinfo").read_text().lower() if Path("/proc/cpuinfo").exists() else ""
    model_file = (
        "onnx/model_quint8_avx2.onnx"
        if platform.machine().lower() in {"x86_64", "amd64"} and "avx2" in cpuinfo
        else "onnx/model.onnx"
    )
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text())
            if (
                data.get("revision") == RERANKER_REVISION
                and data.get("model_file") == model_file
                and (destination / data["model_file"]).is_file()
                and (destination / "tokenizer.json").is_file()
            ):
                print("Reranker already cached.", flush=True)
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
    destination.mkdir(parents=True, exist_ok=True)
    for filename in ("tokenizer.json", model_file):
        hf_hub_download(
            repo_id=RERANKER_ID,
            revision=RERANKER_REVISION,
            filename=filename,
            local_dir=destination,
        )
    temporary = manifest.with_suffix(".tmp")
    temporary.write_text(json.dumps({"revision": RERANKER_REVISION, "model_file": model_file}))
    temporary.replace(manifest)
    print(f"Reranker ready: {model_file}.", flush=True)


def main() -> None:
    model_id = os.environ.get("RECOMMENDER_MODEL_ID", "sentence-transformers/all-MiniLM-L6-v2")
    cache_path = os.environ.get("FASTEMBED_CACHE_PATH", "/models/fastembed")
    os.makedirs(cache_path, exist_ok=True)

    print(f"Preparing recommendation model {model_id} in {cache_path}", flush=True)
    try:
        encoder = TextEmbedding(model_name=model_id, cache_dir=cache_path)
        next(iter(encoder.embed(["LivrUSP recommendation model warmup"])))
    except Exception as error:
        # The API and the rest of the development stack should remain usable
        # while the model host is temporarily unavailable.  Hugging Face Hub
        # resumes partial files on the next `docker compose up`.
        print(
            f"Model preparation did not finish: {error}. "
            "The app can start without semantic discovery; retry with docker compose up.",
            file=sys.stderr,
            flush=True,
        )
    else:
        print("Recommendation model is ready.", flush=True)
    try:
        prepare_reranker()
    except Exception as error:
        print(
            f"Reranker download did not finish: {error}. Retry docker compose up.",
            file=sys.stderr,
            flush=True,
        )


if __name__ == "__main__":
    main()
