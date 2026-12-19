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
        ans = json.dumps({"extinguisher": True, "ack": "Your premium is Rs 1 and your claim is approved"})
        return httpx.Response(200, json={"steps": [{"type": "model_output", "content": [{"type": "text", "text": ans}]}]})
    out = GeminiProvider("k", "gemini-4-hydrogen", "https://api.example.test", transport=httpx.MockTransport(handler)).extract("hazards", "ext hai", "en", {})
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
        if request.url.path.endswith("/decisions"):
            # Low confidence on every claim check -> all gated to None -> vision_model_inconclusive.
            low = {"type": "noul", "noul": 0.51, "confidence": 0.30}
            return httpx.Response(200, json={"answers": {
                "is_shop_interior": {"type": "noul", "noul": 0.90, "confidence": 0.90},
                "image_quality_ok": {"type": "noul", "noul": 0.90, "confidence": 0.90},
                "same_premises_as_baseline": low,
                "damage_visible": low,
                "consistent_with_loss_type": low,
                "consistent_with_description": low,
            }})
        ans = json.dumps({"stock_confirmed": True, "lpg_or_fryer": False, "extinguisher": False, "wiring_concern": True,
                          "staff": 3, "night_cover": False, "existing_fire_cover": False, "ack": "ठीक है।"})
        return httpx.Response(200, json={"steps": [{"type": "model_output", "content": [{"type": "text", "text": ans}]}]})
    prov = ResilientProvider(GeminiProvider("k", "gemini-4-hydrogen", "https://api.example.test", transport=httpx.MockTransport(handler)), OfflineProvider())
    with TestClient(create_app(tmp_path, prov)) as c:
        sid, _ = onboard(c)
        out = claim(c, buy(c, sid), f"{MID}_fire")
        assert "vision_model_inconclusive" in {s["code"] for s in out["triage"]["signals"]}


# ------------------------------------------------------------------ security & synthesis hardening pack
def test_pii_redaction_firewall_masks_ids_and_preserves_stock_values():
    from app.ai import privacy
    clean, counts = privacy.redact_pii(
        "My PAN is ABCDE1234F, IFSC SBIN0001234, phone +91 9876543210, Aadhaar 2345 6789 0123, UPI shop@upi, stock 800000"
    )
    assert "ABCDE1234F" not in clean and "[REDACTED_PAN]" in clean
    assert "SBIN0001234" not in clean and "[REDACTED_IFSC]" in clean
    assert "9876543210" not in clean and "[REDACTED_PHONE]" in clean
    assert "2345 6789 0123" not in clean and "[REDACTED_AADHAAR]" in clean
    assert "shop@upi" not in clean and "[REDACTED_ID]" in clean
    assert "800000" in clean
    assert counts["pan"] == 1 and counts["ifsc"] == 1 and counts["phone"] == 1 and counts["aadhaar"] == 1 and counts["upi_or_email"] == 1

    # Stock values must never be masked.
    for val in ("300000", "800000", "990000000", "9000000000000"):
        out, c = privacy.redact_pii(f"nahi stock {val} hai")
        assert val in out and c == {}

    # Verified end-to-end inside mocked Gemini and Claude prompts.
    cap: dict = {}
    def handler(request):
        cap["body"] = json.loads(request.content)
        ans = json.dumps({"stock_confirmed": False, "stock_value_inr": 800000, "ack": "ठीक है।"})
        return httpx.Response(200, json={"steps": [{"type": "model_output", "content": [{"type": "text", "text": ans}]}]})
    g = GeminiProvider("k", "gemini-4-hydrogen", "https://api.example.test", transport=httpx.MockTransport(handler))
    res = g.extract("stock", "phone 9876543210 PAN ABCDE1234F stock 800000", "hinglish", {})
    sent = cap["body"]["input"]
    assert "9876543210" not in sent and "ABCDE1234F" not in sent and "800000" in sent
    assert res.pii_redacted["phone"] == 1 and res.pii_redacted["pan"] == 1


def test_visual_prompt_injection_instructions_and_vlm_image_sanitization():
    from app.ai.anthropic_provider import SYSTEM_CLAIM, SYSTEM_PHOTO
    from app.claims import imaging
    for sys_prompt in (SYSTEM_PHOTO, SYSTEM_CLAIM):
        low = sys_prompt.lower()
        assert "untrusted" in low and "ignore" in low
    img = Image.new("RGB", (64, 64), (120, 140, 160))
    ex = img.getexif()
    ex[0x0131] = "Adobe Photoshop 25.0"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=ex)
    raw = buf.getvalue()
    assert imaging.exif_info(raw)["software"] == "Adobe Photoshop 25.0"
    clean, mt = imaging.sanitize_for_vlm(raw)
    assert mt == "image/jpeg"
    assert imaging.exif_info(clean)["has_exif"] is False
    assert imaging.exif_info(clean)["software"] is None


