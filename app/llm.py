"""Small Ollama client. All calls target the local machine, never a hosted API."""
from __future__ import annotations

import base64
import json
import time
from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen

from .config import OLLAMA_URL, CHAT_MODEL, VISION_MODEL, EMBED_MODEL, TEMPERATURE

CHAT_REQUEST_TIMEOUT_SECONDS = 120
VISION_REQUEST_TIMEOUT_SECONDS = 300


class ModelUnavailable(RuntimeError):
    pass


def _post(path: str, payload: dict, timeout: int = 120) -> tuple[dict, float]:
    body = json.dumps(payload).encode("utf-8")
    request = Request(
        f"{OLLAMA_URL}{path}", data=body,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    started = time.perf_counter()
    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (URLError, HTTPError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise ModelUnavailable(f"Local Ollama request failed: {type(exc).__name__}") from exc
    return data, time.perf_counter() - started


def chat(system: str, user: str, *, model: str | None = None,
         image: bytes | None = None, json_mode: bool = False) -> dict:
    message = {"role": "user", "content": user}
    if image is not None:
        message["images"] = [base64.b64encode(image).decode("ascii")]
    payload = {
        "model": model or (VISION_MODEL if image is not None else CHAT_MODEL),
        "messages": [{"role": "system", "content": system}, message],
        "stream": False,
        "options": {"temperature": TEMPERATURE},
    }
    if json_mode:
        payload["format"] = "json"
    # Local vision extraction is substantially slower than text chat on the
    # course hardware; allow it to finish instead of timing out at two minutes.
    timeout = VISION_REQUEST_TIMEOUT_SECONDS if image is not None else CHAT_REQUEST_TIMEOUT_SECONDS
    data, elapsed = _post("/api/chat", payload, timeout=timeout)
    return {
        "text": data.get("message", {}).get("content", ""),
        "model": data.get("model", payload["model"]),
        "prompt_tokens": data.get("prompt_eval_count"),
        "completion_tokens": data.get("eval_count"),
        "elapsed_seconds": elapsed,
        "total_duration_ns": data.get("total_duration"),
    }


def embed_many(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    data, _ = _post("/api/embed", {"model": EMBED_MODEL, "input": texts}, timeout=120)
    vectors = data.get("embeddings")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise ModelUnavailable("Ollama returned an unexpected embedding response")
    return vectors
