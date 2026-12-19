"""Regression tests for bugs found by the ECC security / FastAPI / silent-failure reviews (Dec 2026).
Each test pins one real failure: a double charge, a replayed decision, a crash on hostile input, a silent price drop."""
import io
import json
import sqlite3
import threading

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import synthetic
from app.ai import rules
from app.ai.base import ProviderError, safe_ack, validate_fields
from app.ai.factory import ResilientProvider
from app.ai.gemini_provider import GeminiProvider
from app.ai.offline_provider import OfflineProvider
from app.main import create_app
from app.underwriting import quote as quote_mod
from app.underwriting import risk_model
from conftest import sample_bytes
from test_api_e2e import ALL, MID, buy, claim, onboard

ANSWERS = {"stock_confirmed": True, "lpg_or_fryer": False, "extinguisher": False, "wiring_concern": False, "staff": 2, "night_cover": False}


# ------------------------------------------------------------------ payments and state machine
def test_double_pay_returns_same_policy(client):
    sid, _ = onboard(client)
    first = client.post(f"/api/sessions/{sid}/pay", json={})
    second = client.post(f"/api/sessions/{sid}/pay", json={})
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["policy"]["id"] == second.json()["policy"]["id"]
    assert second.json()["payment"]["ref"] == first.json()["payment"]["ref"]