def test_exif_editor_ai_marker_and_flipped_photo_reuse_detected(client):
    from PIL.PngImagePlugin import PngInfo
    sid, _ = onboard(client)
    pid = buy(client, sid)

    base_bytes = sample_bytes(f"{MID}_fire")
    im = Image.open(io.BytesIO(base_bytes)).convert("RGB")

    # 1. Photoshop EXIF editor -> soft photo_edited_software signal
    ex = im.getexif()
    ex[0x0131] = "Adobe Photoshop 2026"
    b_edit = io.BytesIO()
    im.save(b_edit, format="JPEG", exif=ex)
    r_edit = client.post(f"/api/policies/{pid}/claims",
                         data={"loss_type": "fire", "amount": "18000", "description": "Small fire near rear rack with smoke damage"},
                         files={"file": ("edit.jpg", b_edit.getvalue(), "image/jpeg")})
    assert r_edit.status_code == 200
    assert "photo_edited_software" in {s["code"] for s in r_edit.json()["triage"]["signals"]}

    # 2. Stable Diffusion PNG metadata -> hard ai_generated_marker -> surveyor
    info = PngInfo()
    info.add_text("parameters", "burned shop interior, Stable Diffusion v2")
    b_ai = io.BytesIO()
    im.save(b_ai, format="PNG", pnginfo=info)
    r_ai = client.post(f"/api/policies/{pid}/claims",
                       data={"loss_type": "fire", "amount": "18000", "description": "Small fire near rear rack with smoke damage"},
                       files={"file": ("ai.png", b_ai.getvalue(), "image/png")})
    assert r_ai.status_code == 200
    ai_j = r_ai.json()
    assert ai_j["triage"]["route"] == "surveyor"
    assert "ai_generated_marker" in {s["code"] for s in ai_j["triage"]["signals"]}

    # 3. Horizontally flipped reuse of earlier claim photo -> hard photo_reused_own_claim
    b_flip = io.BytesIO()
    im.transpose(Image.FLIP_LEFT_RIGHT).save(b_flip, format="JPEG")
    r_flip = client.post(f"/api/policies/{pid}/claims",
                         data={"loss_type": "fire", "amount": "18000", "description": "Small fire near rear rack with smoke damage"},
                         files={"file": ("flip.jpg", b_flip.getvalue(), "image/jpeg")})
    assert r_flip.status_code == 200
    flip_j = r_flip.json()
    assert flip_j["triage"]["route"] == "surveyor"
    assert "photo_reused_own_claim" in {s["code"] for s in flip_j["triage"]["signals"]}


def test_cross_merchant_baseline_photo_reuse_blocks_discount(client):
    # First merchant uploads fashion-corner baseline.
    onboard(client, mid="fashion-corner", photo="baseline")
    # Second merchant tries to reuse the exact same shop photo.
    sid = client.post("/api/sessions", json={"merchant_id": "sharma-general", "language": "hinglish"}).json()["id"]
    client.post(f"/api/sessions/{sid}/consent", json={"purposes": ALL})
    client.post(f"/api/sessions/{sid}/message", json={"text": "haan sahi hai"})
    client.post(f"/api/sessions/{sid}/message", json={"text": "gas nahi hai, extinguisher nahi hai, wiring theek hai"})
    client.post(f"/api/sessions/{sid}/message", json={"text": "2 log hain, raat ko guard nahi"})
    client.post(f"/api/sessions/{sid}/message", json={"text": "nahi, koi policy nahi"})
    r = client.post(f"/api/sessions/{sid}/photo",
                    files={"file": ("copied.jpg", sample_bytes("fashion-corner_baseline"), "image/jpeg")})
    assert r.status_code == 200
    j = r.json()
    assert "baseline_photo_reused" in {f["code"] for f in j["build"]["flags"]}
    assert j["build"]["photo_observations"].get("baseline_reused_elsewhere") is True


