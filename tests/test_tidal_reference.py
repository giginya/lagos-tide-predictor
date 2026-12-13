import unittest
from dataclasses import replace
from pathlib import Path
from zoneinfo import ZoneInfo
from datetime import datetime

import numpy as np
from utide._ut_constants import cycles_per_hour

from tide_engine import (CONVENTION, Constituent, Station, astronomy,
                             load_station, predict, utc_days)


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.station = Station("SYNTH", 6.4233, "Synthetic zero", 1.2, CONVENTION,
                               "Regression fixture", (Constituent("S2", .4, 30.0),))
        self.times = ["2026-12-12T00:00Z", "2026-12-12T06:00Z", "2026-12-12T12:00Z"]

    def test_utc_wat_and_numeric_epoch(self):
        self.assertEqual(utc_days(["1970-01-01T00:00Z"])[0], 719163)
        np.testing.assert_array_equal(predict(["2026-12-12T00:00Z"], self.station),
                                     predict([datetime(2026,12,12,1,tzinfo=ZoneInfo("Africa/Lagos"))],
                                             self.station))

    def test_reject_naive_missing_or_empty_times(self):
        for t in ([datetime(2026,12,12)], ["2026-12-12T00:00"], [None], [], [np.datetime64("NaT","s")]):
            with self.subTest(t=t), self.assertRaises(ValueError):
                predict(t, self.station)

    def test_s2_greenwich_argument_from_solar_time(self):
        f, u, v = astronomy(self.times, ["S2"], 6.4233, nodal=False)
        np.testing.assert_array_equal(f[:,0], [1,1,1])
        np.testing.assert_array_equal(u[:,0], [0,0,0])
        np.testing.assert_allclose(v[:,0]%360, [0,180,0], rtol=0, atol=2e-9)

    def test_m2_argument_rate_and_golden_nodal_snapshot(self):
        f, u, v = astronomy(["2026-05-24T00:00Z","2026-05-24T01:00Z"], ["M2"], 6.4233)
        self.assertAlmostEqual((v[1,0]-v[0,0])%360, 28.984104, places=5)
        np.testing.assert_allclose([f[0,0], u[0,0], v[0,0]],
                                   [.966158420545,.938642057018,-181.152483202166], rtol=0, atol=2e-8)

    def test_signed_lag_height_and_datum_offset(self):
        t = ["2026-12-12T04:00Z", "2026-12-12T10:00Z"]
        f,u,v = astronomy(t,["S2"],6.4233)
        np.testing.assert_allclose(predict(t,self.station), 1.2 + .4*f[:,0]*np.cos(np.deg2rad(u[:,0]+[90,270])),
                                   rtol=0,atol=1e-9)
        np.testing.assert_allclose(predict(t,replace(self.station,mean_level_m=1.5))-predict(t,self.station), .3)

    def test_batch_order_and_split_invariance(self):
        full = predict(self.times, self.station)
        np.testing.assert_array_equal(predict(list(reversed(self.times)),self.station),full[::-1])
        np.testing.assert_array_equal(np.concatenate([predict([t],self.station) for t in self.times]), full)

    def test_reject_bad_station_metadata_and_unknown_constants(self):
        for values in [dict(datum=""), dict(provenance=""), dict(latitude_deg=3),
                       dict(phase_convention="unspecified"), dict(mean_level_m=np.nan),
                       dict(constituents=self.station.constituents*2),
                       dict(constituents=(Constituent("unsupported",.4,30),)),
                       dict(constituents=(Constituent("M2",-.4,30),)),
                       dict(constituents=(Constituent("M2",.4,360),))]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                replace(self.station, **values)

    def test_compound_arguments_and_nodal_factors(self):
        f,u,v = astronomy(self.times, ["M2","N2","S2","MN4","MS4","M4"], 6.4233)
        for k,i,j in [(3,0,1),(4,0,2),(5,0,0)]:
            np.testing.assert_allclose((v[:,k]-v[:,i]-v[:,j])/360, 0, atol=1e-12)
            np.testing.assert_allclose(u[:,k], u[:,i]+u[:,j])
            np.testing.assert_allclose(f[:,k], f[:,i]*f[:,j])

    def test_triplet_distinct_nominal_and_exact_basis(self):
        names = ["Q1","NO1","BET1"]
        speeds = [cycles_per_hour[n]*360 for n in names]
        np.testing.assert_allclose(speeds,[13.398660936,14.496693984,14.414556708],atol=1e-7,rtol=0)
        t = [f"2026-12-{day:02}T00:00Z" for day in range(1,31)]
        f,u,v = astronomy(t,names,6.4233)
        z = f * np.exp(1j*np.deg2rad(v+u))
        self.assertEqual(np.linalg.matrix_rank(np.column_stack([z.real,z.imag])),6)

    def test_saved_historical_station(self):
        config = Path(__file__).parents[1]/"data"/"lagos_c_historical.json"
        self.assertAlmostEqual(predict(["1995-06-15T00:00Z"], load_station(config))[0], 1.12044995, places=7)


if __name__ == "__main__":
    unittest.main()
