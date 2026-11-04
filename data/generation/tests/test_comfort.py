"""Run from data/generation:  python -m unittest discover -s tests"""

import unittest

from comfort import clothing_clo, comfort_score, pmv, ppd


class ComfortTest(unittest.TestCase):
    def test_pmv_matches_iso_7730_table_d1(self):
        # ISO 7730 Annex D, Table D.1, rows 1 and 2.
        cool = pmv(22.0, 60.0, 0.5, air_speed_m_s=0.1, metabolic_rate_met=1.2)
        warm = pmv(27.0, 60.0, 0.5, air_speed_m_s=0.1, metabolic_rate_met=1.2)
        self.assertAlmostEqual(cool, -0.75, delta=0.05)
        self.assertAlmostEqual(warm, 0.77, delta=0.05)
        self.assertAlmostEqual(ppd(cool), 17.0, delta=1.0)

    def test_ppd_is_five_percent_at_neutral(self):
        self.assertAlmostEqual(ppd(0.0), 5.0)

    def test_clothing_model_is_continuous_and_bounded(self):
        self.assertEqual(clothing_clo(-10.0), 1.0)
        self.assertEqual(clothing_clo(30.0), 0.46)
        for edge in (-5.0, 5.0, 26.0):
            self.assertAlmostEqual(clothing_clo(edge - 1e-9), clothing_clo(edge), delta=0.01)

    def test_score_is_high_when_comfortable_and_zero_when_air_is_bad(self):
        good = dict(outdoor_temperature_c=2.0, temperature_c=24.0,
                    relative_humidity_pct=40.0, co2_ppm=600.0, pm25_ugm3=10.0)
        self.assertGreater(comfort_score(**good), 90.0)
        self.assertEqual(comfort_score(**{**good, "co2_ppm": 2000.0}), 0.0)
        self.assertEqual(comfort_score(**{**good, "pm25_ugm3": 75.0}), 0.0)

    def test_score_falls_when_too_warm_or_too_cold(self):
        base = dict(outdoor_temperature_c=2.0, relative_humidity_pct=40.0,
                    co2_ppm=600.0, pm25_ugm3=10.0)
        ideal = comfort_score(temperature_c=24.0, **base)
        self.assertLess(comfort_score(temperature_c=19.0, **base), ideal)
        self.assertLess(comfort_score(temperature_c=29.0, **base), ideal)



if __name__ == "__main__":
    unittest.main()
