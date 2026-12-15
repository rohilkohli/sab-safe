"""Choose the provider, and wrap it so a failed model call degrades to offline rules instead of breaking onboarding."""
from __future__ import annotations

import logging

from .. import config
from .anthropic_provider import ClaudeProvider
from .base import Extraction, Provider, ProviderError
from .gemini_provider import GeminiProvider
from .offline_provider import OfflineProvider

log = logging.getLogger("sabsafe.ai")


class ResilientProvider:
    """Calls the primary provider; on any model-side failure falls back to offline rules and says so.

    The status reports what actually happened on the last call, so a bad key or an exhausted quota shows as
    degraded in the badge instead of claiming the AI is live."""

    def __init__(self, primary: Provider, fallback: Provider):
        self.primary, self.fallback = primary, fallback
        self.mode, self.model = primary.mode, primary.model
        self.last_error: str | None = None
        self.calls = self.failures = 0

    def _ok(self) -> None:
        self.calls += 1
        self.last_error = None

    def _fail(self, e: Exception) -> str:
        self.calls += 1
        self.failures += 1
        self.last_error = f"{type(e).__name__}: {e}" if not isinstance(e, ProviderError) else str(e)
        log.warning("model call failed (%s); using offline rules", self.last_error)
        return self.last_error

    def extract(self, step, text, language, context) -> Extraction:
        try:
            out = self.primary.extract(step, text, language, context)
            self._ok()
            return out
        except Exception as e:  # noqa: BLE001  any model-side failure degrades to rules; it is recorded, never hidden
            err = self._fail(e)
            out = self.fallback.extract(step, text, language, context)
            out.note = f"{self.primary.mode}_error: {err}; used offline rules"
            return out

    def observe_photo(self, image, media_type, context) -> dict:
        try:
            out = self.primary.observe_photo(image, media_type, context)
            self._ok()
            return out
        except Exception as e:  # noqa: BLE001
            err = self._fail(e)
            out = self.fallback.observe_photo(image, media_type, context)
            out["note"] = f"{self.primary.mode}_error: {err}; used offline stats"
            return out

    def assess_claim(self, baseline, claim, media_type, loss_type, description, context):
        try:
            out = self.primary.assess_claim(baseline, claim, media_type, loss_type, description, context)
            self._ok()
            return out
        except Exception as e:  # noqa: BLE001
            self._fail(e)
            return None

    def status(self) -> dict:
        s = dict(self.primary.status())
        s["calls"], s["failures"] = self.calls, self.failures
        if self.last_error:
            s["ai_core"] = False
            s["label"] = f"{s['label']} - DEGRADED, offline rules in use"
            s["detail"] = f"Last model call failed ({self.last_error}); offline rules were used for that call."
        return s


_provider: Provider | None = None


def build_provider() -> Provider:
    mode = config.AI_PROVIDER
    a_key, g_key = config.ANTHROPIC_API_KEY, config.GEMINI_API_KEY
    if mode == "offline":
        return OfflineProvider()
    if mode == "anthropic" and not a_key:
        raise RuntimeError("AI_PROVIDER=anthropic requires ANTHROPIC_API_KEY")
    if mode == "gemini" and not g_key:
        raise RuntimeError("AI_PROVIDER=gemini requires GEMINI_API_KEY")
    if mode == "anthropic" or (mode == "auto" and a_key):
        primary: Provider = ClaudeProvider(a_key, config.ANTHROPIC_MODEL, config.ANTHROPIC_URL, config.AI_TIMEOUT_S)
    elif mode == "gemini" or (mode == "auto" and g_key):
        primary = GeminiProvider(g_key, config.GEMINI_MODEL, config.GEMINI_URL, config.AI_TIMEOUT_S)
    else:
        return OfflineProvider()
    return ResilientProvider(primary, OfflineProvider())


def get_provider() -> Provider:
    global _provider
    if _provider is None:
        _provider = build_provider()
    return _provider


def set_provider(p: Provider | None) -> None:
    """Test hook."""
    global _provider
    _provider = p
