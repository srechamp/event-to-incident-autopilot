"""Multiwindow, multi-burn-rate alerting math (Google SRE Workbook, ch. 5).

Burn rate = how fast the error budget is being spent, relative to spending it
evenly over the whole SLO window. A burn rate of 1 uses exactly the whole
budget by the end of the window; 14.4 on a 30-day window empties it in ~2 days.

Each alert pairs a long window (is this real?) with a short window (is it
still happening?), so a page fires fast for a real outage, ignores a brief
blip, and clears soon after recovery.
"""

from __future__ import annotations

from dataclasses import dataclass

from .spec import duration_hours


@dataclass(frozen=True)
class AlertWindow:
    severity: str  # "page" or "ticket"
    long: str  # e.g. "1h"
    short: str  # e.g. "5m"
    budget_consumed: float  # fraction of the window's budget spent in `long`


# The SRE Workbook's recommended starting point.
DEFAULT_WINDOWS: tuple[AlertWindow, ...] = (
    AlertWindow("page", "1h", "5m", 0.02),  # 2% of budget in 1 hour
    AlertWindow("page", "6h", "30m", 0.05),  # 5% of budget in 6 hours
    AlertWindow("ticket", "3d", "6h", 0.10),  # 10% of budget in 3 days
)


def burn_rate_factor(
    slo_window: str, long_window: str, budget_consumed: float
) -> float:
    """Burn rate that spends `budget_consumed` of the budget within `long_window`."""
    return budget_consumed * duration_hours(slo_window) / duration_hours(long_window)


def hours_to_exhaustion(slo_window: str, factor: float) -> float:
    """At a constant burn rate, hours until the whole budget is gone."""
    return duration_hours(slo_window) / factor


def error_ratio_threshold(factor: float, budget: float) -> float:
    """Error ratio that corresponds to the given burn rate."""
    return round(factor * budget, 10)
