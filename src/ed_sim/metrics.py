from __future__ import annotations

from typing import Any

import numpy as np


class TimeWeightedArea:
    """Integrates a piecewise-constant value over the measurement window."""

    def __init__(self, initial_value: float, measurement_start: float, horizon: float):
        self.value = float(initial_value)
        self.measurement_start = float(measurement_start)
        self.horizon = float(horizon)
        self.last_time = 0.0
        self.area = 0.0

    def set(self, now: float, new_value: float) -> None:
        left = max(self.last_time, self.measurement_start)
        right = min(float(now), self.horizon)
        if right > left:
            self.area += self.value * (right - left)
        self.last_time = float(now)
        self.value = float(new_value)

    def finish(self) -> float:
        left = max(self.last_time, self.measurement_start)
        right = self.horizon
        if right > left:
            self.area += self.value * (right - left)
        self.last_time = self.horizon
        return self.area

    def mean(self) -> float:
        duration = self.horizon - self.measurement_start
        if duration <= 0:
            return 0.0
        return self.area / duration


def kaplan_meier_summary(durations: list[float], events: list[bool]) -> dict[str, Any]:
    """Summarize right-censored durations using the Kaplan-Meier estimator.

    Args:
        durations: Non-negative observed event times or right-censoring times.
        events: Boolean flags where True indicates an observed event and False
            indicates right-censoring at the horizon.

    Returns:
        Dictionary containing eligible/observed/censored counts, observed-only
        uncensored arithmetic mean, Kaplan-Meier restricted mean survival time
        (RMST) integrated up to tau = max(durations), KM median, and tail
        survival probability S(tau). When zero observations are censored,
        km_rmst equals the exact arithmetic mean.
    """
    n_total = len(durations)
    if n_total != len(events):
        raise ValueError("durations and events must have identical lengths")
    if n_total == 0:
        return {
            "n_eligible": 0,
            "n_observed": 0,
            "n_censored": 0,
            "observed_mean": None,
            "km_rmst": None,
            "km_tau": None,
            "km_median": None,
            "km_tail_survival": None,
        }

    dur_arr = np.asarray(durations, dtype=float)
    evt_arr = np.asarray(events, dtype=bool)
    if np.any(dur_arr < 0):
        raise ValueError("Durations cannot be negative")

    observed_vals = dur_arr[evt_arr]
    n_observed = int(observed_vals.size)
    n_censored = int(n_total - n_observed)
    observed_mean = float(np.mean(observed_vals)) if n_observed > 0 else None

    if n_censored == 0:
        # Without censoring, RMST up to max(durations) equals the exact sample mean.
        sorted_vals = np.sort(dur_arr)
        probs = 1.0 - np.arange(1, n_total + 1) / n_total
        idx_med = np.searchsorted(-probs, -0.5, side="left")
        km_median = float(sorted_vals[idx_med]) if idx_med < n_total else None
        return {
            "n_eligible": n_total,
            "n_observed": n_observed,
            "n_censored": 0,
            "observed_mean": observed_mean,
            "km_rmst": observed_mean,
            "km_tau": float(sorted_vals[-1]),
            "km_median": km_median,
            "km_tail_survival": 0.0,
        }

    order = np.argsort(dur_arr, kind="mergesort")
    sorted_d = dur_arr[order]
    sorted_e = evt_arr[order]

    unique_times, start_idx = np.unique(sorted_d, return_index=True)
    n_at_risk = n_total
    survival = 1.0
    prev_t = 0.0
    rmst = 0.0
    km_median: float | None = None

    for i, t in enumerate(unique_times):
        end_idx = start_idx[i + 1] if i + 1 < len(unique_times) else n_total
        block_events = sorted_e[start_idx[i]:end_idx]
        d_j = int(np.sum(block_events))
        c_j = int(block_events.size - d_j)

        if t > prev_t:
            rmst += survival * float(t - prev_t)
            prev_t = float(t)

        # Standard convention at ties: events precede censorings.
        if d_j > 0 and n_at_risk > 0:
            survival *= 1.0 - d_j / n_at_risk
            if km_median is None and survival <= 0.5 + 1e-12:
                km_median = float(t)

        n_at_risk -= d_j + c_j

    return {
        "n_eligible": n_total,
        "n_observed": n_observed,
        "n_censored": n_censored,
        "observed_mean": observed_mean,
        "km_rmst": float(rmst),
        "km_tau": float(unique_times[-1]),
        "km_median": km_median,
        "km_tail_survival": float(survival),
    }
