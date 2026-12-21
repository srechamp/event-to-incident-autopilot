from pathlib import Path

import pytest
import yaml

from slo_gen.__main__ import render
from slo_gen.burnrate import (
    DEFAULT_WINDOWS,
    burn_rate_factor,
    error_ratio_threshold,
    hours_to_exhaustion,
)
from slo_gen.rules import rule_file
from slo_gen.spec import SpecError, le_label, load_spec, parse_spec

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "slos" / "claims-api.slo.yaml"


def base_doc(**slo_overrides):
    slo = {
        "name": "x-availability",
        "type": "availability",
        "objective": 99.5,
        "description": "d",
        "metric": "http_requests_total",
        "selector": 'job="x"',
        "error_codes": "5..",
    }
    slo.update(slo_overrides)
    return {
        "service": "x",
        "owner": "t",
        "journey": "j",
        "window": "28d",
        "runbook_url": "r",
        "slos": [slo],
    }


# --- burn-rate math -------------------------------------------------------


def test_sre_workbook_factors_on_30_days():
    got = [
        round(burn_rate_factor("30d", aw.long, aw.budget_consumed), 4)
        for aw in DEFAULT_WINDOWS
    ]
    assert got == [14.4, 6.0, 1.0]


def test_factors_on_28_days():
    got = [
        round(burn_rate_factor("28d", aw.long, aw.budget_consumed), 4)
        for aw in DEFAULT_WINDOWS
    ]
    assert got == [13.44, 5.6, 0.9333]


def test_fast_burn_empties_the_budget_in_about_two_days():
    assert round(hours_to_exhaustion("28d", 13.44)) == 50


def test_threshold_for_99_5_percent():
    assert error_ratio_threshold(13.44, 0.005) == pytest.approx(0.0672)


# --- spec validation -------------------------------------------------------


def test_repo_spec_loads():
    spec = load_spec(SPEC)
    assert [s.name for s in spec.slos] == ["submit-availability", "submit-latency"]
    assert spec.slos[0].budget == pytest.approx(0.005)


@pytest.mark.parametrize(
    "override, message",
    [
        ({"objective": 100}, "no error budget"),
        ({"objective": 85}, "at least 90"),
        ({"type": "freshness"}, "type must be"),
        ({"selector": 'job="x",code="200"'}, "leave the code label out"),
        ({"error_codes": None}, "error_codes"),
        ({"name": "Bad_Name"}, "lowercase"),
    ],
)
def test_invalid_specs_are_rejected(override, message):
    with pytest.raises(SpecError, match=message):
        parse_spec(base_doc(**override))


def test_latency_needs_threshold():
    with pytest.raises(SpecError, match="threshold_seconds"):
        parse_spec(base_doc(type="latency", metric="http_request_duration_seconds"))


def test_duplicate_names_rejected():
    doc = base_doc()
    doc["slos"].append(dict(doc["slos"][0]))
    with pytest.raises(SpecError, match="unique"):
        parse_spec(doc)


def test_le_label_matches_python_client_format():
    assert le_label(2) == "2.0" and le_label(0.25) == "0.25"


# --- generated rules -------------------------------------------------------


def test_alerts_and_thresholds():
    rules = rule_file(load_spec(SPEC))["groups"][1]["rules"]
    by_name = {r["alert"]: r for r in rules}
    assert set(by_name) == {
        "ClaimsApiSubmitAvailabilityFastBurn",
        "ClaimsApiSubmitAvailabilitySlowBurn",
        "ClaimsApiSubmitLatencyFastBurn",
        "ClaimsApiSubmitLatencySlowBurn",
    }
    fast = by_name["ClaimsApiSubmitAvailabilityFastBurn"]
    assert fast["labels"]["severity"] == "page"
    assert "> 0.0672" in fast["expr"] and "> 0.028" in fast["expr"]
    assert "ratio_rate5m" in fast["expr"]  # every long window has a short partner


def test_client_errors_excluded_from_valid_events():
    records = rule_file(load_spec(SPEC))["groups"][0]["rules"]
    for r in records:
        if (
            r["record"].startswith("slo:sli_error")
            and "http_requests_total" in r["expr"]
        ):
            assert 'code!~"4.."' in r["expr"]


def test_generated_files_are_up_to_date():
    for rel, content in render(SPEC).items():
        assert (
            ROOT / "generated" / rel
        ).read_text() == content, f"run `make generate` ({rel})"


def test_generated_rules_are_valid_yaml():
    text = (ROOT / "generated/prometheus/claims-api.rules.yml").read_text()
    assert "&id" not in text
    assert len(yaml.safe_load(text)["groups"]) == 2
