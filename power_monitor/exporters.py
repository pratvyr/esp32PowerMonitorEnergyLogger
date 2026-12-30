"""CSV/JSON export (and CSV re-import) for samples and summaries."""

from __future__ import annotations

import csv
import io
import json

from .models import Sample

CSV_FIELDS = [
    "timestamp_s",
    "sequence",
    "bus_voltage_v",
    "shunt_voltage_mv",
    "current_a",
    "power_w",
]


def samples_to_csv(samples) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS)
    writer.writeheader()
    for sample in samples:
        writer.writerow(
            {
                "timestamp_s": f"{sample.timestamp_s:.3f}",
                "sequence": "" if sample.sequence is None else sample.sequence,
                "bus_voltage_v": f"{sample.bus_voltage_v:.3f}",
                "shunt_voltage_mv": f"{sample.shunt_voltage_mv:.2f}",
                "current_a": f"{sample.current_a:.4f}",
                "power_w": f"{sample.power_w:.3f}",
            }
        )
    return buffer.getvalue()


def samples_from_csv(text: str) -> list[Sample]:
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None or not set(CSV_FIELDS).issubset(reader.fieldnames):
        raise ValueError(f"CSV must contain columns {CSV_FIELDS}")
    samples: list[Sample] = []
    for line_number, row in enumerate(reader, start=2):
        try:
            samples.append(
                Sample(
                    timestamp_s=float(row["timestamp_s"]),
                    bus_voltage_v=float(row["bus_voltage_v"]),
                    shunt_voltage_mv=float(row["shunt_voltage_mv"]),
                    current_a=float(row["current_a"]),
                    power_w=float(row["power_w"]),
                    sequence=int(row["sequence"]) if row["sequence"] else None,
                )
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(f"bad CSV row at line {line_number}: {row}") from exc
    return samples


def write_text(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def summary_to_json(summary: dict) -> str:
    return json.dumps(summary, indent=2) + "\n"
