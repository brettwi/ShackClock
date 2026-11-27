"""Unit tests for the non-GUI pieces. Run: python -m unittest discover -s tests"""
import math
import unittest
from datetime import datetime, timezone

import numpy as np

from shackclock import astro, geo
from shackclock.services import beacons as B
from shackclock.services import propagation as P
from shackclock.services.cluster import band_of, parse_spot
from shackclock.services.cty import CtyDB
from shackclock.services.noaa import SolarData, _parse_dgd_planetary_a


class TestGeo(unittest.TestCase):
    def test_grid_roundtrip(self):
        lat, lon = geo.grid_to_latlon("HH06SX")
        self.assertAlmostEqual(lat, -13.021, places=2)
        self.assertAlmostEqual(lon, -38.458, places=2)
        self.assertEqual(geo.latlon_to_grid(lat, lon).upper(), "HH06SX")

    def test_distance_bearing(self):
        # Salvador -> London is about 8,070 km, roughly NNE.
        d, b = geo.distance_bearing(-12.98, -38.45, 51.5, -0.12)
        self.assertTrue(7900 < d < 8200, d)
        self.assertTrue(20 < b < 40, b)

    def test_projection_inverse_matches_forward(self):
        proj = geo.AzimuthalEquidistant(-12.98, -38.45, 400, 400, 380)
        x, y = proj.forward(51.5, -0.12)
        lat, lon, inside = proj.inverse_grid(np.array([x]), np.array([y]))
        self.assertTrue(inside[0])
        self.assertAlmostEqual(math.degrees(lat[0]), 51.5, places=3)
        self.assertAlmostEqual(math.degrees(lon[0]), -0.12, places=3)


class TestAstro(unittest.TestCase):
    def test_salvador_sun_times(self):
        # Salvador on 2026-11-25: sunrise ~04:56 local (07:56Z), sunset ~17:44 (20:44Z).
        rise, set_ = astro.sun_rise_set(-12.98, -38.45, datetime(2026, 11, 25, tzinfo=timezone.utc))
        self.assertEqual((rise.hour, set_.hour), (7, 20))
        self.assertTrue(50 <= rise.minute <= 59, rise)
        self.assertTrue(38 <= set_.minute <= 50, set_)

    def test_subsolar_point(self):
        # Late November: declination about -21 deg; at 12:00Z the sun is near lon 0..-4 E.
        lat, lon = astro.subsolar_point(datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc))
        self.assertTrue(-22 < lat < -20, lat)
        self.assertTrue(-5 < lon < 0, lon)


class TestBeacons(unittest.TestCase):
    def test_schedule_start_of_cycle(self):
        sched = B.schedule(datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc))
        self.assertEqual(sched[0][2][0], "4U1UN")   # 14.100 at slot 0
        self.assertEqual(sched[1][2][0], "YV5B")    # 18.110 lags one slot
        self.assertEqual(sched[0][3][0], "VE8AT")   # next on 14.100

    def test_slot_10s(self):
        slot, left = B.slot_info(datetime(2026, 1, 1, 0, 3, 25, tzinfo=timezone.utc))
        self.assertEqual(slot, 2)
        self.assertAlmostEqual(left, 5.0)


class TestCluster(unittest.TestCase):
    def test_live_line(self):
        s = parse_spot("DX de G3WW-20:    7036.3  G3WW         CWOps - CWT                    1345Z")
        self.assertEqual((s.spotter, s.dx, s.freq_khz, s.band, s.time_utc),
                         ("G3WW-20", "G3WW", 7036.3, "40m", "1345"))

    def test_history_line(self):
        s = parse_spot(" 28074.0  VP8ADR      25-Nov-2026 1153Z  GD18 - 1483Hz             <F5NLY>")
        self.assertEqual((s.dx, s.spotter, s.band), ("VP8ADR", "F5NLY", "10m"))

    def test_rejects_prompt(self):
        self.assertIsNone(parse_spot("PY6/WA6SXU de VE7CC-1 25-Nov-2026 1403Z   CCC >"))

    def test_home_call(self):
        from shackclock.services.cluster import home_call
        self.assertEqual(home_call("PY6/WA6SXU"), "WA6SXU")
        self.assertEqual(home_call("K1ABC/P"), "K1ABC")
        self.assertEqual(home_call("W1AW"), "W1AW")

    def test_band(self):
        self.assertEqual(band_of(14074), "20m")
        self.assertEqual(band_of(9000), "")


