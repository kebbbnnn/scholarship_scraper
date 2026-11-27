"""LLM client protocol and Ghost (Gemini) adapter supporting embedded and HTTP proxy modes."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any, Protocol

import httpx

LOGGER = logging.getLogger(__name__)

DEFAULT_LLM_MODEL = "gemini"
DEFAULT_LLM_TIMEOUT_SECONDS = 90.0
DEFAULT_LLM_DELAY_SECONDS = 2.0
DEFAULT_LLM_MAX_RETRIES = 2

_RATE_LIMIT_MARKERS = (
    "rate limit",
    "rate_limit",
    "429",
    "captcha",
    "too many requests",
)


class LlmError(RuntimeError):
    """Raised when an LLM completion fails after retries or returns unusable output."""


class LlmRateLimitError(LlmError):
    """Raised when the upstream LLM provider enforces rate limiting or a CAPTCHA challenge."""


class LlmClient(Protocol):
    """Minimal stateless text-completion interface for dependency-injected extraction."""

    @property
    def model(self) -> str:
        """Model identifier sent to the LLM backend."""

    @property
    def engine_label(self) -> str:
        """Short telemetry label recorded in scraper_runs.engine_used."""

    def complete(self, prompt: str) -> str:
        """Send a single stateless user prompt and return the model's reply text."""

    def close(self) -> None:
        """Release any underlying HTTP clients or embedded runtime threads."""


