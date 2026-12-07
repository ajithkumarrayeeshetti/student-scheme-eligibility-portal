"""
Gemini API integration.

The API key is read exclusively from settings.GEMINI_API_KEY, which Pydantic
Settings loads from the GEMINI_API_KEY environment variable (see
app/config.py and .env.example) — it is never hardcoded anywhere in this
codebase. If the key is missing, or the API call fails for any reason
(network, quota, malformed response), `generate_response` returns None
rather than raising; the caller (chatbot_service) is responsible for
falling back to a deterministic, template-based answer built directly from
the retrieved scheme data, so a Gemini outage degrades response *quality*,
never response *availability* or *safety* (the fallback is trivially
grounded since it just reads structured fields).

Uses the plain REST endpoint via `requests` rather than the `google-
generativeai` SDK so there's one fewer heavy dependency; the request/
response shape matches Gemini's `generateContent` REST API.
"""
import logging
from typing import Optional

import requests

from app.config import settings

logger = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
REQUEST_TIMEOUT_SECONDS = 20


def is_configured() -> bool:
    return bool(settings.GEMINI_API_KEY)


def generate_response(
    system_instruction: str,
    user_prompt: str,
    temperature: float = 0.2,
    max_output_tokens: int = 512,
) -> Optional[str]:
    """
    Calls Gemini's generateContent endpoint. Returns the model's text
    response, or None if the key isn't configured or the call fails for any
    reason (logged, never raised) — callers must handle None by falling
    back to a deterministic response.

    Low default temperature (0.2) is intentional: this is a grounded
    Q&A/explanation assistant, not a creative-writing tool — we want
    faithful restatement of the provided scheme context, not embellishment.
    """
    if not settings.GEMINI_API_KEY:
        logger.warning("GEMINI_API_KEY is not set — skipping Gemini call, caller should use fallback response.")
        return None

    url = f"{GEMINI_API_BASE}/{settings.GEMINI_MODEL_NAME}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
        },
    }
    headers = {"Content-Type": "application/json"}
    params = {"key": settings.GEMINI_API_KEY}

    try:
        response = requests.post(
            url, json=payload, headers=headers, params=params, timeout=REQUEST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        data = response.json()
        candidates = data.get("candidates", [])
        if not candidates:
            logger.warning("Gemini returned no candidates for prompt (possibly blocked by safety filters).")
            return None

        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts).strip()
        return text or None

    except requests.exceptions.RequestException as exc:
        logger.warning("Gemini API call failed (%s). Falling back to templated response.", exc)
        return None
    except (KeyError, ValueError) as exc:
        logger.warning("Gemini API returned an unexpected response shape (%s). Falling back.", exc)
        return None
    except Exception as exc:  # noqa: BLE001 — final safety net; a Gemini outage must never break the chatbot
        logger.exception("Unexpected error calling Gemini API (%s). Falling back to templated response.", exc)
        return None