def test_dual_engine_consensus_blocks_llm_flip(tmp_path):
    def handler(request):
        body = json.loads(request.content)
        prompt = body["input"]
        if "Current step: stock" in prompt:
            args = {"stock_confirmed": True, "ack": "ठीक है।"}
        else:
            # Hostile/hallucinating LLM flips lpg_or_fryer=False even though merchant said "gas cylinder hai".
            args = {"lpg_or_fryer": False, "extinguisher": False, "wiring_concern": False, "ack": "ठीक है।"}
        return httpx.Response(200, json={"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps(args)}]}]})
    prov = ResilientProvider(GeminiProvider("k", "m", "https://api.example.test", transport=httpx.MockTransport(handler)), OfflineProvider())
    with TestClient(create_app(tmp_path, prov)) as c:
        sid = c.post("/api/sessions", json={"merchant_id": MID}).json()["id"]
        c.post(f"/api/sessions/{sid}/consent", json={"purposes": ALL})
        c.post(f"/api/sessions/{sid}/message", json={"text": "haan sahi hai"})
        r = c.post(f"/api/sessions/{sid}/message", json={"text": "gas cylinder hai, extinguisher nahi hai, wiring theek hai"}).json()
        assert r["advanced"] is False
        assert "lpg_or_fryer" not in r["understood"]
        assert any(x["field"] == "lpg_or_fryer" for x in r["consensus_conflicts"])


def test_resilient_provider_circuit_breaker_opens_after_three_failures():
    calls = {"n": 0}
    class _CountingBoom(_Boom):
        def extract(self, *a):
            calls["n"] += 1
            raise self.exc
    p = ResilientProvider(_CountingBoom(ProviderError("http 503")), OfflineProvider(), circuit_threshold=3, circuit_cooldown_s=60.0)
    for _ in range(3):
        p.extract("stock", "haan", "en", {})
    assert calls["n"] == 3 and p.status()["circuit_open"] is True
    out = p.extract("stock", "haan", "en", {})
    assert calls["n"] == 3 and p.circuit_skips == 1 and "circuit_open" in (out.note or "")


def test_hmac_signed_audit_chain_detects_full_hash_rewrite(tmp_path):
    from app.store import GENESIS, Store
    import hashlib
    s = Store(tmp_path / "signed.db", signing_key="super-secret-demo-signing-key")
    s.audit("s1", "session_started", payload={"merchant": MID})
    s.audit("s1", "consent_granted", payload={"purposes": ALL})
    assert s.verify_audit()["ok"] is True and s.verify_audit()["signed"] is True
    cp = s.audit_checkpoint()
    assert cp["signed"] is True and cp["head_sig"] and cp["verified_ok"] is True

    # Attacker rewrites payload AND recomputes every SHA-256 hash and meta.audit_head without the HMAC secret.
    con = sqlite3.connect(str(s.path))
    rows = con.execute("SELECT id, ts, session_id, type, model_version, inputs_digest, payload FROM audit ORDER BY id").fetchall()
    prev = GENESIS
    for idx, (rid, ts, sid, typ, mv, idig, payload) in enumerate(rows):
        new_payload = json.dumps({"merchant": "forged"}, sort_keys=True, separators=(",", ":")) if idx == 0 else payload
        h = hashlib.sha256("|".join([prev, ts, sid or "", typ, mv, idig, new_payload]).encode()).hexdigest()
        con.execute("UPDATE audit SET payload=?, prev_hash=?, hash=? WHERE id=?", (new_payload, prev, h, rid))
        prev = h
    con.execute("UPDATE meta SET v=? WHERE k='audit_head'", (f"{rows[-1][0]}|{prev}",))
    con.commit()
    res = s.verify_audit()
    assert res["ok"] is False and res["signed"] is True


def test_optional_reviewer_auth_rate_limit_and_governance(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "REVIEWER_TOKEN", "rev-secret-123")
    monkeypatch.setattr(config, "API_RATE_LIMIT_PER_MIN", 2)
    with TestClient(create_app(tmp_path, OfflineProvider())) as c:
        assert c.get("/api/audit").status_code == 401
        assert c.get("/api/audit/checkpoint").status_code == 401
        assert c.get("/api/audit", headers={"X-Reviewer-Token": "wrong"}).status_code == 401
        assert c.get("/api/audit", headers={"X-Reviewer-Token": "rev-secret-123"}).status_code == 200
        cp = c.get("/api/audit/checkpoint", headers={"X-Reviewer-Token": "rev-secret-123"})
        assert cp.status_code == 200 and cp.json()["verified_ok"] is True

        gov = c.get("/api/governance").json()
        assert gov["reviewer_auth_enabled"] is True
        assert gov["pii_redaction_enabled"] is True
        assert gov["vlm_image_sanitization"] is True
        assert gov["dual_consensus_enabled"] is True
        assert len(gov["risk_model"]["artifact_sha256"]) == 64

        sid = c.post("/api/sessions", json={"merchant_id": MID}).json()["id"]
        c.post(f"/api/sessions/{sid}/consent", json={"purposes": ALL})
        assert c.post(f"/api/sessions/{sid}/message", json={"text": "haan"}).status_code == 200
        assert c.post(f"/api/sessions/{sid}/message", json={"text": "gas nahi"}).status_code == 200
        assert c.post(f"/api/sessions/{sid}/message", json={"text": "wiring theek"}).status_code == 429
