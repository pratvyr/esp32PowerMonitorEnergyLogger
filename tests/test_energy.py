import unittest

from power_monitor.energy import EnergyIntegrator, integrate
from power_monitor.models import Sample


def sample(t, power, voltage=12.0):
    return Sample(t, voltage, power / voltage * 100.0, power / voltage, power)


class TestEnergy(unittest.TestCase):
    def test_constant_power_one_hour(self):
        # 10 W for 3600 s = 10 Wh exactly.
        samples = [sample(t, 10.0) for t in range(0, 3601, 60)]
        summary = integrate(samples, max_gap_s=120)
        self.assertAlmostEqual(summary.energy_wh, 10.0, places=6)
        self.assertAlmostEqual(summary.average_power_w, 10.0)
        self.assertAlmostEqual(summary.energy_kwh, 0.01)

    def test_trapezoidal_ramp(self):
        # Linear ramp 0 -> 20 W over 100 s averages 10 W -> 1000 Ws.
        samples = [sample(0, 0.0), sample(100, 20.0)]
        summary = integrate(samples, max_gap_s=200)
        self.assertAlmostEqual(summary.energy_wh, 1000 / 3600, places=9)

    def test_gap_is_skipped_not_integrated(self):
        samples = [sample(0, 10.0), sample(1, 10.0),
                   sample(100, 10.0), sample(101, 10.0)]
        summary = integrate(samples, max_gap_s=5)
        # Only two 1-second intervals count: 20 Ws.
        self.assertAlmostEqual(summary.energy_wh, 20 / 3600, places=9)
        self.assertEqual(summary.gap_count, 1)
        self.assertAlmostEqual(summary.gap_duration_s, 99.0)

    def test_empty_and_single_sample(self):
        self.assertEqual(integrate([]).energy_wh, 0.0)
        summary = integrate([sample(5, 10.0)])
        self.assertEqual(summary.energy_wh, 0.0)
        self.assertEqual(summary.sample_count, 1)
        self.assertEqual(summary.peak_power_w, 10.0)

    def test_out_of_order_rejected(self):
        integrator = EnergyIntegrator()
        integrator.add(sample(10, 5.0))
        with self.assertRaises(ValueError):
            integrator.add(sample(9, 5.0))

    def test_peak_and_voltage_extremes(self):
        samples = [sample(0, 5.0, 12.2), sample(1, 30.0, 11.4), sample(2, 6.0, 12.0)]
        summary = integrate(samples)
        self.assertEqual(summary.peak_power_w, 30.0)
        self.assertEqual(summary.min_voltage_v, 11.4)
        self.assertEqual(summary.max_voltage_v, 12.2)

    def test_bad_max_gap_rejected(self):
        with self.assertRaises(ValueError):
            EnergyIntegrator(max_gap_s=0)


if __name__ == "__main__":
    unittest.main()