def test_parallel_pay_creates_exactly_one_policy(client, app):
    sid, _ = onboard(client)
    codes: list[int] = []
    ts = [threading.Thread(target=lambda: codes.append(client.post(f"/api/sessions/{sid}/pay", json={}).status_code)) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert set(codes) == {200}
    n = sqlite3.connect(str(app.state.store.path)).execute("SELECT COUNT(*) FROM policies").fetchone()[0]
    assert n == 1


def test_consent_replay_cannot_reset_a_paid_session(client):
    sid, _ = onboard(client)
    pid = buy(client, sid)
    again = client.post(f"/api/sessions/{sid}/consent", json={"purposes": ALL}).json()
    assert again["step"] == "paid" and again["policy"]["id"] == pid


def test_whatif_needs_live_consent(client):
    sid, _ = onboard(client)
    client.post(f"/api/sessions/{sid}/consent/revoke")
    assert client.post(f"/api/sessions/{sid}/whatif", json={}).status_code == 403


# ------------------------------------------------------------------ claims
def test_claim_input_validation(client):
    sid, _ = onboard(client)
    pid = buy(client, sid)
    base = {"loss_type": "fire", "amount": "18000", "description": "x", "sample": f"{MID}_fire"}
    for patch in ({"amount": "nan"}, {"amount": "inf"}, {"amount": "-5"}, {"loss_type": "banana"}):
        assert client.post(f"/api/policies/{pid}/claims", data={**base, **patch}).status_code == 400, patch
    assert client.post(f"/api/policies/{pid}/claims", data={**base, "description": "x" * 5000}).status_code == 422
    assert client.get(f"/api/policies/{pid}").json()["claims"] == []


def test_claim_idempotency_key_prevents_duplicates(client):
    sid, _ = onboard(client)
    pid = buy(client, sid)
    d = {"loss_type": "fire", "amount": "18000", "description": "small fire near rack, smoke damage", "sample": f"{MID}_fire"}
    a = client.post(f"/api/policies/{pid}/claims", data=d, headers={"Idempotency-Key": "k-1"}).json()
    b = client.post(f"/api/policies/{pid}/claims", data=d, headers={"Idempotency-Key": "k-1"}).json()
    assert a["id"] == b["id"] and len(client.get(f"/api/policies/{pid}").json()["claims"]) == 1
    assert "photo_reused_own_claim" not in {s["code"] for s in b["triage"]["signals"]}


def test_a_decided_claim_cannot_be_decided_again(client):
    sid, _ = onboard(client)
    c = claim(client, buy(client, sid), f"{MID}_fire")
    assert client.post(f"/api/claims/{c['id']}/decision", json={"action": "approve_for_payment"}).status_code == 200
    r = client.post(f"/api/claims/{c['id']}/decision", json={"action": "decline", "note": "changed my mind entirely"})
    assert r.status_code == 409
    assert client.get(f"/api/claims/{c['id']}").json()["status"] == "approved"


def test_request_info_and_surveyor_stay_open_for_a_final_decision(client):
    sid, _ = onboard(client)
    c = claim(client, buy(client, sid), f"{MID}_fire")
    for action in ("request_info", "send_surveyor", "approve_for_payment"):
        assert client.post(f"/api/claims/{c['id']}/decision", json={"action": action}).status_code == 200, action


def test_audit_limit_is_bounded(client):
    assert client.get("/api/audit", params={"limit": -1}).status_code == 422
    assert client.get("/api/audit", params={"limit": 100000}).status_code == 422


def test_oversized_text_is_rejected(client):
    sid = client.post("/api/sessions", json={"merchant_id": MID}).json()["id"]
    client.post(f"/api/sessions/{sid}/consent", json={"purposes": ALL})
    assert client.post(f"/api/sessions/{sid}/message", json={"text": "a" * 100_000}).status_code == 422


# ------------------------------------------------------------------ audit log
def test_deleting_the_tail_of_the_audit_log_is_detected(client, app):
    sid, _ = onboard(client)
    buy(client, sid)
    assert client.get("/api/audit/verify").json()["ok"] is True
    con = sqlite3.connect(str(app.state.store.path))
    con.execute("DELETE FROM audit WHERE id IN (SELECT id FROM audit ORDER BY id DESC LIMIT 2)")
    con.commit()
    assert client.get("/api/audit/verify").json()["ok"] is False


def test_wiping_the_audit_log_is_detected(client, app):
    onboard(client)
    con = sqlite3.connect(str(app.state.store.path))
    con.execute("DELETE FROM audit")
    con.commit()
    assert client.get("/api/audit/verify").json()["ok"] is False


# ------------------------------------------------------------------ hostile images
def _png(size):
    buf = io.BytesIO()
    Image.new("L", size).save(buf, "PNG")
    return buf.getvalue()


def test_decompression_bomb_is_rejected_not_decoded(client):
    sid, _ = onboard(client)
    pid = buy(client, sid)
    bomb = _png((6000, 6000))                              # 36 megapixels, a few KB on the wire
    assert len(bomb) < 100_000
    r = client.post(f"/api/policies/{pid}/claims", data={"loss_type": "fire", "amount": "1000", "description": "x"},
                    files={"file": ("bomb.png", bomb, "image/png")})
    assert r.status_code == 400


def test_gif_is_rejected(client):
    sid, _ = onboard(client)
    pid = buy(client, sid)
    buf = io.BytesIO()
    Image.new("P", (20, 20)).save(buf, "GIF")
    r = client.post(f"/api/policies/{pid}/claims", data={"loss_type": "fire", "amount": "1000", "description": "x"},
                    files={"file": ("a.gif", buf.getvalue(), "image/gif")})
    assert r.status_code == 400


# ------------------------------------------------------------------ the model proposes, code validates
@pytest.mark.parametrize("bad", [1e999, float("inf"), float("nan"), True, 2.5, -1, "lots", None, 51])
def test_staff_validator_never_raises_and_never_accepts_garbage(bad):
    clean, _ = validate_fields("premises", {"staff": bad, "night_cover": True})
    assert "staff" not in clean and clean["night_cover"] is True


@pytest.mark.parametrize("ack,ok", [("ठीक है, समझ गया।", True), ("Got it, thanks.", True),
                                    ("Your premium is Rs 1.", False), ("Claim approved!", False), ("₹500 only", False),
                                    ("see https://x.example", False), ("आपका प्रीमियम कम है", False), (None, False), (5, False)])
def test_model_ack_cannot_carry_money_or_decisions(ack, ok):
    assert (safe_ack(ack) is not None) is ok


def test_provider_ack_is_sanitised_end_to_end():
    def handler(request):
        name = json.loads(request.content)["toolConfig"]["functionCallingConfig"]["allowedFunctionNames"][0]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"functionCall": {"name": name, "args": {
            "extinguisher": True, "ack": "Your premium is Rs 1 and your claim is approved"}}}]}}]})
    out = GeminiProvider("k", "m", "https://api.example.test", transport=httpx.MockTransport(handler)).extract("hazards", "ext hai", "en", {})
    assert out.ack is None and out.fields == {"extinguisher": True}


class _Boom:
    mode, model = "gemini", "m"

    def __init__(self, exc):
        self.exc = exc

    def extract(self, *a):
        raise self.exc

    def observe_photo(self, *a):
        raise self.exc

    def assess_claim(self, *a):
        raise self.exc

    def status(self):
        return {"mode": "gemini", "model": "m", "ai_core": True, "label": "Gemini (m)", "detail": "live"}


