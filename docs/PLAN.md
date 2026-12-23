# The Build plan

~~## Wednesday: SLOs as code (done)~~

- [x] Claims demo service with request and latency metrics, and fault injection
- [x] SLO spec per service in YAML (`slos/claims-api.slo.yaml`)
- [x] Generator: spec to Prometheus recording rules, multiwindow burn-rate alerts, Grafana dashboard
- [x] Alert unit tests with promtool: outage pages, blip doesn't, slow leak opens a ticket, client errors neither burn nor dilute the budget
- [x] Alertmanager routing with inhibition (a page suppresses the duplicate ticket)
- [x] Incident bridge in dry-run mode: one deduplicated incident per service and SLO
- [x] Tested end to end against real Prometheus and Alertmanager

**Your part tonight (30 minutes):** unzip, `make install`, `make test`, then
`make up` and open Grafana on localhost:3000. Read `docs/SLO-PRIMER.md`
aloud once.

## Thursday: watch it work, and measure noise

- [ ] `make up`, let it run, then `make outage` and watch the dashboard and `make status`
- [ ] `make calm` and watch the page resolve and the incident close
- [ ] Screenshot the dashboard during the outage (interview material)
- [ ] Write `scripts/noise_compare.py`: simulate a week of traffic with a few blips and one real incident;
      count pages from a naive "error rate > 1% for 5 minutes" alert versus the burn-rate alerts
- [ ] Put the result in the README as one sentence with numbers

## Friday: ServiceNow

- [ ] Get a free Personal Developer Instance at developer.servicenow.com
- [ ] In `services/incident_bridge/app.py`, add a client for the Table API
      (`POST /api/now/table/incident`, then `PATCH` by sys_id), looked up by `correlation_id`
- [ ] Resolve the incident on `status: resolved` with a close note
- [ ] Keep credentials in environment variables only; never commit them
- [ ] Tests with the HTTP calls mocked; one manual run against the instance

## Saturday: self-healing and AIOps

- [ ] Remediation hook: on a page for a known failure mode, run a guarded action
      (for the demo, `POST /admin/chaos {}` stands in for a rollback); rate-limit it, log it,
      and write a work note to the incident. Anything unknown goes to a human.
- [ ] Anomaly detection on the 5-minute SLI (an exponentially weighted moving average with a
      z-score), and group alerts that start within a few minutes of each other into one incident

## Sunday: readiness gate and rehearsal

- [ ] `scripts/readiness.py` + CI step: fail if a service has no SLO spec, no generated alerts,
      or a runbook link that doesn't exist
- [ ] One-page reliability report: incidents, time to detect, time to resolve, auto-resolved count
- [ ] Optional: a small TypeScript service with a planted bug, fixed and tested
- [ ] Rehearse the 3-minute walkthrough in the README twice; `make down` when done

## Guardrails

- Build on the personal laptop, or on the Azure jump-box (`az vm deallocate` after each session).
- `make down` deletes the containers and their data.
