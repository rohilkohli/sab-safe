"""Existing-cover check: if the lender already insures the shop against fire, quote only the gaps."""
import pytest

from app.ai import rules
from app.ai.base import validate_fields
from tests.test_api_e2e import MID, buy, claim, onboard

HAS_COVER = "haan, bank ne loan ke saath fire policy karwayi hai"


@pytest.mark.parametrize("text,expected", [
    ("haan bank ne karwayi hai", {"existing_fire_cover": True}),
    ("yes, my bank made me take one with the loan", {"existing_fire_cover": True}),
    ("हाँ, लोन के साथ हुई थी", {"existing_fire_cover": True}),
    ("nahi, koi policy nahi hai", {"existing_fire_cover": False}),
    ("no", {"existing_fire_cover": False}),
    # "I do not know" must never read as a plain "no", and never as "yes": the quote keeps fire in and says so
    ("pata nahi", {"existing_fire_cover": False, "existing_cover_unsure": True}),
    ("not sure, will have to ask the bank", {"existing_fire_cover": False, "existing_cover_unsure": True}),
    ("पता नहीं", {"existing_fire_cover": False, "existing_cover_unsure": True}),
    ("haan hai par policy number nahi pata", {"existing_fire_cover": False, "existing_cover_unsure": True}),
])
def test_cover_answers_are_parsed_conservatively(text, expected):
    clean, rejected = validate_fields("cover", rules.extract("cover", text))
    assert clean == expected and not rejected


def test_cover_step_ignores_fields_from_other_steps():
    clean, rejected = validate_fields("cover", {"existing_fire_cover": True, "staff": 5, "premium": 1})
    assert clean == {"existing_fire_cover": True}
    assert {r["field"] for r in rejected} == {"staff", "premium"}


def test_no_existing_cover_keeps_the_fire_line(client):
    sid, r = onboard(client)
    q = r["build"]["quote"]
    assert [l["key"] for l in q["lines"]] == ["fire", "burglary", "devices", "accident", "liability"]
    assert not [f for f in r["build"]["flags"] if f["code"].startswith("fire_")]


def test_lender_cover_removes_fire_and_never_sells_it_twice(client):
    _, base = onboard(client)
    sid, r = onboard(client, cover=HAS_COVER)
    q, base_q = r["build"]["quote"], base["build"]["quote"]
    assert "fire" not in [l["key"] for l in q["lines"]]
    assert q["total"] < base_q["total"]
    assert "fire_covered_by_lender" in {f["code"] for f in r["build"]["flags"]}
    assert r["build"]["passport"]["fire_included"] is False
    assert q["peak_topup"] is None or q["peak_topup"]["premium"] <= base_q["peak_topup"]["premium"]
    pid = buy(client, sid)                                     # paying works with no fire line
    pol = client.get(f"/api/policies/{pid}").json()
    assert pol["quote"]["sum_insured"]["fire"] == 0 and pol["quote"]["sum_insured"]["burglary"] > 0


def test_fire_answers_do_not_raise_the_price_of_a_package_without_fire(client):
    risky = onboard(client, cover=HAS_COVER, hazards="gas hai, extinguisher nahi hai, wiring purani hai")[1]
    safe = onboard(client, cover=HAS_COVER, hazards="gas nahi hai, extinguisher hai, wiring theek hai")[1]
    assert risky["build"]["quote"]["total"] == safe["build"]["quote"]["total"]
    # the passport still reports the real fire answers, because they matter for safety coaching
    assert risky["build"]["passport"]["score"] < safe["build"]["passport"]["score"]


def test_fire_claim_on_a_policy_without_fire_is_refused_but_theft_is_not(client):
    sid, _ = onboard(client, cover=HAS_COVER)
    pid = buy(client, sid)
    r = client.post(f"/api/policies/{pid}/claims", data={"loss_type": "fire", "amount": 18000, "description": "Small fire near the rack",
                                                         "sample": f"{MID}_fire", "demo_days_elapsed": 30})
    assert r.status_code == 409 and "lender" in r.json()["detail"]
    ok = claim(client, pid, f"{MID}_theft", loss="theft", amount=18000, desc="Shutter lock broken, stock stolen overnight")
    assert ok["triage"]["route"] in {"fast_track", "needs_info", "surveyor"}


def test_unsure_keeps_fire_in_and_tells_the_merchant_to_ask_the_bank(client):
    _, r = onboard(client, cover="pata nahi")
    assert "fire" in [l["key"] for l in r["build"]["quote"]["lines"]]
    assert "fire_cover_unsure" in {f["code"] for f in r["build"]["flags"]}


def test_price_of_gaps_only_stays_inside_the_filed_band(client):
    q = onboard(client, cover=HAS_COVER, hazards="gas hai, extinguisher nahi hai, wiring purani hai")[1]["build"]["quote"]
    g = q["guardrail"]
    assert g["band_min"] <= g["applied"] <= g["band_max"]
