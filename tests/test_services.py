from fastapi.testclient import TestClient

from services.claims_api.app import BUCKETS, create_app as create_claims
from services.incident_bridge.app import correlation_id, create_app as create_bridge
from slo_gen.spec import load_spec
from tests.test_slo_gen import SPEC

GOOD = {"member_id": "m-1234", "provider_id": "p-12", "amount": 120.5}


def claims():
    return TestClient(create_claims())


def test_submit_and_fetch_claim():
    c = claims()
    r = c.post("/claims", json=GOOD)
    assert r.status_code == 201
    assert c.get(f"/claims/{r.json()['claim_id']}").json()["amount"] == 120.5


def test_invalid_claim_is_a_client_error():
    assert (
        claims()
        .post("/claims", json={"member_id": "x", "provider_id": "p", "amount": -1})
        .status_code
        == 422
    )


def test_chaos_returns_server_errors_and_resets():
    c = claims()
    c.post("/admin/chaos", json={"error_rate": 1.0})
    assert c.post("/claims", json=GOOD).status_code == 503
    c.post("/admin/chaos", json={})
    assert c.post("/claims", json=GOOD).status_code == 201


def test_metrics_use_route_templates():
    c = claims()
    r = c.post("/claims", json=GOOD)
    c.get(f"/claims/{r.json()['claim_id']}")
    body = c.get("/metrics").text
    assert 'route="/claims"' in body and 'route="/claims/{claim_id}"' in body
    assert r.json()["claim_id"] not in body  # no raw IDs in labels


def test_latency_slo_threshold_is_a_histogram_bucket():
    for slo in load_spec(SPEC).slos:
        if slo.type == "latency":
            assert float(slo.threshold_seconds) in BUCKETS


def _alert(status="firing", **labels):
    base = {
        "alertname": "ClaimsApiSubmitAvailabilityFastBurn",
        "service": "claims-api",
        "slo": "submit-availability",
        "severity": "page",
        "team": "claims-platform",
    }
    return {
        "status": status,
        "labels": {**base, **labels},
        "annotations": {"summary": "burning fast"},
    }


def test_repeated_alert_updates_one_incident_then_resolves(tmp_path):
    c = TestClient(create_bridge(tmp_path / "log.jsonl"))
    send = lambda *alerts: [
        a["action"]
        for a in c.post("/alerts", json={"alerts": list(alerts)}).json()["actions"]
    ]
    assert send(_alert()) == ["create"]
    assert send(_alert()) == ["update"]
    assert len(c.get("/incidents").json()) == 1
    assert send(_alert(status="resolved")) == ["resolve"]
    assert c.get("/incidents").json() == []
    assert len((tmp_path / "log.jsonl").read_text().splitlines()) == 3


def test_correlation_id_ignores_severity_but_not_slo():
    a = {"service": "claims-api", "slo": "submit-availability", "alertname": "X"}
    assert correlation_id({**a, "severity": "page"}) == correlation_id(
        {**a, "severity": "ticket"}
    )
    assert correlation_id(a) != correlation_id({**a, "slo": "submit-latency"})
