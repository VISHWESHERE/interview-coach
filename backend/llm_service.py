import os
import httpx


class LLMError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


BUSY = "The coach is busy right now. Wait a minute and try again."


def complete(messages: list) -> str:
    key = os.getenv("LLM_API_KEY", "").strip()
    base = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").strip().rstrip("/")
    model = os.getenv("LLM_MODEL", "openai/gpt-oss-120b").strip()
    if not key:
        raise LLMError(500, "No API key yet. Add LLM_API_KEY to backend/.env and restart the server.")
    try:
        r = httpx.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "messages": messages, "temperature": 0.5},
            timeout=45,
        )
    except httpx.HTTPError:
        raise LLMError(503, BUSY)
    if r.status_code in (401, 403):
        raise LLMError(500, "The API key was rejected. Check LLM_API_KEY.")
    if r.status_code == 429 or r.status_code >= 500:
        raise LLMError(503, BUSY)
    if r.status_code != 200:
        raise LLMError(502, "The coach could not answer. Please try again.")
    try:
        text = (r.json()["choices"][0]["message"]["content"] or "").strip()
    except (ValueError, KeyError, IndexError, TypeError):
        text = ""
    if not text:
        raise LLMError(502, "The coach sent an empty reply. Please try again.")
    return text
