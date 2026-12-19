"""The host-app home endpoint: the numbers the merchant-app shell shows around Sab Safe."""
from app import synthetic


def audit_count(client):
    return len(client.get("/api/audit").json()["entries"])


def test_home_shape_for_every_merchant(client):
    for m in synthetic.list_merchants():
        r = client.get(f"/api/merchants/{m['id']}/home")
        assert r.status_code == 200
        h = r.json()
        assert h["merchant"]["id"] == m["id"]
        assert h["synthetic"] is True
        assert len(h["daily"]) == 7
        assert h["yesterday"] == h["daily"][-1]["amount"]
        assert h["week"] == sum(d["amount"] for d in h["daily"])
        assert h["prev_week"] > 0
        assert h["demo_payment"] >= 10 and h["demo_payment"] % 10 == 0
        assert abs(h["delta"] - (h["week"] / h["prev_week"] - 1)) < 1e-3


def test_home_unknown_merchant_is_404(client):
    assert client.get("/api/merchants/no-such-shop/home").status_code == 404


def test_home_writes_nothing(client):
    """Showing the host dashboard is not a consented read: no session, no audit entry."""
    before = audit_count(client)
    client.get("/api/merchants/fashion-corner/home")
    assert audit_count(client) == before


def test_home_is_deterministic_per_day(client):
    a = client.get("/api/merchants/sharma-general/home").json()
    b = client.get("/api/merchants/sharma-general/home").json()
    assert a == b
