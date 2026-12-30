import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from power_monitor.calibration import Calibration, LinearCorrection
from power_monitor.cli import main
from power_monitor.config import Config
from power_monitor.exporters import samples_from_csv, samples_to_csv
from power_monitor.models import Sample
from power_monitor.protocol import parse_lines
from power_monitor.simulator import simulate, simulate_lines


class TestSimulator(unittest.TestCase):
    def test_deterministic_with_seed(self):
        self.assertEqual(simulate("fridge", 60, seed=7),
                         simulate("fridge", 60, seed=7))

    def test_sample_count_and_spacing(self):
        samples = simulate("idle", duration_s=10, sample_period_s=0.5)
        self.assertEqual(len(samples), 21)
        self.assertAlmostEqual(samples[-1].timestamp_s, 10.0)

    def test_simulated_lines_parse_cleanly(self):
        result = parse_lines(simulate_lines(profile="mixed", duration_s=180))
        self.assertEqual(result.errors, [])
        self.assertEqual(result.dropped_sequences, 0)
        self.assertGreater(len(result.samples), 300)

    def test_unknown_profile_rejected(self):
        with self.assertRaises(ValueError):
            simulate("toaster")


class TestCalibrationAndExport(unittest.TestCase):
    def test_two_point_fit(self):
        corr = LinearCorrection.from_two_points(0.102, 0.100, 1.94, 1.90)
        self.assertAlmostEqual(corr.apply(0.102), 0.100, places=9)
        self.assertAlmostEqual(corr.apply(1.94), 1.90, places=9)
        with self.assertRaises(ValueError):
            LinearCorrection.from_two_points(1.0, 1.0, 1.0, 2.0)

    def test_calibration_recomputes_power(self):
        calibration = Calibration(current=LinearCorrection(gain=0.5))
        corrected = calibration.apply(Sample(0, 12.0, 100.0, 1.0, 12.0))
        self.assertAlmostEqual(corrected.current_a, 0.5)
        self.assertAlmostEqual(corrected.power_w, 6.0)

    def test_csv_round_trip(self):
        samples = simulate("idle", duration_s=5)
        restored = samples_from_csv(samples_to_csv(samples))
        self.assertEqual(len(restored), len(samples))
        self.assertAlmostEqual(restored[0].current_a, samples[0].current_a, places=4)

    def test_bad_csv_rejected(self):
        with self.assertRaises(ValueError):
            samples_from_csv("a,b,c\n1,2,3\n")


class TestConfigAndCli(unittest.TestCase):
    def test_example_config_loads(self):
        path = os.path.join(os.path.dirname(__file__), "..", "config.example.json")
        config = Config.from_file(os.path.normpath(path))
        self.assertEqual(config.tariff.currency, "INR")
        self.assertTrue(config.require_checksum)

    def test_unknown_config_key_rejected(self):
        with self.assertRaises(ValueError):
            Config.from_dict({"surprise": True})

    def test_cli_simulate_then_analyse_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "log.txt")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["simulate", "--profile", "sag",
                                       "--duration", "120", "--out", log]), 0)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["analyse", log, "--json"]), 0)
            report = json.loads(out.getvalue())
            self.assertGreater(report["energy"]["energy_wh"], 0)
            kinds = {event["kind"] for event in report["anomalies"]}
            self.assertIn("voltage_sag", kinds)

    def test_cli_analyse_missing_file(self):
        self.assertEqual(main(["analyse", "/nonexistent/log.txt"]), 1)

    def test_cli_export_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "log.txt")
            csv_path = os.path.join(tmp, "samples.csv")
            with redirect_stdout(io.StringIO()):
                main(["simulate", "--duration", "10", "--out", log])
                self.assertEqual(main(["export", log, "--csv", csv_path]), 0)
                # CSV can be fed back into analyse.
                self.assertEqual(main(["analyse", csv_path]), 0)
            self.assertTrue(os.path.getsize(csv_path) > 0)


if __name__ == "__main__":
    unittest.main()
