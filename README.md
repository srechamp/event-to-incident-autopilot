<h1 align="center">Event to Incident Autopilot</h1>

SLOs defined as code, burn-rate alerts that are tested like code, and
monitoring events turned into deduplicated incidents, on a small demo of a
claim-submission service.

## The problem

Large enterprises run millions of IT tickets a year. A lot of L1 work is
people triaging alerts by hand: alerts that page on server symptoms instead
of user impact, the same problem opening five tickets, and thresholds nobody
can explain. The fix starts with agreeing what "working" means for users
(SLOs), alerting only when that promise is at risk, and turning each real
problem into exactly one incident.

## What's here

| Piece | Where | What it shows |
|---|---|---|
| SLO spec | `slos/claims-api.slo.yaml` | Availability and latency SLOs for one user journey, owned in git |
| Generator | `slo_gen/` | Spec to Prometheus recording rules, multiwindow burn-rate alerts, Grafana dashboard |
| Alert tests | `tests/promtool/` | An outage pages, a 2-minute blip doesn't, a slow leak opens a ticket, client errors don't count |
| Alert routing | `deploy/alertmanager/` | A page suppresses the duplicate ticket for the same SLO |
| Incident bridge | `services/incident_bridge/` | One incident per service and SLO, updated on repeat, resolved on recovery (dry run; ServiceNow on Friday) |
| Demo service | `services/claims_api/` | Metrics labelled by route template, and fault injection |
| SLO primer | `docs/SLO-PRIMER.md` | How to explain SLOs to a team that hasn't used them |

```mermaid
flowchart LR
  spec[slos/*.slo.yaml] -->|make generate| rules[Recording + burn-rate rules]
  spec --> dash[Grafana dashboard]
  api[claims-api] -->|/metrics| prom[Prometheus]
  rules --> prom
  prom -->|alerts| am[Alertmanager]
  am -->|webhook| bridge[Incident bridge]
  bridge -->|Friday| snow[ServiceNow]
  dash --> grafana[Grafana]
  prom --> grafana
```

## Quick start

Python required >=3.11 + Docker

```bash
python3 -m venv .venv && source .venv/bin/activate
make install
make test          # 25 Python tests; fails if generated rules are stale
make test-rules    # promtool: rules valid, 6 alert test cases pass
make up            # Grafana http://localhost:3000, Prometheus :9090, Alertmanager :9093
make outage        # 10% server errors; the page fires within a couple of minutes
make status        # firing alerts and open incidents
make calm          # recover; the alert and the incident resolve
make down          # delete everything
```

Change an SLO: edit the YAML, run `make generate`, commit the spec and the
generated files together. CI fails if they don't match.

## What the tests caught

Writing the alert tests first found a real bug: a service that had never
returned a 5xx had no error series at all, so its SLI showed as missing
instead of 100%. The fix is `or vector(0)` in the numerator. Deliberately
breaking the rules four ways (removing that fix, counting 4xx as valid
traffic, a page threshold 10x too sensitive, a ticket threshold 10x too lax)
makes the tests fail every time.

One caveat when demoing on a fresh stack: with less than an hour of data,
the 1-hour window only sees what exists, so alerts fire faster than they
would in production, and `make blip` will page until the stack has run for
an hour. The promtool tests use hours of synthetic history, and they are the
real proof.

## Three-minute walkthrough

1. "SLOs start from the user journey: a member submits a claim. Here's the
   spec. Good events over valid events, and client errors aren't valid."
2. "Nobody hand-writes alert thresholds. The generator turns the spec into
   burn-rate alerts: page when 2% of the month's budget burns in an hour,
   ticket when 10% burns in three days."
3. "The alerts are tested like code. An outage pages, a blip doesn't, a
   slow leak opens a ticket. The tests caught a real bug."
4. "Alertmanager suppresses the duplicate ticket, and the bridge keeps one
   incident per SLO, so one problem is one incident."
5. Run `make outage`, show the dashboard and the incident, `make calm`.
