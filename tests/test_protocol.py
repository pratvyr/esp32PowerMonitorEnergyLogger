import unittest

from power_monitor.models import Sample
from power_monitor.protocol import (
    ProtocolError,
    format_sample_line,
    parse_line,
    parse_lines,
    xor_checksum,
)


def make_line(payload):
    return f"${payload}*{xor_checksum(payload):02X}"


class TestParseLine(unittest.TestCase):
    def test_valid_line(self):
        sample = parse_line(make_line("PWR,42,21500,12.040,85.30,853.0,10270"))
        self.assertEqual(sample.sequence, 42)
        self.assertAlmostEqual(sample.timestamp_s, 21.5)
        self.assertAlmostEqual(sample.bus_voltage_v, 12.04)
        self.assertAlmostEqual(sample.current_a, 0.853)
        self.assertAlmostEqual(sample.power_w, 10.27)

    def test_comment_and_blank_lines_are_skipped(self):
        self.assertIsNone(parse_line("# boot banner"))
        self.assertIsNone(parse_line(""))
        self.assertIsNone(parse_line("   "))

    def test_bad_checksum_rejected(self):
        with self.assertRaises(ProtocolError):
            parse_line("$PWR,1,0,12.0,10.0,100.0,1200*00")

    def test_missing_checksum_rejected_by_default(self):
        with self.assertRaises(ProtocolError):
            parse_line("$PWR,1,0,12.0,10.0,100.0,1200")

    def test_missing_checksum_allowed_when_relaxed(self):
        sample = parse_line("$PWR,1,0,12.0,10.0,100.0,1200", require_checksum=False)
        self.assertEqual(sample.sequence, 1)

    def test_garbage_rejected(self):
        for bad in ("hello", "$XYZ,1,2,3*00", "$PWR,1,2*00",
                    make_line("PWR,a,b,c,d,e,f")):
            with self.assertRaises(ProtocolError, msg=bad):
                parse_line(bad)

    def test_out_of_range_values_rejected(self):
        # 40 V bus is beyond the INA219's 32 V limit.
        with self.assertRaises(ProtocolError):
            parse_line(make_line("PWR,1,0,40.0,10.0,100.0,4000"))
        # 5 A is beyond a 0.1 ohm / 320 mV shunt setup.
        with self.assertRaises(ProtocolError):
            parse_line(make_line("PWR,1,0,12.0,500.0,5000.0,60000"))

    def test_negative_current_allowed(self):
        # Current flowing backwards (charging) is legitimate data.
        sample = parse_line(make_line("PWR,1,0,12.0,-50.0,-500.0,6000"))
        self.assertAlmostEqual(sample.current_a, -0.5)

    def test_round_trip(self):
        original = Sample(3.5, 11.987, 42.10, 0.421, 5.046, sequence=7)
        parsed = parse_line(format_sample_line(original))
        self.assertEqual(parsed.sequence, 7)
        self.assertAlmostEqual(parsed.bus_voltage_v, 11.987, places=3)
        self.assertAlmostEqual(parsed.current_a, 0.421, places=3)


class TestParseLines(unittest.TestCase):
    def test_errors_collected_not_fatal(self):
        lines = [
            "# banner",
            make_line("PWR,0,0,12.0,10.0,100.0,1200"),
            "corrupted line",
            make_line("PWR,1,500,12.0,10.0,100.0,1200"),
        ]
        result = parse_lines(lines)
        self.assertEqual(len(result.samples), 2)
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.errors[0][0], 3)  # 1-based line number

    def test_dropped_sequences_counted(self):
        lines = [
            make_line("PWR,0,0,12.0,10.0,100.0,1200"),
            make_line("PWR,3,1500,12.0,10.0,100.0,1200"),  # 1 and 2 missing
        ]
        result = parse_lines(lines)
        self.assertEqual(result.dropped_sequences, 2)


if __name__ == "__main__":
    unittest.main()
