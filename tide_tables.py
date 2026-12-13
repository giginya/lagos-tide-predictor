import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from tide_engine import as_utc


def detect_high_low(df):
    """Return strict interior extrema of an already sampled table."""
    heights = df["Height_m"].to_numpy()
    middle = heights[1:-1]
    highs = np.flatnonzero((middle > heights[:-2]) & (middle > heights[2:])) + 1
    lows = np.flatnonzero((middle < heights[:-2]) & (middle < heights[2:])) + 1
    return df.iloc[highs], df.iloc[lows]


def predict_high_low(engine, start, end):
    """Bracket on a five-minute grid and refine turning points on the model."""
    start, end = as_utc(start), as_utc(end)
    if end <= start:
        raise ValueError("End must be after start")

    step = pd.Timedelta(minutes=5)
    times = pd.date_range(start - 2 * step, end + 2 * step, freq=step)
    heights = np.concatenate([
        engine.heights(times[index:index + 20_000])
        for index in range(0, len(times), 20_000)
    ])
    changes = np.diff(heights)
    # Carry the slope across a sampled plateau to keep a single bracket.
    slopes = np.flatnonzero(changes)
    high, low = [], []
    turn_indices = np.flatnonzero(np.diff(np.sign(changes[slopes])))
    for index in turn_indices:
        left, right = slopes[index:index + 2]
        direction = -1 if changes[left] > 0 else 1
        origin = times[left]
        seconds = (times[right + 1] - origin).total_seconds()

        def objective(offset):
            return direction * engine.tide_height(origin + pd.Timedelta(seconds=offset))

        result = minimize_scalar(objective, bounds=(0, seconds), method="bounded",
                                 options={"xatol": 0.05})
        if not result.success:
            raise RuntimeError("Could not refine a tidal turning point")
        instant = origin + pd.Timedelta(seconds=result.x)
        if start <= instant <= end:
            (high if direction == -1 else low).append((instant, direction * result.fun))
    return tuple(pd.DataFrame({
        "Time": pd.to_datetime([event[0] for event in events], utc=True),
        "Height_m": [event[1] for event in events],
    }) for events in (high, low))


def monthly_tide_table(engine, year, month):
    start = pd.Timestamp(year=year, month=month, day=1, tz="Africa/Lagos")
    next_month = start + pd.offsets.MonthBegin()
    end = next_month - pd.Timedelta(microseconds=1)
    return engine.generate_series(start, end, 10), *predict_high_low(engine, start, end)