class GhostGeminiClient:
    """Stateless client for kebbbnnn/ghost targeting Gemini (in-process or external HTTP proxy)."""

    def __init__(
        self,
        model: str = DEFAULT_LLM_MODEL,
        ghost_base_url: str | None = None,
        timeout_seconds: float = DEFAULT_LLM_TIMEOUT_SECONDS,
        delay_seconds: float = DEFAULT_LLM_DELAY_SECONDS,
        max_retries: int = DEFAULT_LLM_MAX_RETRIES,
        http_client: httpx.Client | None = None,
        ghost_factory: Callable[[], Any] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self._model = model.strip() or DEFAULT_LLM_MODEL
        self._ghost_base_url = (ghost_base_url or "").strip().rstrip("/") or None
        self._timeout_seconds = max(5.0, float(timeout_seconds))
        self._delay_seconds = max(0.0, float(delay_seconds))
        self._max_retries = max(0, int(max_retries))
        self._http_client = http_client
        self._owns_http_client = http_client is None
        self._ghost_factory = ghost_factory
        self._ghost_instance: Any = None
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._last_call_at: float | None = None

    @property
    def model(self) -> str:
        return self._model

    @property
    def engine_label(self) -> str:
        if self._ghost_base_url:
            return f"ghost-http-{self._model}"
        return f"ghost-{self._model}"

    def complete(self, prompt: str) -> str:
        """Send a single stateless user-turn prompt to Ghost and return response text."""
        last_error: Exception | None = None

        for attempt in range(self._max_retries + 1):
            self._enforce_pacing()
            try:
                if self._ghost_base_url:
                    text = self._complete_via_http(prompt)
                else:
                    text = self._complete_embedded(prompt)

                cleaned = text.strip()
                if not cleaned:
                    raise LlmError("Ghost returned an empty response.")
                return cleaned
            except LlmRateLimitError:
                raise
            except Exception as exc:
                if _looks_like_rate_limit_exception(exc):
                    raise LlmRateLimitError(str(exc)) from exc

                last_error = exc
                if attempt < self._max_retries:
                    backoff = max(1.0, self._delay_seconds) * (attempt + 1)
                    LOGGER.warning(
                        "Ghost %s call failed (attempt %d/%d): %s; retrying in %.1fs",
                        self._model,
                        attempt + 1,
                        self._max_retries + 1,
                        exc,
                        backoff,
                    )
                    self._sleep(backoff)
                    continue
                break

        raise LlmError(f"Ghost {self._model} completion failed: {last_error}") from last_error

    def close(self) -> None:
        if self._ghost_instance is not None:
            try:
                self._ghost_instance.close()
            except Exception:
                pass
            self._ghost_instance = None

        if self._owns_http_client and self._http_client is not None:
            try:
                self._http_client.close()
            except Exception:
                pass
            self._http_client = None

    def _enforce_pacing(self) -> None:
        if self._delay_seconds <= 0.0:
            self._last_call_at = self._clock()
            return
        now = self._clock()
        if self._last_call_at is not None:
            elapsed = now - self._last_call_at
            remaining = self._delay_seconds - elapsed
            if remaining > 0:
                self._sleep(remaining)
        self._last_call_at = self._clock()

    def _complete_embedded(self, prompt: str) -> str:
        ghost_client = self._ensure_embedded_ghost()
        # Single user-role message without conversation_id keeps calls stateless and avoids
        # Ghost's coding-assistant GEMINI_PROVIDER_OVERRIDE on system messages.
        response = ghost_client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
            stream=False,
        )
        return _extract_completion_text(response)

    def _complete_via_http(self, prompt: str) -> str:
        assert self._ghost_base_url is not None
        http = self._ensure_http_client()
        endpoint = f"{self._ghost_base_url}/v1/chat/completions"
        response = http.post(
            endpoint,
            json={
                "model": self._model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            },
        )
        if response.status_code == 429:
            raise LlmRateLimitError("Ghost proxy returned HTTP 429 (rate limited).")
        if response.status_code >= 400:
            detail = response.text[:300]
            if _text_indicates_rate_limit(detail):
                raise LlmRateLimitError(f"Ghost proxy rate limited ({response.status_code}): {detail}")
            raise LlmError(f"Ghost proxy HTTP {response.status_code}: {detail}")

        payload = response.json()
        if isinstance(payload, dict) and payload.get("error"):
            err = payload["error"]
            err_msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            err_type = err.get("type", "") if isinstance(err, dict) else ""
            if err_type == "rate_limit_error" or _text_indicates_rate_limit(err_msg):
                raise LlmRateLimitError(err_msg)
            raise LlmError(err_msg)
        return _extract_completion_text(payload)

    def _ensure_embedded_ghost(self) -> Any:
        if self._ghost_instance is not None:
            return self._ghost_instance
        if self._ghost_factory is not None:
            self._ghost_instance = self._ghost_factory()
            return self._ghost_instance
        try:
            from ghost import Ghost
        except ImportError as exc:
            raise LlmError(
                "The 'ghost' package is not installed. Run `uv sync` to install "
                "kebbbnnn/ghost, or configure GHOST_BASE_URL to target an external ghost-server."
            ) from exc
        self._ghost_instance = Ghost()
        return self._ghost_instance

    def _ensure_http_client(self) -> httpx.Client:
        if self._http_client is None:
            self._http_client = httpx.Client(
                timeout=self._timeout_seconds,
                follow_redirects=True,
            )
            self._owns_http_client = True
        return self._http_client


def _extract_completion_text(response: Any) -> str:
    if isinstance(response, str):
        return response
    if isinstance(response, dict):
        if response.get("error"):
            err = response["error"]
            err_msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            if _text_indicates_rate_limit(err_msg):
                raise LlmRateLimitError(err_msg)
            raise LlmError(err_msg)
        choices = response.get("choices") or []
        if not choices:
            return ""
        first_choice = choices[0] if isinstance(choices[0], dict) else {}
        message = first_choice.get("message") or {}
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content
        if message.get("tool_calls"):
            raise LlmError(
                "Ghost intercepted the model reply as tool_calls instead of plain text JSON "
                "(avoid reserved JSON keys 'name', 'tool', or 'function')."
            )
        return ""
    choices_attr = getattr(response, "choices", None)
    if choices_attr:
        message = getattr(choices_attr[0], "message", None)
        content = getattr(message, "content", None)
        return content if isinstance(content, str) else ""
    return ""


def _looks_like_rate_limit_exception(exc: Exception) -> bool:
    exc_name = type(exc).__name__.lower()
    if "ratelimit" in exc_name:
        return True
    return _text_indicates_rate_limit(str(exc))


def _text_indicates_rate_limit(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in _RATE_LIMIT_MARKERS)
