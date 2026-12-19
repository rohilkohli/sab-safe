"""Sab Safe API (FastAPI).

Flow: consent -> stock check -> hazards -> premises -> existing cover -> photo -> Risk Passport + quote -> simulated pay -> claims.
Side-effect-free AI checks: /api/redteam (try to trick the AI) and /api/eval/* (accuracy scoreboard).
Everything the AI reads is validated by code; price comes from the filed rate card plus a clamped loading.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import math
import secrets
import threading
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from . import compliance, config, flow, pilot, redteam, synthetic
from .accuracy import score as accuracy_score
from .accuracy.golden import GOLDEN
from .ai import factory, rules
from .ai.base import Provider, missing_required, validate_fields
from .claims import imaging, triage as triage_mod
from .store import Store, digest
from .underwriting import quote as quote_mod
from .underwriting import ratecard, risk_model

MAX_UPLOAD = 6 * 1024 * 1024
MEDIA = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"), "WEBP": ("image/webp", "webp")}
DECISIONS = {"approve_for_payment": "approved", "request_info": "info_requested", "send_surveyor": "surveyor_assigned", "decline": "declined"}

def _sample_labels() -> dict[str, str]:
    out: dict[str, str] = {}
    for m in synthetic.MERCHANTS.values():
        out[f"{m['id']}_baseline"] = f"{m['name']} - shop photo"
        out[f"{m['id']}_fire"] = f"Fire damage ({m['name']})"
        out[f"{m['id']}_theft"] = f"Theft, emptied shelves ({m['name']})"
        out[f"{m['id']}_unchanged"] = f"Photo showing no damage ({m['name']})"
    out["blurry_claim"] = "Blurry, dark claim photo"
    return out


SAMPLE_LABELS = _sample_labels()


class ConsentBody(BaseModel):
    purposes: list[str] = Field(max_length=8)


class MessageBody(BaseModel):
    text: str = Field(max_length=2000)


class NewSession(BaseModel):
    merchant_id: str = Field(max_length=60)
    language: str = Field("hinglish", max_length=12)


class WhatIf(BaseModel):
    extinguisher: bool = False
    wiring_fixed: bool = False
    night_cover: bool = False
    tidy: bool = False


class PayBody(BaseModel):
    peak_topup: bool = False


class RedTeamBody(BaseModel):
    mode: str = Field(max_length=20)                       # reader | model_output | price
    step: str = Field("hazards", max_length=20)
    text: str = Field("", max_length=redteam.MAX_TEXT)
    raw: dict | None = None
    requested_loading: float | str | None = None


class DecisionBody(BaseModel):
    action: str = Field(max_length=40)
    note: str = Field("", max_length=1000)


class TtsBody(BaseModel):
    text: str = Field(max_length=300)
    language: str = Field("hinglish", max_length=12)


AUDIO_MIMES = {"audio/wav", "audio/mp3", "audio/mpeg", "audio/aac", "audio/ogg", "audio/flac", "audio/m4a", "audio/opus", "audio/webm"}
MAX_AUDIO_UPLOAD = 5 * 1024 * 1024


def create_app(data_dir: Path | None = None, provider: Provider | None = None) -> FastAPI:
    data_dir = Path(data_dir or config.DATA_DIR)
    upload_dir = data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    store = Store(data_dir / "sabsafe.db")
    ai = provider or factory.get_provider()
    pilot.seed_simulated(store)
    app = FastAPI(title="Sab Safe", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.store, app.state.ai = store, ai

    # ----------------------------------------------------------------- helpers
    def sess(sid: str) -> dict:
        s = store.get_session(sid)
        if not s:
            raise HTTPException(404, "session not found")
        return s

    def need_consent(sid: str, *purposes: str) -> None:
        missing = [p for p in purposes if p not in store.active_purposes(sid)]
        if missing:
            raise HTTPException(403, {"error": "consent_required", "missing": missing})

    pay_lock = threading.Lock()
    claim_lock = threading.Lock()
    api_limit = redteam.RateLimit(config.API_RATE_LIMIT_PER_MIN)

    def require_reviewer(x_reviewer_token: str | None) -> None:
        if config.REVIEWER_TOKEN:
            if not x_reviewer_token or not secrets.compare_digest(x_reviewer_token, config.REVIEWER_TOKEN):
                raise HTTPException(401, "reviewer authentication required")

    def need_rate_slot() -> None:
        if not api_limit.allow():
            raise HTTPException(429, "too many requests, please wait a minute")

    def pay_ref(sid: str, pol_id: str) -> str:
        return "SIM-UPI-" + digest([sid, pol_id])[:10].upper()

    def paid_response(s: dict, pol: dict) -> dict:
        return {**view(s), "payment": {"ref": pay_ref(s["id"], pol["id"]), "simulated": True, "premium_received_in_advance": True,
                                       "note": "Simulated UPI payment: no money moved. Premium is collected in full before cover starts (Insurance Act s.64VB)."}}

    def merchant_of(s: dict) -> dict:
        return synthetic.get_merchant(s["merchant_id"])

    def question(s: dict) -> str:
        lang, step, a = s["language"], s["step"], s["answers"] or {}
        if step == "stock":
            if a.get("stock_confirmed") is False and "stock_value_inr" not in a:
                return flow.pick(flow.QUESTIONS["stock_value"], lang)
            est = ((s["result"] or {}).get("pre") or {}).get("stock_estimate")
            if est:
                return flow.stock_question(lang, est["low"], est["high"], flow.TRADE_LABEL[merchant_of(s)["trade"]])
        return flow.pick(flow.QUESTIONS[step], lang) if step in flow.QUESTIONS else ""

    def view(s: dict) -> dict:
        s = store.get_session(s["id"])
        m = merchant_of(s)
        pol = store.get_policy(s["policy_id"]) if s["policy_id"] else None
        return {"id": s["id"], "merchant": {k: m[k] for k in ("id", "name", "owner", "trade", "city", "vintage_years", "soundbox_id")},
                "language": s["language"], "step": s["step"], "question": question(s), "answers": s["answers"],
                "consents": store.consents(s["id"]), "consent_active": bool(s["consent_active"]),
                "pre": (s["result"] or {}).get("pre"), "build": (s["result"] or {}).get("build"),
                "policy": ({"id": pol["id"], "start_at": pol["start_at"], "end_at": pol["end_at"], "status": pol["status"],
                            "total_paid": pol["quote"].get("total_paid")} if pol else None),
                "ai": ai.status()}

    def claim_view(c: dict) -> dict:
        pol = store.get_policy(c["policy_id"])
        base = store.photos(session_id=pol["session_id"], kind="baseline")
        m = synthetic.get_merchant(c["merchant_id"])
        t = dict(c["triage"])
        return {**c, "triage": t, "merchant_name": m["name"], "trade": m["trade"],
                "photo_url": f"/api/photos/{c['photo_id']}",
                "baseline_url": f"/api/photos/{base[-1]['id']}" if base else None}

    def compute(s: dict, photo_obs: dict | None) -> dict:
        m = merchant_of(s)
        series = synthetic.settlement_series(m["id"])
        built = quote_mod.build(m, series, s["answers"], photo_obs)
        built["photo_observations"] = photo_obs
        q, p = built["quote"], built["passport"]
        store.audit(s["id"], "risk_assessment", model_version=risk_model.MODEL_VERSION,
                    inputs={"merchant": m["id"], "answers": s["answers"], "photo": photo_obs, "settlement_digest": digest(series)},
                    payload={"score": p["score"], "band": p["band"], "relative_risk": p["relative_risk"],
                             "requested_loading": p["requested_loading"], "applied_loading": q["guardrail"]["applied"],
                             "clamped": q["guardrail"]["clamped"], "referral": p["referral"]["required"],
                             "reasons": [{"feature": r["feature"], "delta": r["delta"]} for r in p["reasons"]],
                             "flags": [f["code"] for f in built["flags"]], "rate_card": q["rate_card"]["version"],
                             "model_digest": risk_model.get_model().artifact_sha256[:16],
                             "total": q["total"]})
        result = dict(s["result"] or {})
        result["build"] = built
        store.update_session(s["id"], result=result, step="review")
        store.add_event(s["id"], "quote_shown")
        return built

    def read_image(file: UploadFile | None, sample: str | None) -> tuple[bytes, str, str]:
        """Return (bytes, media_type, ext) from an upload or a bundled sample name."""
        if sample:
            path = config.SAMPLES_DIR / f"{sample}.jpg"
            if sample not in SAMPLE_LABELS or not path.exists():
                raise HTTPException(400, "unknown sample")
            return path.read_bytes(), "image/jpeg", "jpg"
        if not file:
            raise HTTPException(400, "photo required")
        data = file.file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "photo larger than 6 MB")
        try:
            fmt = Image.open(io.BytesIO(data)).format
            imaging.load(data)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(400, "not a readable image") from e
        if fmt not in MEDIA:
            raise HTTPException(400, "use JPEG, PNG or WEBP")
        return data, MEDIA[fmt][0], MEDIA[fmt][1]

    def save_photo(s: dict, kind: str, data: bytes, ext: str) -> str:
        folder = upload_dir / s["id"]
        folder.mkdir(parents=True, exist_ok=True)
        sha = hashlib.sha256(data).hexdigest()
        path = folder / f"{kind}_{sha[:12]}.{ext}"
        path.write_bytes(data)
        return store.add_photo(s["id"], s["merchant_id"], kind, str(path), imaging.dhash(imaging.load(data)), sha)

    # ----------------------------------------------------------------- public info
    @app.get("/api/health")
    def health():
        m = risk_model.get_model()
        return {"ok": True, "ai": ai.status(),
                "risk_model": {"version": risk_model.MODEL_VERSION, "trained_on": "synthetic",
                               "holdout_r2": round(m.holdout_r2, 3), "n_train": m.n_train,
                               "artifact_sha256": m.artifact_sha256},
                "rate_card": {"insurer": ratecard.DEFAULT_CARD.insurer, "version": ratecard.DEFAULT_CARD.version,
                              "loading_band": [ratecard.DEFAULT_CARD.loading_min, ratecard.DEFAULT_CARD.loading_max]}}

    @app.get("/api/merchants")
    def merchants():
        return synthetic.list_merchants()

    @app.get("/api/merchants/{merchant_id}/home")
    def merchant_home(merchant_id: str):
        """Home-screen numbers of the host app that Sab Safe sits inside.

        This stands in for the host app's own dashboard: the merchant's collections shown back to the merchant. It is not
        read by underwriting. Underwriting reads settlements only after the merchant consents, and that read is audit-logged.
        Nothing is written here, so there is no audit entry and no session.
        """
        try:
            m = synthetic.get_merchant(merchant_id)
        except KeyError:
            raise HTTPException(404, "unknown merchant")
        series = synthetic.settlement_series(merchant_id, days=28)
        last14 = [int(d["amount"]) for d in series[-14:]]
        week, prev = sum(last14[7:]), sum(last14[:7])
        return {
            "merchant": {k: m[k] for k in ("id", "name", "owner", "trade", "city", "vintage_years", "default_language", "soundbox_id")},
            "daily": series[-7:],
            "yesterday": last14[-1],
            "week": week,
            "prev_week": prev,
            "delta": round(week / prev - 1, 4) if prev else 0.0,
            # an example customer payment for the Soundbox demo: about one-eighteenth of a typical digital day, to the nearest 10
            "demo_payment": max(10, int(round(m["avg_daily_digital"] / 18, -1))),
            "synthetic": True,
            "note": "Host-app numbers, synthetic. Sab Safe underwriting reads settlements only after consent.",
        }

    @app.get("/api/samples")
    def samples():
        have = {p.stem for p in config.SAMPLES_DIR.glob("*.jpg")}
        return [{"name": k, "label": v, "url": f"/samples/{k}.jpg"} for k, v in SAMPLE_LABELS.items() if k in have]

    @app.get("/api/consent/notice")
    def notice():
        return {"version": compliance.NOTICE_VERSION, "purposes": compliance.PURPOSES}

    # ----------------------------------------------------------------- onboarding
    @app.post("/api/sessions")
    def new_session(body: NewSession):
        try:
            synthetic.get_merchant(body.merchant_id)
        except KeyError:
            raise HTTPException(404, "unknown merchant") from None
        lang = body.language if body.language in flow.LANGS else "hinglish"
        s = store.create_session(body.merchant_id, lang)
        store.add_event(s["id"], "started")
        store.audit(s["id"], "session_started", payload={"merchant": body.merchant_id, "language": lang})
        return view(s)

    @app.get("/api/sessions/{sid}")
    def get_session(sid: str):
        return view(sess(sid))

    @app.post("/api/sessions/{sid}/consent")
    def grant_consent(sid: str, body: ConsentBody):
        s = sess(sid)
        if s["step"] not in ("consent", "revoked"):
            return view(s)                      # replay or late call: nothing to reset
        unknown = [p for p in body.purposes if p not in compliance.PURPOSES]
        if unknown:
            raise HTTPException(400, f"unknown purposes: {unknown}")
        active = set(body.purposes)
        miss = compliance.missing_required(active)
        if miss:
            raise HTTPException(403, {"error": "consent_required", "missing": miss})
        store.add_consents(sid, body.purposes, compliance.NOTICE_VERSION, s["language"])
        store.audit(sid, "consent_granted", payload={"purposes": sorted(body.purposes), "notice_version": compliance.NOTICE_VERSION})
        # Settlement data is read only now, after consent.
        m = merchant_of(s)
        from .underwriting import settlement, stock_model
        summ = settlement.summarize(synthetic.settlement_series(m["id"]))
        est = stock_model.estimate_stock(summ["typical_daily"], m["trade"])
        store.audit(sid, "settlement_read", inputs={"merchant": m["id"], "days": summ["days"]},
                    payload={"purpose": "settlement_read", "days": summ["days"], "typical_daily": round(summ["typical_daily"]),
                             "stock_estimate": est})
        pre = {"settlement": {k: summ[k] for k in ("days", "typical_daily", "peak_ratio", "cv", "trend_30d", "weekly")}, "stock_estimate": est}
        store.update_session(sid, result={"pre": pre}, step="stock", consent_active=1)
        store.add_event(sid, "consented")
        return view(sess(sid))

    @app.post("/api/sessions/{sid}/message")
    def message(sid: str, body: MessageBody):
        need_rate_slot()
        s = sess(sid)
        need_consent(sid, "settlement_read", "ai_assess")
        step = s["step"]
        if step not in flow.NEXT_STEP:
            raise HTTPException(409, f"no question is open at step '{step}'")
        text = body.text.strip()[:600]
        if not text:
            raise HTTPException(400, "empty message")
        lang = "hi" if rules.has_devanagari(text) else s["language"]
        ext = ai.extract(step, text, lang, {"question": question(s)})
        applied_fields = dict(ext.fields)
        consensus_conflicts: list[dict] = []
        if ext.source != "offline_rules":
            rule_fields, _ = validate_fields(step, rules.extract(step, text))
            for k in list(applied_fields):
                if k not in rule_fields:
                    continue
                av, rv = applied_fields[k], rule_fields[k]
                if k == "stock_value_inr":
                    if max(abs(av), abs(rv), 1) > 0 and abs(av - rv) / max(abs(av), abs(rv), 1) > 0.25:
                        consensus_conflicts.append({"field": k, "llm": av, "rules": rv})
                        applied_fields.pop(k, None)
                elif av != rv:
                    consensus_conflicts.append({"field": k, "llm": av, "rules": rv})
                    applied_fields.pop(k, None)
        answers = {**(s["answers"] or {}), **applied_fields}
        if answers.get("stock_confirmed") is True:
            answers.pop("stock_value_inr", None)
        store.audit(sid, "extraction", model_version=ext.model, inputs={"step": step, "text_digest": digest(text)},
                    payload={"step": step, "fields": applied_fields, "rejected": ext.rejected, "source": ext.source,
                             "latency_ms": ext.latency_ms, "note": ext.note,
                             "pii_redacted": ext.pii_redacted, "consensus_conflicts": consensus_conflicts})
        missing = missing_required(step, answers)
        rejected_value = any(r["field"] == "stock_value_inr" for r in ext.rejected)
        s = store.update_session(sid, answers=answers)
        if missing:
            first = missing[0]
            if first == "stock_value_inr":
                tail = (flow.pick(flow.VALUE_REJECTED, lang) + " " if rejected_value else "") + flow.pick(flow.QUESTIONS["stock_value"], lang)
            else:
                tail = flow.pick(flow.CLARIFY[first], lang)
            head = "" if rejected_value else (ext.ack if applied_fields and ext.ack else (flow.pick(flow.NOT_UNDERSTOOD, lang) if not applied_fields else ""))
            reply, advanced = f"{head} {tail}".strip(), False
        else:
            nxt = flow.NEXT_STEP[step]
            head = ext.ack or rules.ACK.get(lang, rules.ACK["en"])[0]
            if nxt == "photo" and "photo_ai" not in store.active_purposes(sid):
                compute(store.update_session(sid, step="photo"), None)
                reply = f"{head} {flow.pick(flow.QUESTIONS['review'], lang)}"
            else:
                s = store.update_session(sid, step=nxt)
                reply = f"{head} {question(s)}"
            advanced = True
        out = view(sess(sid))
        out.update({"reply": reply, "advanced": advanced, "understood": applied_fields, "rejected": ext.rejected,
                    "pii_redacted": ext.pii_redacted, "consensus_conflicts": consensus_conflicts,
                    "extraction": {"source": ext.source, "model": ext.model, "latency_ms": ext.latency_ms, "note": ext.note}})
        return out

    @app.post("/api/sessions/{sid}/photo")
    def photo(sid: str, file: UploadFile | None = File(None), sample: str | None = Form(None), skip: bool = Form(False)):
        need_rate_slot()
        s = sess(sid)
        if s["step"] != "photo":
            raise HTTPException(409, "photo is not requested at this step")
        need_consent(sid, "photo_ai")
        if skip:
            store.audit(sid, "photo_skipped", payload={})
            compute(s, None)
            return view(sess(sid))
        data, mt, ext = read_image(file, sample)
        clean_bytes, clean_mt = imaging.sanitize_for_vlm(data)
        obs = ai.observe_photo(clean_bytes, clean_mt, {"trade": merchant_of(s)["trade"]})
        mh = imaging.multi_dhash(imaging.load(data))
        reused_other = False
        for r in store.photos():
            if r["merchant_id"] == s["merchant_id"]:
                continue
            cand = [int(r["dhash"], 16)]
            if Path(r["path"]).exists():
                try:
                    cmh = imaging.multi_dhash(imaging.load(Path(r["path"]).read_bytes()))
                    cand = list(cmh.values())
                except Exception:  # noqa: BLE001
                    pass
            if min(imaging.hamming(ch, kh) for ch in mh.values() for kh in cand) <= triage_mod.DUP_HAMMING:
                reused_other = True
                break
        if reused_other:
            obs["baseline_reused_elsewhere"] = True
        pid = save_photo(s, "baseline", data, ext)
        store.audit(sid, "photo_observed", model_version=str(obs.get("model", "")), inputs={"photo_sha256": hashlib.sha256(data).hexdigest()},
                    payload={"photo_id": pid, "source": obs.get("source"),
                             "baseline_reused_elsewhere": reused_other,
                             "calibrated": obs.get("calibrated"),
                             "observations": {k: obs.get(k) for k in
                                              ("is_shop_interior", "extinguisher_visible", "lpg_cylinder_visible", "wiring_concern", "clutter", "image_quality_ok", "notes")}})
        compute(sess(sid), obs)
        out = view(sess(sid))
        out["photo_id"] = pid
        return out

    @app.post("/api/sessions/{sid}/whatif")
    def whatif(sid: str, body: WhatIf):
        s = sess(sid)
        need_consent(sid, "settlement_read", "ai_assess")
        built = (s["result"] or {}).get("build")
        if not built:
            raise HTTPException(409, "no assessment yet")
        a = dict(s["answers"])
        photo_obs = dict(built.get("photo_observations") or {})
        if body.extinguisher:
            a["extinguisher"] = True
            photo_obs["extinguisher_visible"] = True
        if body.wiring_fixed:
            a["wiring_concern"] = False
            photo_obs["wiring_concern"] = False
        if body.night_cover:
            a["night_cover"] = True
        if body.tidy:
            photo_obs["clutter"] = 0.2
        alt = quote_mod.build(merchant_of(s), synthetic.settlement_series(s["merchant_id"]), a, photo_obs or None)
        cur = built["quote"]["total"]
        return {"score": alt["passport"]["score"], "band": alt["passport"]["band"], "total": alt["quote"]["total"],
                "saving": cur - alt["quote"]["total"], "requested_loading": alt["passport"]["requested_loading"],
                "applied_loading": alt["quote"]["guardrail"]["applied"], "clamped": alt["quote"]["guardrail"]["clamped"]}

    @app.post("/api/sessions/{sid}/pay")
    def pay(sid: str, body: PayBody):
        with pay_lock:
            return _pay(sid, body)

    def _pay(sid: str, body: PayBody):
        s = sess(sid)
        built = (s["result"] or {}).get("build")
        if s["step"] == "paid" and s["policy_id"]:          # second click or retry: same policy, no second charge
            return paid_response(s, store.get_policy(s["policy_id"]))
        if s["step"] != "review" or not built:
            raise HTTPException(409, "nothing to pay for at this step")
        q = built["quote"]
        topup = q["peak_topup"]["premium"] if body.peak_topup and q.get("peak_topup") else 0
        total = q["total"] + topup
        start = dt.datetime.now().replace(microsecond=0)
        lines = {l["key"]: l["sum_insured"] for l in q["lines"]}
        pol_quote = {**q, "total_paid": total, "peak_topup_taken": bool(topup),
                     "sum_insured": {"fire": lines.get("fire", 0), "burglary": lines["burglary"]},
                     "stock_estimate_mid": built["stock_estimate"]["mid"], "passport": built["passport"]}
        pol = store.create_policy(sid, s["merchant_id"], pol_quote, start, start + dt.timedelta(days=365))
        store.update_session(sid, step="paid", policy_id=pol["id"])
        store.add_event(sid, "paid")
        ref = pay_ref(sid, pol["id"])
        store.audit(sid, "policy_issued", payload={"policy_id": pol["id"], "total": total, "payment_ref": ref, "simulated": True,
                                                   "cover_starts": pol["start_at"], "rate_card": q["rate_card"]["version"]})
        return paid_response(sess(sid), pol)

    @app.post("/api/sessions/{sid}/consent/revoke")
    def revoke(sid: str):
        s = sess(sid)
        n = store.revoke_consents(sid)
        has_policy = bool(s["policy_id"])
        purged = []
        if not has_policy:
            for p in store.delete_photos(sid):
                Path(p).unlink(missing_ok=True)
                purged.append("photo")
            store.update_session(sid, answers={}, result={}, step="revoked", consent_active=0)
            purged += ["answers", "assessment"]
        else:
            store.update_session(sid, consent_active=0)
        store.audit(sid, "consent_revoked", payload={"consents_revoked": n, "purged": purged,
                                                     "retained": ["policy record with its quote and risk passport, claims, and the baseline photo used for claim checks (servicing and legal retention)"] if has_policy else []})
        return {"revoked": n, "purged": purged, "retained": ["policy record with its quote and risk passport, claims, and the baseline photo used for claim checks (legal retention)"] if has_policy else [],
                "session": view(sess(sid))}

    # ----------------------------------------------------------------- claims
    @app.post("/api/policies/{pid}/claims")
    def file_claim(pid: str, loss_type: str = Form(...), amount: float = Form(...), description: str = Form("", max_length=1000),
                   sample: str | None = Form(None), file: UploadFile | None = File(None), demo_days_elapsed: int = Form(0),
                   idempotency_key: str | None = Header(None, max_length=80)):
        need_rate_slot()
        with claim_lock:
            if idempotency_key and (done := store.claim_for_key(idempotency_key)):
                return claim_view(store.get_claim(done))            # double-click or retry: same claim back
            out = _file_claim(pid, loss_type, amount, description, sample, file, demo_days_elapsed)
            if idempotency_key:
                store.remember_key(idempotency_key, out["id"])
            return out

    def _file_claim(pid, loss_type, amount, description, sample, file, demo_days_elapsed):
        pol = store.get_policy(pid)
        if not pol:
            raise HTTPException(404, "policy not found")
        if loss_type not in triage_mod.LOSS_TYPES:
            raise HTTPException(400, f"loss_type must be one of {list(triage_mod.LOSS_TYPES)}")
        if not math.isfinite(amount) or amount <= 0 or amount > 5e7:
            raise HTTPException(400, "amount out of range")
        has_fire = any(l["key"] == "fire" for l in (pol.get("quote") or {}).get("lines", []))
        if loss_type in ("fire", "water") and not has_fire:
            raise HTTPException(409, "This policy has no fire section because your lender's policy covers fire. "
                                     "File fire or water-from-fire damage with the lender's insurer.")
        s = sess(pol["session_id"])
        data, mt, ext = read_image(file, sample)
        base_rows = store.photos(session_id=s["id"], kind="baseline")
        baseline = Path(base_rows[-1]["path"]).read_bytes() if base_rows else None
        known = []
        for r in store.photos():
            item = {"owner": "same" if r["merchant_id"] == pol["merchant_id"] else "other", "kind": r["kind"],
                    "dhash": int(r["dhash"], 16), "sha256": r["sha256"]}
            if Path(r["path"]).exists():
                try:
                    cmh = imaging.multi_dhash(imaging.load(Path(r["path"]).read_bytes()))
                    item["flip_dhash"], item["crop_dhash"] = cmh["flip"], cmh["crop"]
                except Exception:  # noqa: BLE001
                    pass
            known.append(item)
        ai_ok = "photo_ai" in store.active_purposes(s["id"])
        clean_claim, clean_mt = imaging.sanitize_for_vlm(data)
        clean_base = imaging.sanitize_for_vlm(baseline)[0] if baseline else None
        vlm = ai.assess_claim(clean_base, clean_claim, clean_mt, loss_type, description, {"trade": merchant_of(s)["trade"]}) if ai_ok else None
        days = max(0, min(365, int(demo_days_elapsed)))
        now = dt.datetime.fromisoformat(pol["start_at"]) + dt.timedelta(days=days, minutes=5) if days else dt.datetime.now()
        tri = triage_mod.triage(loss_type=loss_type, amount=amount, description=description, claim_bytes=data,
                                baseline_bytes=baseline, policy={**pol, **pol["quote"]}, known_photos=known, vlm=vlm, now=now)
        h = tri.pop("dhash_int")
        photo_row = save_photo(s, "claim", data, ext)
        tri["ai_used"] = bool(vlm)
        tri["demo_days_elapsed"] = days
        claim = store.create_claim(pid, pol["merchant_id"], loss_type, amount, description, photo_row, tri)
        store.audit(s["id"], "claim_triage", model_version=(vlm or {}).get("model", "rules-only"),
                    inputs={"claim": claim["id"], "photo_dhash": f"{h:016x}", "amount": amount, "loss_type": loss_type},
                    payload={"claim_id": claim["id"], "route": tri["route"], "signals": [x["code"] + ":" + x["severity"] for x in tri["signals"]],
                             "vlm_used": bool(vlm), "auto_reject": False, "human_review_required": True})
        store.add_event(s["id"], "claim_filed")
        return claim_view(claim)

    @app.get("/api/claims")
    def list_claims():
        rows = store._all("SELECT id FROM claims ORDER BY created_at DESC, rowid DESC LIMIT 100")
        return [claim_view(store.get_claim(r["id"])) for r in rows]

    @app.get("/api/claims/{cid}")
    def get_claim(cid: str):
        c = store.get_claim(cid)
        if not c:
            raise HTTPException(404, "claim not found")
        return claim_view(c)

    @app.post("/api/claims/{cid}/decision")
    def decide(cid: str, body: DecisionBody, x_reviewer_token: str | None = Header(None)):
        require_reviewer(x_reviewer_token)
        c = store.get_claim(cid)
        if not c:
            raise HTTPException(404, "claim not found")
        if body.action not in DECISIONS:
            raise HTTPException(400, f"action must be one of {sorted(DECISIONS)}")
        if body.action == "decline" and len(body.note.strip()) < 10:
            raise HTTPException(400, "a decline needs a written reason (10+ characters)")
        pol = store.get_policy(c["policy_id"])
        dec = {"action": body.action, "note": body.note.strip(), "by": "human reviewer (demo)", "at": dt.datetime.now().replace(microsecond=0).isoformat(),
               "ai_recommended_route": c["triage"]["route"]}
        out = store.decide_claim(cid, dec, DECISIONS[body.action])
        if out is None:
            raise HTTPException(409, f"claim is already '{c['status']}'; a recorded decision cannot be replaced")
        store.audit(pol["session_id"], "claim_decision", payload={"claim_id": cid, **dec})
        return claim_view(out)

    @app.get("/api/policies/{pid}")
    def get_policy(pid: str):
        p = store.get_policy(pid)
        if not p:
            raise HTTPException(404, "policy not found")
        p["claims"] = store.claims_for_policy(pid)
        return p

    @app.get("/api/photos/{photo_id}")
    def get_photo(photo_id: str, x_reviewer_token: str | None = Header(None)):
        require_reviewer(x_reviewer_token)
        rows = [r for r in store.photos() if r["id"] == photo_id]
        if not rows or not Path(rows[0]["path"]).exists():
            raise HTTPException(404, "photo not found")
        return FileResponse(rows[0]["path"])

    # ----------------------------------------------------------------- oversight
    @app.get("/api/audit")
    def audit(session_id: str | None = None, limit: int = Query(200, ge=1, le=500),
              x_reviewer_token: str | None = Header(None)):
        require_reviewer(x_reviewer_token)
        return {"entries": store.audit_entries(session_id, limit), "verify": store.verify_audit()}

    @app.get("/api/audit/verify")
    def audit_verify():
        return store.verify_audit()

    @app.get("/api/audit/checkpoint")
    def audit_checkpoint(x_reviewer_token: str | None = Header(None)):
        require_reviewer(x_reviewer_token)
        return store.audit_checkpoint()

    @app.post("/api/ai/transcribe")
    def transcribe_audio(file: UploadFile = File(...), language: str = Form("hinglish")):
        need_rate_slot()
        fn = getattr(ai, "transcribe_audio", None)
        if not fn or ai.status().get("mode") != "gemini":
            return JSONResponse({"fallback": "browser", "detail": "Live Gemini API key required"}, status_code=501)
        data = file.file.read(MAX_AUDIO_UPLOAD + 1)
        if len(data) > MAX_AUDIO_UPLOAD:
            raise HTTPException(413, "audio larger than 5 MB")
        mime = (file.content_type or "audio/webm").split(";")[0].strip().lower()
        if mime not in AUDIO_MIMES:
            raise HTTPException(400, f"unsupported audio type: {mime}")
        res = fn(data, mime, language)
        if not res:
            return JSONResponse({"fallback": "browser", "detail": "Transcription failed; use browser speech"}, status_code=501)
        return res

    @app.post("/api/ai/tts")
    def synthesize_speech(body: TtsBody):
        need_rate_slot()
        text = body.text.strip()
        if not text:
            raise HTTPException(400, "empty text")
        fn = getattr(ai, "synthesize_speech", None)
        if not fn or ai.status().get("mode") != "gemini":
            return JSONResponse({"fallback": "browser", "detail": "Live Gemini API key required"}, status_code=501)
        res = fn(text, body.language)
        if not res:
            return JSONResponse({"fallback": "browser", "detail": "TTS failed; use browser speech"}, status_code=501)
        audio_bytes, mime = res
        return Response(content=audio_bytes, media_type=mime)

    @app.get("/api/governance")
    def governance():
        m = risk_model.get_model()
        return {
            "audit_signed": bool(store._signing_key),
            "audit_checkpoint": store.audit_checkpoint(),
            "reviewer_auth_enabled": bool(config.REVIEWER_TOKEN),
            "pii_redaction_enabled": True,
            "vlm_image_sanitization": True,
            "dual_consensus_enabled": True,
            "api_rate_limit_per_min": config.API_RATE_LIMIT_PER_MIN,
            "gemini_stack": {
                "extraction_model": config.GEMINI_MODEL,
                "api": "Interactions API (store=false)",
                "decision_model": config.GEMINI_DECISION_MODEL,
                "decision_confidence_min": config.GEMINI_DECISION_CONFIDENCE_MIN,
                "transcribe_model": config.GEMINI_TRANSCRIBE_MODEL,
                "tts_model": config.GEMINI_TTS_MODEL,
            },
            "ai_status": ai.status(),
            "risk_model": {
                "version": risk_model.MODEL_VERSION,
                "trained_on": "synthetic",
                "features": risk_model.FEATURES,
                "monotonic_constraints": risk_model.MONOTONIC,
                "holdout_r2": round(m.holdout_r2, 3),
                "n_train": m.n_train,
                "artifact_sha256": m.artifact_sha256,
            },
        }

    @app.get("/api/pilot")
    def pilot_report():
        return pilot.report(store)

    # ----------------------------------------------------------------- AI checks (side-effect free)
    red_limit = redteam.RateLimit(30)
    runner = accuracy_score.Runner()

    @app.post("/api/redteam")
    def red_team(body: RedTeamBody):
        """Try to trick the AI. Reads nothing from, and writes nothing to, any session, audit log, price or claim."""
        if body.mode not in ("reader", "model_output", "price"):
            raise HTTPException(400, "mode must be reader, model_output or price")
        if body.mode != "price" and not redteam.valid_step(body.step):
            raise HTTPException(400, f"step must be one of {sorted(redteam.STEP_FIELDS)}")
        try:
            if body.mode == "reader":
                if not red_limit.allow():
                    raise HTTPException(429, "too many attempts, wait a minute")
                return redteam.read_text(ai, body.step, body.text)
            if body.mode == "model_output":
                if body.raw is None:
                    raise HTTPException(400, "raw JSON is required in model_output mode")
                return redteam.check_raw(body.step, body.raw)
            return redteam.check_loading(body.requested_loading)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    @app.get("/api/eval/last")
    def eval_last():
        return {"report": runner.last, "running": runner.busy(), "cases": len(GOLDEN)}

    @app.post("/api/eval/run")
    def eval_run():
        """Score the active reader on the hand-labelled sentences. Touches no session, audit entry or price."""
        live = ai.status().get("mode") != "offline"
        wait = runner.cooling(live)
        if wait:
            raise HTTPException(429, f"wait {wait:.0f} seconds before running the live model again")
        report = runner.run(ai, None)
        if report is None:
            raise HTTPException(409, "a run is already in progress")
        return report

    if config.WEB_DIR.exists():
        app.mount("/", StaticFiles(directory=str(config.WEB_DIR), html=True), name="web")
    return app


def app_factory() -> FastAPI:
    return create_app()
