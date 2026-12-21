# Event-to-incident autopilot. `make help` lists targets.
PROM_IMAGE := prom/prometheus:v2.53.2
AM_IMAGE   := prom/alertmanager:v0.27.0
# Runs promtool/amtool from their official images, so nothing else to install.
# If you have local binaries, override: make test-rules PROMTOOL=promtool
PROMTOOL ?= docker run --rm -v "$(CURDIR)":/w -w /w --entrypoint promtool $(PROM_IMAGE)
AMTOOL   ?= docker run --rm -v "$(CURDIR)":/w -w /w --entrypoint amtool $(AM_IMAGE)
PY       ?= python3
API      := http://localhost:8000
CHAOS     = curl -s -X POST $(API)/admin/chaos -H 'content-type: application/json' -d

.PHONY: help install generate test test-rules lint ci up down outage blip slow latency calm status

help:
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-11s %s\n", $$1, $$2}'

install: ## Install Python dependencies (use a virtualenv)
	$(PY) -m pip install -r requirements-dev.txt

generate: ## Regenerate Prometheus rules and the Grafana dashboard from slos/
	$(PY) -m slo_gen generate

test: ## Python tests, and fail if generated files are stale
	$(PY) -m slo_gen check
	$(PY) -m pytest -q

test-rules: ## promtool: validate rules and run the alert unit tests
	$(PROMTOOL) check rules generated/prometheus/claims-api.rules.yml
	$(PROMTOOL) test rules tests/promtool/claims-api.test.yml

lint: ## amtool: validate the Alertmanager config
	$(AMTOOL) check-config deploy/alertmanager/alertmanager.yml

ci: test test-rules lint ## Everything CI runs

up: ## Start the stack (Grafana :3000, Prometheus :9090, Alertmanager :9093)
	docker compose up -d --build
	@echo "Grafana: http://localhost:3000  (dashboard: SLOs: claims-api)"

down: ## Stop and delete the stack and its data
	docker compose down -v --remove-orphans

outage: ## 10% server errors: the page fires within a minute or two
	$(CHAOS) '{"error_rate": 0.10}'; echo

blip: ## 100% errors for 2 minutes, then healthy: should NOT page once the stack has run an hour
	$(CHAOS) '{"error_rate": 1.0}'; echo; sleep 120; $(CHAOS) '{}'; echo

slow: ## 1% errors: a slow burn that opens a ticket, never a page
	$(CHAOS) '{"error_rate": 0.01}'; echo

latency: ## 30% of submissions take 2.5 s: the latency SLO pages
	$(CHAOS) '{"latency_ms": 2500, "latency_ratio": 0.30}'; echo

calm: ## Turn all fault injection off
	$(CHAOS) '{}'; echo

status: ## Firing alerts and open incidents
	@curl -s 'http://localhost:9090/api/v1/query?query=ALERTS%7Balertstate%3D%22firing%22%7D' | $(PY) -c "import sys,json;[print('firing:', a['metric']['alertname'], a['metric']['severity']) for a in json.load(sys.stdin)['data']['result']] or print('firing: none')"
	@curl -s http://localhost:8001/incidents | $(PY) -c "import sys,json;[print('incident:', i['correlation_id'], i['short_description'], 'x', i['occurrences']) for i in json.load(sys.stdin)] or print('incidents: none')"
