from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
PRIORITIES = ("orange", "yellow", "green")


def generate_arrivals(
    rates_path: str | Path,
    horizon_minutes: float,
    rng: np.random.Generator,
    rate_multiplier: float = 1.0,
) -> list[tuple[float, str]]:
    """Generate priority-specific arrivals from piecewise hourly Poisson rates.

    For each weekday/hour/priority interval, N ~ Poisson(lambda * rate_multiplier)
    is sampled, then N event times are placed uniformly within that one-hour interval.
    This is a piecewise-constant nonhomogeneous Poisson process.
    """
    if rate_multiplier <= 0:
        raise ValueError("Arrival rate multiplier must be positive")
    rates = pd.read_csv(rates_path)
    required = {"day", "hour", "green_rate", "yellow_rate", "orange_rate"}
    missing = required.difference(rates.columns)
    if missing:
        raise ValueError(f"Arrival-rate file is missing columns: {sorted(missing)}")

    expected = {(day, hour) for day in DAY_NAMES for hour in range(1, 25)}
    actual = set(zip(rates["day"], rates["hour"].astype(int)))
    if actual != expected or len(rates) != 168:
        raise ValueError("Arrival-rate table must contain exactly 7 × 24 unique weekday-hour rows")
    if rates[list(required - {"day", "hour"})].isna().any().any():
        raise ValueError("Arrival-rate table contains missing values")
    if (rates[list(required - {"day", "hour"})] < 0).any().any():
        raise ValueError("Arrival rates cannot be negative")

    rate_lookup = rates.set_index(["day", "hour"])
    arrivals: list[tuple[float, str]] = []
    horizon_days = math.ceil(horizon_minutes / 1440.0)

    for day_index in range(horizon_days):
        day_name = DAY_NAMES[day_index % 7]
        day_start = day_index * 1440.0
        for hour_index in range(24):
            hour_number = hour_index + 1
            row = rate_lookup.loc[(day_name, hour_number)]
            interval_start = day_start + hour_index * 60.0
            for priority in PRIORITIES:
                rate = float(row[f"{priority}_rate"]) * float(rate_multiplier)
                count = int(rng.poisson(rate))
                if count == 0:
                    continue
                offsets = rng.uniform(0.0, 60.0, size=count)
                for offset in offsets:
                    event_time = interval_start + float(offset)
                    if event_time < horizon_minutes:
                        arrivals.append((event_time, priority))

    arrivals.sort(key=lambda item: item[0])
    return arrivals
