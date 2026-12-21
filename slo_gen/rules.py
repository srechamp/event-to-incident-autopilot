"""Build Prometheus recording and alerting rules from a ServiceSpec."""

from __future__ import annotations

from .burnrate import (
    DEFAULT_WINDOWS,
    AlertWindow,
    burn_rate_factor,
    error_ratio_threshold,
    hours_to_exhaustion,
)
from .spec import SLO, ServiceSpec, le_label

RATIO = "slo:sli_error:ratio_rate{w}"
BURN = "slo:burn_rate:{w}"


def _num(x: float) -> str:
    return format(x, ".10g")


def _camel(*parts: str) -> str:
    return "".join(
        p.capitalize() for chunk in parts for p in chunk.replace("_", "-").split("-")
    )


def _matchers(slo: SLO, extra: str = "") -> str:
    m = slo.selector
    if slo.exclude_codes:
        m += f',code!~"{slo.exclude_codes}"'
    return m + extra


def error_ratio_expr(slo: SLO, window: str) -> str:
    """Share of valid events that were bad, over `window`."""
    if slo.type == "availability":
        # `or vector(0)`: a service that has never failed has no error series
        # at all; without this its SLI would be missing instead of 100%.
        bad = f'(sum(rate({slo.metric}{{{_matchers(slo)},code=~"{slo.error_codes}"}}[{window}])) or vector(0))'
        valid = f"sum(rate({slo.metric}{{{_matchers(slo)}}}[{window}]))"
        return f"{bad}\n/\n{valid}\n"
    le = le_label(slo.threshold_seconds)
    good = (
        f'sum(rate({slo.metric}_bucket{{{_matchers(slo, f",le=\"{le}\"")}}}[{window}]))'
    )
    valid = f"sum(rate({slo.metric}_count{{{_matchers(slo)}}}[{window}]))"
    return f"1 - (\n  {good}\n  /\n  {valid}\n)\n"


def _labels(spec: ServiceSpec, slo: SLO) -> dict:
    return {"service": spec.service, "slo": slo.name, "sli_type": slo.type}


def _sel(spec: ServiceSpec, slo: SLO) -> str:
    return f'{{service="{spec.service}",slo="{slo.name}"}}'


def windows_needed(spec: ServiceSpec, alert_windows=DEFAULT_WINDOWS) -> list[str]:
    seen: list[str] = []
    for aw in alert_windows:
        for w in (aw.short, aw.long):
            if w not in seen:
                seen.append(w)
    if spec.window not in seen:
        seen.append(spec.window)
    return seen


def recording_rules(spec: ServiceSpec, alert_windows=DEFAULT_WINDOWS) -> list[dict]:
    rules: list[dict] = []
    for slo in spec.slos:
        labels = _labels(spec, slo)
        for w in windows_needed(spec, alert_windows):
            rules.append(
                {
                    "record": RATIO.format(w=w),
                    "expr": error_ratio_expr(slo, w),
                    "labels": labels,
                }
            )
        for aw in alert_windows:
            rules.append(
                {
                    "record": BURN.format(w=aw.long),
                    "expr": f"{RATIO.format(w=aw.long)}{_sel(spec, slo)} / {_num(slo.budget)}",
                    "labels": labels,
                }
            )
        rules.append(
            {
                "record": "slo:objective:ratio",
                "expr": f"vector({_num(slo.target)})",
                "labels": labels,
            }
        )
        rules.append(
            {
                "record": "slo:error_budget:remaining_ratio",
                "expr": f"1 - ({RATIO.format(w=spec.window)}{_sel(spec, slo)} / {_num(slo.budget)})",
                "labels": labels,
            }
        )
    return rules


def _pair(spec: ServiceSpec, slo: SLO, aw: AlertWindow) -> tuple[str, float]:
    factor = burn_rate_factor(spec.window, aw.long, aw.budget_consumed)
    threshold = error_ratio_threshold(factor, slo.budget)
    expr = (
        f"(\n  {RATIO.format(w=aw.long)}{_sel(spec, slo)} > {_num(threshold)}\n"
        f"  and\n  {RATIO.format(w=aw.short)}{_sel(spec, slo)} > {_num(threshold)}\n)"
    )
    return expr, factor


def _describe(spec: ServiceSpec, aw: AlertWindow, factor: float) -> str:
    return (
        f"{aw.budget_consumed:.0%} of the {spec.window} budget in {aw.long} "
        f"(burn rate {factor:.4g}x, budget gone in ~{hours_to_exhaustion(spec.window, factor):.0f}h)"
    )


def alert_rules(spec: ServiceSpec, alert_windows=DEFAULT_WINDOWS) -> list[dict]:
    rules: list[dict] = []
    for slo in spec.slos:
        for severity, suffix in (("page", "FastBurn"), ("ticket", "SlowBurn")):
            group = [aw for aw in alert_windows if aw.severity == severity]
            if not group:
                continue
            parts, why = [], []
            for aw in group:
                expr, factor = _pair(spec, slo, aw)
                parts.append(expr)
                why.append(_describe(spec, aw, factor))
            rules.append(
                {
                    "alert": _camel(spec.service, slo.name) + suffix,
                    "expr": "\nor\n".join(parts) + "\n",
                    "labels": {
                        "severity": severity,
                        "service": spec.service,
                        "slo": slo.name,
                        "team": spec.owner,
                    },
                    "annotations": {
                        "summary": f"{spec.service} {slo.name}: error budget burning "
                        f"{'fast' if severity == 'page' else 'slowly'}",
                        "description": (
                            f"SLO: {slo.objective}% {slo.description.lower()} over {spec.window}. "
                            f"Fires on {' or '.join(why)}. "
                            "Error ratio over the long window: {{ $value | humanizePercentage }}."
                        ),
                        "journey": spec.journey,
                        "runbook_url": spec.runbook_url,
                    },
                }
            )
    return rules


def rule_file(spec: ServiceSpec, alert_windows=DEFAULT_WINDOWS) -> dict:
    return {
        "groups": [
            {
                "name": f"slo-recording-{spec.service}",
                "interval": "30s",
                "rules": recording_rules(spec, alert_windows),
            },
            {
                "name": f"slo-alerts-{spec.service}",
                "rules": alert_rules(spec, alert_windows),
            },
        ]
    }