class TestCty(unittest.TestCase):
    SAMPLE = """Brazil:                   11:  15:  SA:  -10.00:    53.00:     3.0:  PY:
    PP,PQ,PR,PS,PT,PU,PV,PW,PX,PY,ZV,ZW,ZX,ZY,ZZ;
United States:            05:  08:  NA:   37.53:    91.67:     5.0:  K:
    AA,AB,K,N,W,=WA6SXU/MM;
"""

    def test_lookup(self):
        db = CtyDB()
        db.parse(self.SAMPLE)
        self.assertEqual(db.lookup("PY6/WA6SXU").name, "Brazil")
        self.assertEqual(db.lookup("W1AW").name, "United States")
        self.assertAlmostEqual(db.lookup("PY1AA").lon, -53.0)   # cty.dat is +west


class TestNoaa(unittest.TestCase):
    def test_dgd_parse(self):
        txt = ("2026 11 24     3  1 0 2 1 1 1 0 1     3  0 0 2 3 1 0 0 0     4   1.00\n"
               "2026 11 25    -1  3 3 2 1-1-1-1-1    -1  1 0 3 2-1-1-1-1     7   3.00\n")
        self.assertEqual(_parse_dgd_planetary_a(txt), 7.0)

    def test_effective_ssn(self):
        self.assertAlmostEqual(SolarData(sfi=63.7).effective_ssn(False), 0.0, places=3)
        self.assertTrue(55 < SolarData(sfi=109).effective_ssn(False) < 60)


class TestPropagation(unittest.TestCase):
    def test_day_night_behavior(self):
        lat = np.radians([51.5, -8.05])      # London (8,070 km), Recife (~700 km)
        lon = np.radians([-0.12, -34.9])
        p = P.PropParams()
        noon = datetime(2026, 11, 25, 15, 0, tzinfo=timezone.utc)
        night = datetime(2026, 11, 25, 4, 0, tzinfo=timezone.utc)
        r20_day, _ = P.predict(-12.98, -38.45, lat, lon, 14.15, noon, 60, 2, p)
        r20_night, _ = P.predict(-12.98, -38.45, lat, lon, 14.15, night, 60, 2, p)
        r80_night, _ = P.predict(-12.98, -38.45, lat, lon, 3.65, night, 60, 2, p)
        self.assertGreater(r20_day[0], r20_night[0])     # 20m to Europe: day > night
        self.assertGreater(r80_night[1], 80)              # 80m short path at night: open
        self.assertTrue(np.all((r20_day >= 0) & (r20_day <= 100)))


class TestConfig(unittest.TestCase):
    def _cfg(self, **station):
        import copy
        from shackclock import config
        cfg = copy.deepcopy(config.DEFAULTS)
        cfg["station"].update(station)
        return cfg

    def test_fresh_install_not_configured(self):
        from shackclock import config
        self.assertFalse(config.is_configured(self._cfg()))

    def test_grid_mode(self):
        from shackclock import config
        lat, lon, grid = config.station_location(self._cfg(callsign="W1AW", grid="fn31PR"))
        self.assertEqual(grid, "FN31pr")
        self.assertAlmostEqual(lat, 41.73, places=1)

    def test_latlon_mode_and_grid(self):
        from shackclock import config
        cfg = self._cfg(callsign="X", location_mode="latlon", lat=-12.98, lon=-38.45)
        self.assertEqual(config.station_location(cfg)[2], "HH07sa")  # just north of HH06sx
        cfg["station"]["lat"] = 95
        self.assertIsNone(config.station_location(cfg))

    def test_bad_grid(self):
        from shackclock import config
        self.assertIsNone(config.station_location(self._cfg(grid="ZZ99")))

    def test_cluster_fallbacks(self):
        from shackclock import config
        cfg = self._cfg()
        cfg["cluster"].update(host="w3lpl.net", port=7373)
        servers = config.cluster_servers(cfg)
        self.assertEqual(servers[0], ("w3lpl.net", 7373))
        self.assertEqual(len(servers), len(set(servers)))
        cfg["cluster"]["fallback"] = False
        self.assertEqual(config.cluster_servers(cfg), [("w3lpl.net", 7373)])

    def test_migrate_v1_servers(self):
        from shackclock import config
        cfg = self._cfg()
        cfg["cluster"]["servers"] = [["dxc.nc7j.com", 7373]]
        config._migrate(cfg)
        self.assertEqual((cfg["cluster"]["host"], cfg["cluster"]["port"]), ("dxc.nc7j.com", 7373))


if __name__ == "__main__":
    unittest.main()
