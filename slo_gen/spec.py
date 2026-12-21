"""Load and validate a per-service SLO spec."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

_DURATION = re.compile(r"^(\d+)([mhd])$")
_HOURS_PER_UNIT = {"m": 1 / 60, "h": 1.0, "d": 24.0}
_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
ALLOWED_WINDOWS = ("7d", "28d", "30d")
SLI_TYPES = ("availability", "latency")


class SpecError(ValueError):
    """The spec is invalid; the message says which field and why."""


def duration_hours(value: str) -> float:
    match = _DURATION.match(value)
    if not match:
        raise SpecError(f"bad duration {value!r}: use a number and m, h or d, e.g. 28d")
    return int(match.group(1)) * _HOURS_PER_UNIT[match.group(2)]


def le_label(seconds: float) -> str:
    """Bucket label as the Prometheus Python client writes it (2 -> "2.0")."""
    return repr(float(seconds))


@dataclass(frozen=True)
class SLO:
    name: str
    type: str
    objective: float  # percent, e.g. 99.5
    description: str
    metric: str
    selector: str
    exclude_codes: str | None = None
    error_codes: str | None = None
    threshold_seconds: float | None = None

    @property
    def target(self) -> float:
        return round(self.objective / 100, 10)

    @property
    def budget(self) -> float:
        """Allowed error ratio, e.g. 0.005 for a 99.5% objective."""
        return round(1 - self.target, 10)


@dataclass(frozen=True)
class ServiceSpec:
    service: str
    owner: str
    journey: str
    window: str
    runbook_url: str
    slos: tuple[SLO, ...]


def _require(doc: dict, key: str, where: str):
    if key not in doc or doc[key] in (None, ""):
        raise SpecError(f"{where}: missing required field {key!r}")
    return doc[key]


def _parse_slo(raw: dict, where: str) -> SLO:
    name = str(_require(raw, "name", where))
    where = f"{where} {name}"
    if not _NAME.match(name):
        raise SpecError(f"{where}: name must be lowercase words joined by hyphens")
    sli_type = _require(raw, "type", where)
    if sli_type not in SLI_TYPES:
        raise SpecError(f"{where}: type must be one of {SLI_TYPES}")
    objective = float(_require(raw, "objective", where))
    if not 90 <= objective < 100:
        raise SpecError(
            f"{where}: objective {objective} must be at least 90 and below 100; "
            "100% leaves no error budget, so every failure would page"
        )
    selector = str(_require(raw, "selector", where))
    if re.search(r"(^|,)\s*code\s*(=|!=|=~|!~)", selector):
        raise SpecError(
            f"{where}: leave the code label out of selector; use error_codes and exclude_codes"
        )
    slo = SLO(
        name=name,
        type=sli_type,
        objective=objective,
        description=str(_require(raw, "description", where)),
        metric=str(_require(raw, "metric", where)),
        selector=selector,
        exclude_codes=raw.get("exclude_codes"),
        error_codes=raw.get("error_codes"),
        threshold_seconds=raw.get("threshold_seconds"),
    )
    if sli_type == "availability" and not slo.error_codes:
        raise SpecError(f"{where}: availability SLOs need error_codes, e.g. '5..'")
    if sli_type == "latency":
        if slo.threshold_seconds is None or float(slo.threshold_seconds) <= 0:
            raise SpecError(f"{where}: latency SLOs need a positive threshold_seconds")
        if not slo.metric.endswith("_seconds"):
            raise SpecError(f"{where}: latency metric should be a histogram in seconds")
    return slo


def parse_spec(doc: dict, source: str = "spec") -> ServiceSpec:
    if not isinstance(doc, dict):
        raise SpecError(f"{source}: expected a mapping at the top level")
    window = str(_require(doc, "window", source))
    if window not in ALLOWED_WINDOWS:
        raise SpecError(f"{source}: window must be one of {ALLOWED_WINDOWS}")
    raw_slos = _require(doc, "slos", source)
    slos = tuple(_parse_slo(raw, f"{source} slo") for raw in raw_slos)
    names = [s.name for s in slos]
    if len(names) != len(set(names)):
        raise SpecError(f"{source}: SLO names must be unique, got {names}")
    return ServiceSpec(
        service=str(_require(doc, "service", source)),
        owner=str(_require(doc, "owner", source)),
        journey=str(_require(doc, "journey", source)),
        window=window,
        runbook_url=str(_require(doc, "runbook_url", source)),
        slos=slos,
    )


def load_spec(path: Path) -> ServiceSpec:
    return parse_spec(yaml.safe_load(Path(path).read_text()), source=str(path))
