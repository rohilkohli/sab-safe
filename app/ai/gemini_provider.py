"""Gemini provider (Google Gemini API, generateContent over httpx).

Same contract as the Claude provider: every call forces ONE function (toolConfig mode ANY with
allowedFunctionNames), so the model must return structured JSON, which the validator in base.py then
whitelists and range-checks. The prompts and tool schemas are shared with the Claude provider.

A free API key from Google AI Studio is enough (set GEMINI_API_KEY).

NOTE: tested against a mocked HTTP transport only. Run it with a real key to exercise the live model.
"""
from __future__ import annotations

import time

import httpx

from .anthropic_provider import (SYSTEM_CLAIM, SYSTEM_EXTRACT, SYSTEM_PHOTO, TOOL_ANSWERS, TOOL_CLAIM,
                                 TOOL_PHOTO, _b64)
from .base import PHOTO_KEYS, Extraction, ProviderError, _only, safe_ack, validate_fields

_KEEP = {"description", "enum", "minimum", "maximum", "maxItems", "required"}


def to_gemini_schema(s: dict) -> dict:
    """JSON-schema subset -> Gemini Schema. Type lists like ["boolean","null"] become nullable; unknown keys are dropped."""
    out: dict = {}
    t = s.get("type")
    if isinstance(t, list):
        non_null = [x for x in t if x != "null"]
        out["type"] = (non_null[0] if non_null else "string").upper()
        if "null" in t:
            out["nullable"] = True
    elif t:
        out["type"] = str(t).upper()
    for k in _KEEP & s.keys():
        out[k] = s[k]
    if "properties" in s:
        out["properties"] = {k: to_gemini_schema(v) for k, v in s["properties"].items()}
    if "items" in s:
        out["items"] = to_gemini_schema(s["items"])
    return out


def _declaration(tool: dict) -> dict:
    return {"name": tool["name"], "description": tool["description"], "parameters": to_gemini_schema(tool["input_schema"])}


def _img(data: bytes, media_type: str) -> dict:
    return {"inlineData": {"mimeType": media_type, "data": _b64(data)}}


class GeminiProvider:
    mode = "gemini"

    def __init__(self, api_key: str, model: str, base_url: str = "https://generativelanguage.googleapis.com",
                 timeout: float = 40.0, transport: httpx.BaseTransport | None = None):
        self.model = model
        self._client = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout, transport=transport,
                                    headers={"x-goog-api-key": api_key, "content-type": "application/json"})

    # Gemini 3 "thinking" tokens count against maxOutputTokens. With a small cap the model can spend the whole
    # budget thinking and return an empty candidate (finishReason MAX_TOKENS), so the cap is generous; the
    # structured answer itself is small and only tokens actually used are billed.
    def _call(self, system: str, parts: list[dict], tool: dict, max_tokens: int = 4096) -> dict:
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": parts}],
                "tools": [{"functionDeclarations": [_declaration(tool)]}],
                "toolConfig": {"functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": [tool["name"]]}},
                "generationConfig": {"temperature": 0, "maxOutputTokens": max_tokens}}
        try:
            r = self._client.post(f"/v1beta/models/{self.model}:generateContent", json=body)
        except httpx.HTTPError as e:
            raise ProviderError(f"network: {type(e).__name__}") from e
        if r.status_code != 200:
            raise ProviderError(f"http {r.status_code}")
        try:
            candidates = r.json().get("candidates") or []
        except ValueError as e:
            raise ProviderError("invalid json") from e
        for c in candidates:
            for p in (c.get("content") or {}).get("parts") or []:
                fc = p.get("functionCall")
                if isinstance(fc, dict) and fc.get("name") == tool["name"] and isinstance(fc.get("args"), dict):
                    return fc["args"]
        reasons = [str(c.get("finishReason")) for c in candidates if isinstance(c, dict) and c.get("finishReason")]
        raise ProviderError("no functionCall part" + (f" (finishReason {reasons[0]})" if reasons else ""))

    def extract(self, step: str, text: str, language: str, context: dict) -> Extraction:
        t0 = time.time()
        safe = text.replace("</merchant_message>", "").strip()[:800]
        prompt = (f"Current step: {step}\nQuestion the merchant was just asked: {context.get('question', '')}\n"
                  f"Preferred language: {language}\n<merchant_message>\n{safe}\n</merchant_message>")
        raw = self._call(SYSTEM_EXTRACT, [{"text": prompt}], TOOL_ANSWERS)
        ack = raw.pop("ack", None)
        fields, rejected = validate_fields(step, raw)
        ack = safe_ack(ack)
        return Extraction(fields=fields, ack=ack, source="gemini", model=self.model,
                          latency_ms=int((time.time() - t0) * 1000), rejected=rejected, proposed=dict(raw))

    def observe_photo(self, image: bytes, media_type: str, context: dict) -> dict:
        parts = [_img(image, media_type), {"text": f"Trade: {context.get('trade', 'unknown')}. Assess this shop photo."}]
        raw = _only(self._call(SYSTEM_PHOTO, parts, TOOL_PHOTO), PHOTO_KEYS)
        clutter = raw.get("clutter")
        ok = isinstance(clutter, (int, float)) and not isinstance(clutter, bool) and clutter == clutter
        raw["clutter"] = round(min(1.0, max(0.0, float(clutter))), 2) if ok else 0.3
        raw["notes"] = str(raw.get("notes", ""))[:200]
        return {**raw, "source": "gemini_vision", "model": self.model}

    def assess_claim(self, baseline: bytes | None, claim: bytes, media_type: str, loss_type: str,
                     description: str, context: dict) -> dict | None:
        parts: list[dict] = []
        if baseline:
            parts += [{"text": "Image 1: baseline photo at onboarding."}, _img(baseline, media_type)]
        parts += [{"text": "Image 2: photo submitted with the claim."}, _img(claim, media_type),
                  {"text": f"Stated loss type: {loss_type}.\n<claimant_description>\n{description.replace('</claimant_description>', '')[:600]}\n</claimant_description>"}]
        raw = self._call(SYSTEM_CLAIM, parts, TOOL_CLAIM)
        c = raw.get("concerns")
        raw["concerns"] = [str(x)[:120] for x in c][:4] if isinstance(c, list) else []
        raw["summary"] = str(raw.get("summary") or "")[:250]
        return {**raw, "source": "gemini_vision", "model": self.model}

    def status(self) -> dict:
        return {"mode": "gemini", "model": self.model, "ai_core": True, "label": f"Gemini ({self.model})",
                "detail": "Language understanding and photo reading use the Gemini API."}
