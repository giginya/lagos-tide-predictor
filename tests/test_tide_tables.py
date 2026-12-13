import unittest

import numpy as np
import pandas as pd

from tide_engine import LagosTideEngine
from tide_tables import monthly_tide_table, predict_high_low


class SyntheticTide:
    epoch = pd.Timestamp("1995-06-15T00:02:17Z")
    period = pd.Timedelta(hours=12)

    def heights(self, times):
        cycles = (pd.DatetimeIndex(times) - self.epoch) / self.period
        return np.cos(2 * np.pi * cycles)

    def tide_height(self, instant):
        return self.heights([instant])[0]


class TideTableTests(unittest.TestCase):
    def test_refines_events_and_keeps_them_within_request(self):
        engine = SyntheticTide()
        high, low = predict_high_low(engine, "1995-06-15T00:00Z", "1995-06-15T13:00Z")
        self.assertEqual((len(high), len(low)), (2, 1))
        for instant, expected in zip(high["Time"], [engine.epoch, engine.epoch + engine.period]):
            self.assertLess(abs((instant - expected).total_seconds()), 0.1)
        self.assertLess(abs((low["Time"].iloc[0] - engine.epoch - engine.period / 2).total_seconds()), 0.1)
        np.testing.assert_allclose(high["Height_m"], 1, atol=1e-12)
        np.testing.assert_allclose(low["Height_m"], -1, atol=1e-12)

    def test_monthly_table_includes_last_wat_day(self):
        df, high, low = monthly_tide_table(LagosTideEngine(), 1995, 6)
        self.assertEqual(len(df), 30 * 24 * 6)
        self.assertEqual(df["Time"].iloc[-1].tz_convert("Africa/Lagos").isoformat(),
                         "1995-06-30T23:50:00+01:00")
        self.assertGreater(len(high), 30)
        self.assertGreater(len(low), 30)
