"""SQLite persistence: sessions, consents, hash-chained audit log, photos, policies, claims, pilot events."""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import json
import sqlite3
import threading
import uuid
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
  id TEXT PRIMARY KEY, merchant_id TEXT, language TEXT, step TEXT, answers TEXT, photo TEXT, result TEXT,
  consent_active INTEGER DEFAULT 0, policy_id TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS consents(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, purpose TEXT, notice_version TEXT, language TEXT,
  granted_at TEXT, expires_at TEXT, revoked_at TEXT);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, session_id TEXT, type TEXT, model_version TEXT,
  inputs_digest TEXT, payload TEXT, prev_hash TEXT, hash TEXT, sig TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS photos(
  id TEXT PRIMARY KEY, session_id TEXT, merchant_id TEXT, kind TEXT, path TEXT, dhash TEXT, sha256 TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS policies(
  id TEXT PRIMARY KEY, session_id TEXT, merchant_id TEXT, quote TEXT, start_at TEXT, end_at TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS claims(
  id TEXT PRIMARY KEY, policy_id TEXT, merchant_id TEXT, loss_type TEXT, amount REAL, description TEXT,
  photo_id TEXT, triage TEXT, status TEXT, decision TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS idempotency(key TEXT PRIMARY KEY, claim_id TEXT);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, event TEXT, simulated INTEGER DEFAULT 0, ts TEXT);
"""
GENESIS = "0" * 64


def now_iso() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat()


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=False)


def digest(obj) -> str:
    return hashlib.sha256(canon(obj).encode()).hexdigest()


class Store:
    def __init__(self, db_path: Path, signing_key: str | None = None):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.path = db_path
        self._signing_key = config.AUDIT_SIGNING_KEY if signing_key is None else signing_key.strip()
        self._lock = threading.RLock()
        self._c = sqlite3.connect(str(db_path), check_same_thread=False)
        self._c.row_factory = sqlite3.Row
        with self._lock:
            self._c.execute("PRAGMA journal_mode=WAL")
            self._c.execute("PRAGMA busy_timeout=5000")
            self._c.executescript(SCHEMA)
            cols = {r[1] for r in self._c.execute("PRAGMA table_info(audit)").fetchall()}
            if "sig" not in cols:
                self._c.execute("ALTER TABLE audit ADD COLUMN sig TEXT DEFAULT ''")
            self._c.commit()

    def _hmac(self, msg: str) -> str:
        return hmac.new(self._signing_key.encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()

    # ---- helpers
    def _run(self, sql: str, args: tuple = ()):
        with self._lock:
            cur = self._c.execute(sql, args)
            self._c.commit()
            return cur

    def _all(self, sql: str, args: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._c.execute(sql, args).fetchall()]

    def _one(self, sql: str, args: tuple = ()) -> dict | None:
        rows = self._all(sql, args)
        return rows[0] if rows else None

    # ---- sessions
    def create_session(self, merchant_id: str, language: str) -> dict:
        sid = uuid.uuid4().hex[:12]
        self._run("INSERT INTO sessions(id,merchant_id,language,step,answers,photo,result,consent_active,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                  (sid, merchant_id, language, "consent", "{}", "null", "null", 0, now_iso()))
        return self.get_session(sid)

    def get_session(self, sid: str) -> dict | None:
        r = self._one("SELECT * FROM sessions WHERE id=?", (sid,))
        if not r:
            return None
        for k in ("answers", "photo", "result"):
            r[k] = json.loads(r[k]) if r[k] else None
        return r

    def transition(self, sid: str, frm: str, to: str) -> bool:
        """Atomic compare-and-set on the session step. True only for the one caller that wins."""
        return self._run("UPDATE sessions SET step=? WHERE id=? AND step=?", (to, sid, frm)).rowcount == 1

    def update_session(self, sid: str, **kw) -> dict:
        sets, args = [], []
        for k, v in kw.items():
            sets.append(f"{k}=?")
            args.append(json.dumps(v, default=str) if k in ("answers", "photo", "result") else v)
        self._run(f"UPDATE sessions SET {', '.join(sets)} WHERE id=?", (*args, sid))
        return self.get_session(sid)

    # ---- consent
    def add_consents(self, sid: str, purposes: list[str], notice_version: str, language: str, days: int = 90) -> None:
        granted = dt.datetime.now().replace(microsecond=0)
        for p in purposes:
            self._run("INSERT INTO consents(session_id,purpose,notice_version,language,granted_at,expires_at) VALUES(?,?,?,?,?,?)",
                      (sid, p, notice_version, language, granted.isoformat(), (granted + dt.timedelta(days=days)).isoformat()))

    def active_purposes(self, sid: str) -> set[str]:
        rows = self._all("SELECT purpose, expires_at FROM consents WHERE session_id=? AND revoked_at IS NULL", (sid,))
        n = now_iso()
        return {r["purpose"] for r in rows if r["expires_at"] > n}

    def revoke_consents(self, sid: str) -> int:
        return self._run("UPDATE consents SET revoked_at=? WHERE session_id=? AND revoked_at IS NULL", (now_iso(), sid)).rowcount

    def consents(self, sid: str) -> list[dict]:
        return self._all("SELECT purpose, notice_version, language, granted_at, expires_at, revoked_at FROM consents WHERE session_id=? ORDER BY id", (sid,))

    # ---- audit (hash chained, optionally HMAC-SHA256 signed with external key)
    def audit(self, session_id: str | None, type_: str, *, model_version: str = "", inputs: object = None, payload: dict | None = None) -> dict:
        with self._lock:
            last = self._one("SELECT hash FROM audit ORDER BY id DESC LIMIT 1")
            prev = last["hash"] if last else GENESIS
            ts, body = now_iso(), canon(payload or {})
            idig = digest(inputs) if inputs is not None else ""
            raw = "|".join([prev, ts, session_id or "", type_, model_version, idig, body])
            h = hashlib.sha256(raw.encode()).hexdigest()
            sig = self._hmac(f"{raw}|{h}") if self._signing_key else ""
            cur = self._c.execute("INSERT INTO audit(ts,session_id,type,model_version,inputs_digest,payload,prev_hash,hash,sig) VALUES(?,?,?,?,?,?,?,?,?)",
                                  (ts, session_id, type_, model_version, idig, body, prev, h, sig))
            head_val = f"{cur.lastrowid}|{h}"
            # Head anchor kept outside the chained table: deleting trailing rows (or all rows) no longer verifies.
            self._c.execute("INSERT INTO meta(k,v) VALUES('audit_head',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (head_val,))
            if self._signing_key:
                self._c.execute("INSERT INTO meta(k,v) VALUES('audit_head_sig',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v",
                                (self._hmac(head_val),))
            self._c.commit()
        return {"ts": ts, "type": type_, "hash": h, "sig": sig}

    def audit_entries(self, session_id: str | None = None, limit: int = 200) -> list[dict]:
        if session_id:
            rows = self._all("SELECT * FROM audit WHERE session_id=? ORDER BY id DESC LIMIT ?", (session_id, limit))
        else:
            rows = self._all("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
        for r in rows:
            r["payload"] = json.loads(r["payload"])
        return list(reversed(rows))

    def verify_audit(self) -> dict:
        prev, n = GENESIS, 0
        signed = bool(self._signing_key)
        for r in self._all("SELECT * FROM audit ORDER BY id"):
            raw = "|".join([prev, r["ts"], r["session_id"] or "", r["type"], r["model_version"],
                            r["inputs_digest"], r["payload"]])
            expect = hashlib.sha256(raw.encode()).hexdigest()
            if r["prev_hash"] != prev or r["hash"] != expect:
                return {"ok": False, "entries": n, "broken_at": r["id"], "signed": signed}
            if signed:
                expect_sig = self._hmac(f"{raw}|{expect}")
                if not hmac.compare_digest(r.get("sig") or "", expect_sig):
                    return {"ok": False, "entries": n, "broken_at": r["id"], "signed": True, "reason": "invalid hmac signature"}
            prev, n = r["hash"], n + 1
        head = self._one("SELECT v FROM meta WHERE k='audit_head'")
        last_id = self._one("SELECT MAX(id) AS m FROM audit")["m"]
        expected = f"{last_id}|{prev}" if n else None
        if (head["v"] if head else None) != expected:
            return {"ok": False, "entries": n, "broken_at": "tail", "signed": signed,
                    "reason": "audit head does not match: rows were removed or replaced"}
        if signed and expected is not None:
            hs = self._one("SELECT v FROM meta WHERE k='audit_head_sig'")
            if not hmac.compare_digest((hs["v"] if hs else ""), self._hmac(expected)):
                return {"ok": False, "entries": n, "broken_at": "head_sig", "signed": True,
                        "reason": "audit head signature invalid"}
        return {"ok": True, "entries": n, "broken_at": None, "signed": signed}

    def audit_checkpoint(self) -> dict:
        v = self.verify_audit()
        head = self._one("SELECT v FROM meta WHERE k='audit_head'")
        hs = self._one("SELECT v FROM meta WHERE k='audit_head_sig'")
        head_id, head_hash = (head["v"].split("|", 1) if head and "|" in head["v"] else (None, None))
        return {
            "entries": v["entries"],
            "head_id": int(head_id) if head_id else None,
            "head_hash": head_hash,
            "head_sig": hs["v"] if hs else None,
            "signed": v["signed"],
            "verified_ok": v["ok"],
            "exported_at": now_iso(),
        }

    # ---- photos
    def add_photo(self, session_id: str, merchant_id: str, kind: str, path: str, dhash: int, sha: str) -> str:
        pid = uuid.uuid4().hex[:10]
        self._run("INSERT INTO photos(id,session_id,merchant_id,kind,path,dhash,sha256,created_at) VALUES(?,?,?,?,?,?,?,?)",
                  (pid, session_id, merchant_id, kind, path, f"{dhash:016x}", sha, now_iso()))
        return pid

    def photos(self, **where) -> list[dict]:
        sql, args = "SELECT * FROM photos", []
        if where:
            sql += " WHERE " + " AND ".join(f"{k}=?" for k in where)
            args = list(where.values())
        return self._all(sql + " ORDER BY created_at", tuple(args))

    def delete_photos(self, session_id: str) -> list[str]:
        rows = self._all("SELECT path FROM photos WHERE session_id=?", (session_id,))
        self._run("DELETE FROM photos WHERE session_id=?", (session_id,))
        return [r["path"] for r in rows]

    # ---- policies and claims
    def create_policy(self, session_id: str, merchant_id: str, quote: dict, start: dt.datetime, end: dt.datetime) -> dict:
        pid = "POL-" + uuid.uuid4().hex[:8].upper()
        self._run("INSERT INTO policies(id,session_id,merchant_id,quote,start_at,end_at,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
                  (pid, session_id, merchant_id, json.dumps(quote, default=str), start.isoformat(), end.isoformat(), "active", now_iso()))
        return self.get_policy(pid)

    def get_policy(self, pid: str) -> dict | None:
        r = self._one("SELECT * FROM policies WHERE id=?", (pid,))
        if r:
            r["quote"] = json.loads(r["quote"])
        return r

    def create_claim(self, policy_id: str, merchant_id: str, loss_type: str, amount: float, description: str,
                     photo_id: str, triage: dict) -> dict:
        cid = "CLM-" + uuid.uuid4().hex[:8].upper()
        self._run("INSERT INTO claims(id,policy_id,merchant_id,loss_type,amount,description,photo_id,triage,status,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (cid, policy_id, merchant_id, loss_type, amount, description, photo_id, json.dumps(triage, default=str), "triaged", now_iso()))
        return self.get_claim(cid)

    def get_claim(self, cid: str) -> dict | None:
        r = self._one("SELECT * FROM claims WHERE id=?", (cid,))
        if r:
            r["triage"] = json.loads(r["triage"])
            r["decision"] = json.loads(r["decision"]) if r["decision"] else None
        return r

    def claims_for_policy(self, pid: str) -> list[dict]:
        return self._all("SELECT id, loss_type, amount, status, created_at FROM claims WHERE policy_id=?", (pid,))

    def decide_claim(self, cid: str, decision: dict, status: str, open_states: tuple = ("triaged", "info_requested", "surveyor_assigned")) -> dict | None:
        """Record a decision only while the claim is still open. None if it was already decided (no replay)."""
        marks = ",".join("?" for _ in open_states)
        cur = self._run(f"UPDATE claims SET decision=?, status=? WHERE id=? AND status IN ({marks})",
                        (json.dumps(decision, default=str), status, cid, *open_states))
        return self.get_claim(cid) if cur.rowcount == 1 else None

    def claim_for_key(self, key: str) -> str | None:
        r = self._one("SELECT claim_id FROM idempotency WHERE key=?", (key,))
        return r["claim_id"] if r else None

    def remember_key(self, key: str, claim_id: str) -> None:
        self._run("INSERT OR IGNORE INTO idempotency(key,claim_id) VALUES(?,?)", (key, claim_id))

    # ---- pilot events
    def add_event(self, session_id: str | None, event: str, simulated: int = 0) -> None:
        self._run("INSERT INTO events(session_id,event,simulated,ts) VALUES(?,?,?,?)", (session_id, event, simulated, now_iso()))

    def event_counts(self) -> dict:
        out: dict = {}
        for r in self._all("SELECT event, simulated, COUNT(DISTINCT COALESCE(session_id, id)) AS n FROM events GROUP BY event, simulated"):
            out.setdefault(r["event"], {})["simulated" if r["simulated"] else "live"] = r["n"]
        return out

    def bulk_events(self, rows: list[tuple]) -> None:
        with self._lock:
            self._c.executemany("INSERT INTO events(session_id,event,simulated,ts) VALUES(?,?,?,?)", rows)
            self._c.commit()
