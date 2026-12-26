"""The only place that talks to a language model."""

import json
import urllib.error
import urllib.request

from app.config.settings import get_settings

DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "llama3.2:3b"
ANSWER_TIMEOUT = 600  # small computers can take minutes
KEEP_LOADED = "30m"  # loading the model again is slow


class LLMError(Exception):
    """The model can't be used. The message is safe to show."""


def model_name() -> str:
    return get_settings().ollama_model or DEFAULT_MODEL


def _request(path: str, body: dict | None = None, timeout: float = 5) -> dict:
    settings = get_settings()
    headers = {"Content-Type": "application/json"}
    if settings.ollama_api_key:
        headers["Authorization"] = f"Bearer {settings.ollama_api_key}"
    request = urllib.request.Request(
        (settings.ollama_base_url or DEFAULT_URL).rstrip("/") + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise LLMError(
                f"The model isn't downloaded. Run: ollama pull {model_name()}"
            ) from exc
        raise LLMError(f"Ollama returned an error ({exc.code}).") from exc
    except TimeoutError as exc:
        raise LLMError("The model took too long to answer.") from exc
    except (OSError, ValueError) as exc:
        raise LLMError("Can't reach Ollama. Check that it is running.") from exc


def check_ready() -> None:
    """Raise LLMError unless a question could be answered now."""
    if not get_settings().llm_enabled:
        raise LLMError("AI answers are turned off. Set LLM_ENABLED=true in backend/.env.")
    wanted = model_name()
    names = {model.get("name") for model in _request("/api/tags").get("models", [])}
    if wanted not in names and f"{wanted}:latest" not in names:
        raise LLMError(f"The model isn't downloaded. Run: ollama pull {wanted}")


def chat(system: str, user: str, *, max_tokens: int, schema: dict | None = None) -> str:
    """Return the model's reply. With a schema, the reply is JSON that fits it."""
    body = {
        "model": model_name(),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "keep_alive": KEEP_LOADED,
        "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": 4096},
    }
    if schema:
        body["format"] = schema
    reply = _request("/api/chat", body, ANSWER_TIMEOUT)
    text = (reply.get("message") or {}).get("content", "").strip()
    if not text:
        raise LLMError("The model gave an empty answer.")
    return text
