# incident-bridge: Alertmanager webhook -> incident record.

# Tonight (dry run): turns each alert into the ServiceNow incident it *would*
# create, update or resolve, keyed by a stable correlation ID so a repeated
# alert updates one incident instead of opening a new one. Records go to
# INCIDENT_LOG (JSON lines) and GET /incidents.

# Next: set SNOW_INSTANCE, SNOW_USER and SNOW_PASSWORD to send the same
# payloads to a ServiceNow developer instance (see docs/PLAN.md, day 3).


from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Request

INCIDENT_LOG = Path(os.environ.get("INCIDENT_LOG", "incidents.jsonl"))

# Alert severity -> ServiceNow urgency (1 high, 3 low).
URGENCY = {"page": 1, "ticket": 3}


def correlation_id(labels: dict) -> str:
    """Same service, SLO and alert -> same incident, however often it fires."""
    key = "|".join(labels.get(k, "") for k in ("service", "slo", "alertname"))
    return "slo-" + hashlib.sha256(key.encode()).hexdigest()[:16]


def to_incident(alert: dict) -> dict:
    labels, ann = alert.get("labels", {}), alert.get("annotations", {})
    return {
        "correlation_id": correlation_id(labels),
        "short_description": ann.get("summary", labels.get("alertname", "alert")),
        "description": "\n".join(
            filter(
                None,
                [
                    ann.get("description"),
                    (
                        f"User journey: {ann.get('journey')}"
                        if ann.get("journey")
                        else None
                    ),
                    (
                        f"Runbook: {ann.get('runbook_url')}"
                        if ann.get("runbook_url")
                        else None
                    ),
                ],
            )
        ),
        "urgency": URGENCY.get(labels.get("severity"), 3),
        "impact": 2,
        "assignment_group": labels.get("team", "unassigned"),
        "cmdb_ci": labels.get("service"),
    }


def create_app(log_path: Path = INCIDENT_LOG) -> FastAPI:
    app = FastAPI(title="incident-bridge")
    app.state.open = {}

    @app.post("/alerts")
    async def receive(request: Request):
        payload = await request.json()
        actions = []
        for alert in payload.get("alerts", []):
            incident = to_incident(alert)
            cid = incident["correlation_id"]
            existing = app.state.open.get(cid)
            if alert.get("status") == "resolved":
                if existing is None:
                    continue
                action = "resolve"
                app.state.open.pop(cid)
            elif existing is None:
                action = "create"
                app.state.open[cid] = {**incident, "occurrences": 1}
            else:
                action = "update"
                existing["occurrences"] += 1
            record = {
                "at": datetime.now(timezone.utc).isoformat(),
                "action": action,
                **incident,
            }
            actions.append(record)
            with log_path.open("a") as f:
                f.write(json.dumps(record) + "\n")
            print(
                f"incident-bridge: {action} {cid} {incident['short_description']}",
                flush=True,
            )
        return {
            "actions": [
                {"action": a["action"], "correlation_id": a["correlation_id"]}
                for a in actions
            ]
        }

    @app.get("/incidents")
    async def incidents():
        return list(app.state.open.values())

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok"}

    return app


app = create_app()
