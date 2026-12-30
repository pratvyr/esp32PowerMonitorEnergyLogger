import unittest

from power_monitor.anomaly import AnomalyDetector, AnomalyThresholds
from power_monitor.models import Sample


def sample(t, voltage=12.0, current=0.5, seq=None):
    return Sample(t, voltage, current * 100.0, current, voltage * current,
                  sequence=seq)


class TestAnomalyDetector(unittest.TestCase):
    def setUp(self):
        self.detector = AnomalyDetector(AnomalyThresholds(
            max_current_a=2.5, critical_current_a=3.0,
            min_voltage_v=10.8, critical_voltage_v=10.0,
            max_power_w=60.0, stuck_sample_count=5, dropout_gap_s=5.0,
        ))

    def test_healthy_samples_no_events(self):
        events = self.detector.check_all(
            [sample(t, current=0.5 + t * 0.01) for t in range(10)])
        self.assertEqual(events, [])

    def test_over_current_edge_triggered(self):
        events = self.detector.check_all([
            sample(0, current=1.0),
            sample(1, current=2.8),   # crosses -> one warning
            sample(2, current=2.9),   # still over -> no repeat
            sample(3, current=1.0),   # back inside -> re-arm
            sample(4, current=3.2),   # crosses again, critical this time
        ])
        over = [e for e in events if e.kind == "over_current"]
        self.assertEqual(len(over), 2)
        self.assertEqual(over[0].severity, "warning")
        self.assertEqual(over[1].severity, "critical")

    def test_voltage_sag_and_critical(self):
        events = self.detector.check_all([
            sample(0, voltage=12.0),
            sample(1, voltage=10.5),  # sag warning
            sample(2, voltage=12.0),
            sample(3, voltage=9.8),   # critical sag
        ])
        sags = [e for e in events if e.kind == "voltage_sag"]
        self.assertEqual([e.severity for e in sags], ["warning", "critical"])

    def test_over_voltage(self):
        events = self.detector.check(sample(0, voltage=14.0))
        self.assertIn("over_voltage", [e.kind for e in events])

    def test_stuck_sensor(self):
        events = self.detector.check_all(
            [sample(t, current=0.5) for t in range(8)])
        stuck = [e for e in events if e.kind == "stuck_sensor"]
        self.assertEqual(len(stuck), 1)  # reported once, not per sample

    def test_dropout_gap(self):
        events = self.detector.check_all([sample(0), sample(30)])
        self.assertIn("dropout", [e.kind for e in events])

    def test_invalid_thresholds_rejected(self):
        with self.assertRaises(ValueError):
            AnomalyThresholds(max_current_a=3.0, critical_current_a=2.0)
        with self.assertRaises(ValueError):
            AnomalyThresholds.from_dict({"nonsense_key": 1})


if __name__ == "__main__":
    unittest.main()