@pytest.mark.parametrize("exc", [TypeError("x"), OverflowError("inf"), AttributeError("list"), KeyError("k"), ProviderError("http 429")])
def test_any_model_side_failure_falls_back_and_is_never_a_500(exc):
    p = ResilientProvider(_Boom(exc), OfflineProvider())
    out = p.extract("hazards", "gas nahi hai, extinguisher hai, wiring theek hai", "hinglish", {})
    assert out.source == "offline_rules" and out.fields["extinguisher"] is True
    img = sample_bytes("fashion-corner_baseline")
    assert p.observe_photo(img, "image/jpeg", {})["source"] == "offline_stats" and p.assess_claim(None, img, "image/jpeg", "fire", "d", {}) is None


def test_badge_reports_degraded_when_the_model_is_failing():
    p = ResilientProvider(_Boom(ProviderError("http 401")), OfflineProvider())
    assert p.status()["ai_core"] is True                    # nothing has failed yet
    p.extract("stock", "haan", "en", {})
    s = p.status()
    assert s["ai_core"] is False and "DEGRADED" in s["label"] and s["failures"] == 1


# ------------------------------------------------------------------ silent price drops
@pytest.mark.parametrize("text", ["I don't have a fire extinguisher", "we dont have extinguisher", "no fire extinguisher, haven't got one"])
def test_english_contractions_are_negations(text):
    assert rules.extract("hazards", text).get("extinguisher") is False


def test_unanswered_wiring_is_asked_not_assumed_fine(client):
    sid = client.post("/api/sessions", json={"merchant_id": MID}).json()["id"]
    client.post(f"/api/sessions/{sid}/consent", json={"purposes": ALL})
    client.post(f"/api/sessions/{sid}/message", json={"text": "haan sahi hai"})
    r = client.post(f"/api/sessions/{sid}/message", json={"text": "gas nahi hai, extinguisher hai"}).json()
    assert r["advanced"] is False and r["step"] == "hazards" and "wiring" in r["reply"].lower()


def test_unusable_photo_does_not_change_the_price():
    m, series = synthetic.get_merchant(MID), synthetic.settlement_series(MID)
    none = quote_mod.build(m, series, ANSWERS, None)
    black = quote_mod.build(m, series, ANSWERS, {"image_quality_ok": False, "clutter": 0.0, "is_shop_interior": None})
    nan = quote_mod.build(m, series, ANSWERS, {"image_quality_ok": True, "clutter": float("nan")})
    assert black["quote"]["total"] == none["quote"]["total"] and nan["quote"]["total"] == none["quote"]["total"]
    assert any(f["code"] == "photo_unusable" for f in black["flags"])


def test_non_finite_model_loading_goes_to_referral(monkeypatch):
    real = risk_model.assess
    monkeypatch.setattr(risk_model, "assess", lambda f: {**real(f), "requested_loading": float("nan")})
    out = quote_mod.build(synthetic.get_merchant(MID), synthetic.settlement_series(MID), ANSWERS, None)
    assert out["quote"]["guardrail"]["applied"] == 0.25 and out["passport"]["referral"]["required"] is True


# ------------------------------------------------------------------ vision output
def test_all_null_vision_result_is_inconclusive_not_clean(tmp_path):
    def handler(request):
        name = json.loads(request.content)["toolConfig"]["functionCallingConfig"]["allowedFunctionNames"][0]
        args = {"record_answers": {"stock_confirmed": True, "lpg_or_fryer": False, "extinguisher": False, "wiring_concern": True,
                               "staff": 3, "night_cover": False, "existing_fire_cover": False, "ack": "ठीक है।"},
                "record_shop_observations": {"image_quality_ok": True, "clutter": 0.3, "notes": "n"},
                "record_claim_observations": {"summary": "cannot tell"}}[name]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"functionCall": {"name": name, "args": args}}]}}]})
    prov = ResilientProvider(GeminiProvider("k", "m", "https://api.example.test", transport=httpx.MockTransport(handler)), OfflineProvider())
    with TestClient(create_app(tmp_path, prov)) as c:
        sid, _ = onboard(c)
        out = claim(c, buy(c, sid), f"{MID}_fire")
        assert "vision_model_inconclusive" in {s["code"] for s in out["triage"]["signals"]}
