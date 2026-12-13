"""UTC / exact UTide Greenwich scalar tidal reference for research."""
from dataclasses import dataclass
import json
from numbers import Integral
from pathlib import Path

import numpy as np
import pandas as pd
from utide._ut_constants import constit_index_dict
from utide.harmonics import FUV

CONVENTION = "UTide-0.3.1 exact Greenwich phase lag"
NO_NODAL = (False, True, False, False)
EXACT = (False, False, False, False)


@dataclass(frozen=True)
class Constituent:
    name: str
    amplitude_m: float
    greenwich_lag_deg: float


@dataclass(frozen=True)
class Station:
    station_id: str
    latitude_deg: float
    datum: str
    mean_level_m: float
    phase_convention: str
    provenance: str
    constituents: tuple[Constituent, ...]

    def __post_init__(self):
        if not all(isinstance(label, str) and label.strip()
                   for label in (self.station_id, self.datum, self.provenance)):
            raise ValueError("Station ID, height reference and constants provenance are required")
        if self.phase_convention != CONVENTION:
            raise ValueError(f"Required phase convention: {CONVENTION}")
        if not 5 <= abs(self.latitude_deg) <= 90:
            raise ValueError("Latitude must be in ±[5°, 90°] for this reference")
        if not np.isfinite(self.mean_level_m):
            raise ValueError("Mean level must be finite")
        names = [c.name for c in self.constituents]
        if not names or len(names) != len(set(names)):
            raise ValueError("Supply at least one constituent and no duplicate names")
        for c in self.constituents:
            if c.name not in constit_index_dict:
                raise ValueError(f"Unsupported constituent: {c.name}")
            if not np.isfinite(c.amplitude_m) or c.amplitude_m < 0:
                raise ValueError(f"Invalid amplitude for {c.name}")
            if not 0 <= c.greenwich_lag_deg < 360:
                raise ValueError(f"Phase for {c.name} must be in [0, 360) degrees")


def as_utc(value):
    """Parse a timestamp and require an explicit offset at the engine boundary."""
    try:
        instant = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Expected a valid timestamp with a UTC offset") from exc
    if pd.isna(instant) or not instant.tzinfo or instant.utcoffset() is None:
        raise ValueError("Each timestamp must include a UTC offset")
    return instant.tz_convert("UTC")


def utc_days(times):
    """Proleptic Gregorian days, with 1970-01-01T00Z represented by 719163."""
    if isinstance(times, pd.DatetimeIndex):
        if times.tz is None or times.hasnans:
            raise ValueError("Each timestamp must include a UTC offset")
        if times.empty:
            raise ValueError("Supply at least one timestamp")
        epoch = pd.Timestamp("1970-01-01", tz="UTC")
        return 719163.0 + np.asarray((times - epoch) / pd.Timedelta(days=1))

    seconds = [as_utc(value).timestamp() for value in times]
    if not seconds:
        raise ValueError("Supply at least one timestamp")
    return 719163.0 + np.asarray(seconds) / 86400.0


def astronomy(times, names, latitude_deg, *, nodal=True):
    """UTide exact F, U (degrees), V (degrees), in the requested order."""
    if not 5 <= abs(latitude_deg) <= 90:
        raise ValueError("Latitude must be in ±[5°, 90°] for this reference")
    d = utc_days(times)
    try:
        indices = [constit_index_dict[name] for name in names]
    except KeyError as exc:
        raise ValueError(f"Unsupported constituent: {exc.args[0]}") from exc
    f, u, v = FUV(d, d[0], indices, latitude_deg, EXACT if nodal else NO_NODAL)
    return f, u * 360, v * 360


def predict(times, station):
    """Return metres above station.datum, in input order."""
    f, u, v = astronomy(times, [c.name for c in station.constituents], station.latitude_deg)
    amplitude = [c.amplitude_m for c in station.constituents]
    lag = [c.greenwich_lag_deg for c in station.constituents]
    return station.mean_level_m + (f * np.cos(np.deg2rad(v + u - lag))) @ amplitude


def load_station(path):
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    spec["constituents"] = tuple(Constituent(**c) for c in spec["constituents"])
    return Station(**spec)


HISTORICAL_STATION_PATH = Path(__file__).parent / "data" / "lagos_c_historical.json"


class LagosTideEngine:
    """Generate UTC tide heights using a documented Greenwich-lag station fit."""

    def __init__(self, station=None):
        self.station = station if station is not None else load_station(HISTORICAL_STATION_PATH)

    def heights(self, times):
        return predict(times, self.station)

    def tide_height(self, t):
        return float(self.heights([t])[0])

    def generate_series(self, start, end, interval_minutes=30):
        if isinstance(interval_minutes, bool) or not isinstance(interval_minutes, Integral) or interval_minutes <= 0:
            raise ValueError("interval_minutes must be a positive integer")
        start, end = as_utc(start), as_utc(end)
        if end <= start:
            raise ValueError("End must be after start")
        times = pd.date_range(start=start, end=end, freq=pd.Timedelta(minutes=int(interval_minutes)))
        return pd.DataFrame({"Time": times, "Height_m": self.heights(times)})


if __name__ == "__main__":
    engine = LagosTideEngine()
    print(engine.generate_series("1995-06-15T00:00Z", "1995-06-16T00:00Z").head())
