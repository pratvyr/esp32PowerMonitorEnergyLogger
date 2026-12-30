"""Command line interface.

Examples (from the repo root)::

    python3 -m power_monitor simulate --profile fridge --duration 300 --out log.txt
    python3 -m power_monitor analyse log.txt
    python3 -m power_monitor analyse log.txt --config config.example.json --json
    python3 -m power_monitor export log.txt --csv samples.csv

``analyse`` also accepts a CSV previously written by ``export``.
"""

from __future__ import annotations

import argparse
import json
import sys

from .anomaly import AnomalyDetector
from .config import Config
from .energy import integrate
from .exporters import samples_from_csv, samples_to_csv, write_text
from .protocol import parse_lines
from .simulator import PROFILES, simulate_lines


def build_report(samples, config: Config, *, source: str, parse_errors=None,
                 dropped_sequences: int = 0) -> dict:
    calibrated = config.calibration.apply_all(samples)
    summary = integrate(calibrated, max_gap_s=config.max_gap_s)
    anomalies = AnomalyDetector(config.thresholds).check_all(calibrated)
    cost = config.tariff.cost(summary.energy_kwh, include_fixed=False)
    report = {
        "source": source,
        "energy": summary.to_dict(),
        "cost_for_observed_energy": {
            "currency": config.tariff.currency,
            **cost.to_dict(),
        },
        "anomalies": [event.to_dict() for event in anomalies],
        "dropped_sequences": dropped_sequences,
        "parse_errors": [
            {"line": line, "error": message} for line, message in (parse_errors or [])
        ],
    }
    if summary.duration_s > 0:
        observed_days = summary.duration_s / 86400.0
        monthly = config.tariff.projected_monthly_cost(summary.energy_kwh, observed_days)
        report["projected_monthly"] = {
            "currency": config.tariff.currency,
            "note": "observed load scaled to 30 days; rough estimate only",
            **monthly.to_dict(),
        }
    return report


def _load_samples(path: str, config: Config):
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if path.lower().endswith(".csv"):
        return samples_from_csv(text), [], 0
    result = parse_lines(
        text.splitlines(), require_checksum=config.require_checksum
    )
    return result.samples, result.errors, result.dropped_sequences


def _print_human(report: dict) -> None:
    energy = report["energy"]
    print(f"source: {report['source']}")
    print(f"samples: {energy['sample_count']}  duration: {energy['duration_s']:.1f} s")
    print(f"energy: {energy['energy_wh']:.3f} Wh ({energy['energy_kwh']:.6f} kWh)")
    print(f"average power: {energy['average_power_w']:.2f} W  "
          f"peak: {energy['peak_power_w']:.2f} W / {energy['peak_current_a']:.3f} A")
    if energy["min_voltage_v"] is not None:
        print(f"bus voltage: {energy['min_voltage_v']:.2f} - "
              f"{energy['max_voltage_v']:.2f} V")
    if energy["gap_count"]:
        print(f"gaps skipped: {energy['gap_count']} "
              f"({energy['gap_duration_s']:.1f} s not integrated)")
    cost = report["cost_for_observed_energy"]
    print(f"cost of observed energy: {cost['total']:.2f} {cost['currency']} "
          f"(energy charge only, no fixed charge)")
    if "projected_monthly" in report:
        monthly = report["projected_monthly"]
        print(f"projected monthly: {monthly['energy_kwh']:.2f} kWh, "
              f"{monthly['total']:.2f} {monthly['currency']} (rough estimate)")
    if report["dropped_sequences"]:
        print(f"dropped sequence numbers: {report['dropped_sequences']}")
    if report["parse_errors"]:
        print(f"parse errors: {len(report['parse_errors'])} "
              f"(first: line {report['parse_errors'][0]['line']}: "
              f"{report['parse_errors'][0]['error']})")
    anomalies = report["anomalies"]
    print(f"anomalies: {len(anomalies)}")
    for event in anomalies:
        print(f"  [{event['severity']}] t={event['timestamp_s']:.1f}s "
              f"{event['kind']}: {event['message']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="power_monitor", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sim = sub.add_parser("simulate", help="write a simulated serial log")
    sim.add_argument("--profile", choices=PROFILES, default="fridge")
    sim.add_argument("--duration", type=float, default=120.0, help="seconds")
    sim.add_argument("--period", type=float, default=0.5, help="sample period, s")
    sim.add_argument("--seed", type=int, default=42)
    sim.add_argument("--out", help="output file (default: stdout)")

    for name, help_text in (("analyse", "analyse a serial log or CSV"),
                            ("export", "convert a serial log to CSV")):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("input")
        cmd.add_argument("--config", help="JSON config file")
        if name == "analyse":
            cmd.add_argument("--json", action="store_true", help="JSON output")
        else:
            cmd.add_argument("--csv", required=True, help="output CSV path")

    args = parser.parse_args(argv)

    try:
        if args.command == "simulate":
            lines = simulate_lines(
                profile=args.profile, duration_s=args.duration,
                sample_period_s=args.period, seed=args.seed,
            )
            header = (f"# simulated log profile={args.profile} seed={args.seed} "
                      f"(not real hardware data)")
            text = "\n".join([header, *lines]) + "\n"
            if args.out:
                write_text(args.out, text)
                print(f"wrote {len(lines)} simulated samples to {args.out}")
            else:
                sys.stdout.write(text)
            return 0

        config = Config.from_file(args.config) if args.config else Config()
        samples, errors, dropped = _load_samples(args.input, config)
        if not samples:
            print(f"error: no valid samples found in {args.input}", file=sys.stderr)
            for line, message in errors[:5]:
                print(f"  line {line}: {message}", file=sys.stderr)
            return 1

        if args.command == "export":
            write_text(args.csv, samples_to_csv(config.calibration.apply_all(samples)))
            print(f"wrote {len(samples)} samples to {args.csv}")
            return 0

        report = build_report(samples, config, source=args.input,
                              parse_errors=errors, dropped_sequences=dropped)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            _print_human(report)
        return 0
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
