"""Grafana error-budget dashboard for one service, built from its spec."""

from __future__ import annotations

from .burnrate import DEFAULT_WINDOWS, burn_rate_factor
from .spec import ServiceSpec

DS = {"type": "prometheus", "uid": "prometheus"}


def _sel(spec: ServiceSpec, name: str) -> str:
    return f'{{service="{spec.service}",slo="{name}"}}'


def _stat(
    pid, title, expr, x, y, steps, unit="percentunit", decimals=3, description=""
):
    return {
        "id": pid,
        "type": "stat",
        "title": title,
        "description": description,
        "datasource": DS,
        "gridPos": {"h": 6, "w": 5, "x": x, "y": y},
        "targets": [{"refId": "A", "expr": expr, "datasource": DS}],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "decimals": decimals,
                "thresholds": {"mode": "absolute", "steps": steps},
            },
            "overrides": [],
        },
        "options": {
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
            "colorMode": "background",
            "graphMode": "none",
            "textMode": "value",
        },
    }


def _timeseries(pid, title, targets, x, y, w, steps, unit, description=""):
    return {
        "id": pid,
        "type": "timeseries",
        "title": title,
        "description": description,
        "datasource": DS,
        "gridPos": {"h": 6, "w": w, "x": x, "y": y},
        "targets": [dict(t, datasource=DS) for t in targets],
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "custom": {
                    "thresholdsStyle": {"mode": "dashed"},
                    "lineWidth": 2,
                    "fillOpacity": 0,
                },
                "thresholds": {"mode": "absolute", "steps": steps},
            },
            "overrides": [],
        },
        "options": {
            "legend": {"displayMode": "list", "placement": "bottom"},
            "tooltip": {"mode": "multi"},
        },
    }


def dashboard(spec: ServiceSpec) -> dict:
    panels, pid, y = [], 1, 0
    page_factors = sorted(
        {
            round(burn_rate_factor(spec.window, aw.long, aw.budget_consumed), 4)
            for aw in DEFAULT_WINDOWS
            if aw.severity == "page"
        }
    )
    for slo in spec.slos:
        sel = _sel(spec, slo.name)
        panels.append(
            {
                "id": pid,
                "type": "row",
                "collapsed": False,
                "gridPos": {"h": 1, "w": 24, "x": 0, "y": y},
                "title": f"{slo.name}: {slo.objective}% over {spec.window}. {slo.description}",
            }
        )
        pid += 1
        y += 1
        panels.append(
            _stat(
                pid,
                f"SLI, last {spec.window}",
                f"1 - slo:sli_error:ratio_rate{spec.window}{sel}",
                0,
                y,
                [
                    {"color": "red", "value": None},
                    {"color": "green", "value": slo.target},
                ],
                description="Good events divided by valid events over the SLO window.",
            )
        )
        pid += 1
        panels.append(
            _stat(
                pid,
                "Error budget remaining",
                f"slo:error_budget:remaining_ratio{sel}",
                5,
                y,
                [
                    {"color": "red", "value": None},
                    {"color": "orange", "value": 0},
                    {"color": "green", "value": 0.25},
                ],
                decimals=1,
                description="1 = untouched, 0 = spent, below 0 = SLO missed.",
            )
        )
        pid += 1
        panels.append(
            _timeseries(
                pid,
                "Burn rate (1 = budget lasts exactly the window)",
                [
                    {
                        "refId": chr(65 + i),
                        "expr": f"slo:burn_rate:{aw.long}{sel}",
                        "legendFormat": aw.long,
                    }
                    for i, aw in enumerate(DEFAULT_WINDOWS)
                ],
                10,
                y,
                7,
                [{"color": "green", "value": None}]
                + [{"color": "red", "value": f} for f in page_factors],
                "none",
                description="Dashed lines are the page thresholds.",
            )
        )
        pid += 1
        panels.append(
            _timeseries(
                pid,
                "SLI, 5-minute view",
                [
                    {
                        "refId": "A",
                        "expr": f"1 - slo:sli_error:ratio_rate5m{sel}",
                        "legendFormat": "SLI",
                    },
                    {
                        "refId": "B",
                        "expr": f"slo:objective:ratio{sel}",
                        "legendFormat": "objective",
                    },
                ],
                17,
                y,
                7,
                [{"color": "green", "value": None}],
                "percentunit",
            )
        )
        pid += 1
        y += 6
    return {
        "uid": f"slo-{spec.service}",
        "title": f"SLOs: {spec.service}",
        "description": spec.journey,
        "tags": ["slo", spec.service],
        "timezone": "browser",
        "schemaVersion": 39,
        "version": 1,
        "refresh": "30s",
        "time": {"from": "now-3h", "to": "now"},
        "panels": panels,
    }
