"""Steady synthetic traffic for claims-api (standard library only).

Sends claim submissions at RPS requests per second, with INVALID_RATIO of
them malformed on purpose (they get a 422, which the SLO ignores), plus a
lookup after each successful submission. Prints a one-line summary every
30 seconds.
"""

from __future__ import annotations

import json
import os
import random
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

TARGET = os.environ.get("TARGET", "http://localhost:8000").rstrip("/")
RPS = float(os.environ.get("RPS", "20"))
INVALID_RATIO = float(os.environ.get("INVALID_RATIO", "0.05"))
WORKERS = int(os.environ.get("WORKERS", "8"))

counts: Counter = Counter()
lock = threading.Lock()


def _call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        TARGET + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        return 0, {}


def one_submission() -> None:
    if random.random() < INVALID_RATIO:
        body = {
            "member_id": "x",
            "provider_id": "p-1",
            "amount": -5,
        }  # fails validation
    else:
        body = {
            "member_id": f"m-{random.randint(1000, 9999)}",
            "provider_id": f"p-{random.randint(10, 99)}",
            "amount": round(random.uniform(20, 900), 2),
        }
    status, payload = _call("POST", "/claims", body)
    with lock:
        counts[status] += 1
    if status == 201 and "claim_id" in payload:
        _call("GET", f"/claims/{payload['claim_id']}")


def worker(interval: float) -> None:
    while True:
        started = time.monotonic()
        one_submission()
        time.sleep(max(0.0, interval - (time.monotonic() - started)))


def main() -> None:
    interval = WORKERS / RPS
    for _ in range(WORKERS):
        threading.Thread(target=worker, args=(interval,), daemon=True).start()
    print(f"loadgen: {RPS} req/s to {TARGET}, {INVALID_RATIO:.0%} invalid", flush=True)
    while True:
        time.sleep(30)
        with lock:
            snapshot = dict(counts)
            counts.clear()
        print(f"loadgen: last 30s by status {snapshot}", flush=True)


if __name__ == "__main__":
    main()
