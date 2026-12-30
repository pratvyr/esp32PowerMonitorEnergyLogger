"""Core data types shared by the parser, analysis code and exporters."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Sample:
    """One power reading.

    ``timestamp_s`` is seconds on whatever clock produced the sample. For
    serial logs from the firmware it is ``millis() / 1000`` (time since the
    ESP32 booted), not wall-clock time, so only differences between samples
    are meaningful.
    """

    timestamp_s: float
    bus_voltage_v: float
    shunt_voltage_mv: float
    current_a: float
    power_w: float
    sequence: int | None = None

    def __post_init__(self) -> None:
        for name in (
            "timestamp_s",
            "bus_voltage_v",
            "shunt_voltage_mv",
            "current_a",
            "power_w",
        ):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ValueError(f"{name} must be a number, got {value!r}")
            if not math.isfinite(value):
                raise ValueError(f"{name} must be finite, got {value!r}")
        if self.timestamp_s < 0:
            raise ValueError("timestamp_s cannot be negative")
        if self.sequence is not None and self.sequence < 0:
            raise ValueError("sequence cannot be negative")

    @property
    def computed_power_w(self) -> float:
        """Power implied by V x I, useful for cross-checking the sensor."""
        return self.bus_voltage_v * self.current_a

    def power_mismatch_ratio(self) -> float:
        """Relative gap between reported power and V x I (0.0 = perfect)."""
        expected = self.computed_power_w
        if expected == 0:
            return 0.0 if self.power_w == 0 else float("inf")
        return abs(self.power_w - expected) / abs(expected)


@dataclass(frozen=True)
class Anomaly:
    """A single flagged event (over-current, voltage sag, ...)."""

    kind: str
    timestamp_s: float
    severity: str  # "warning" or "critical"
    message: str
    value: float
    threshold: float
    sequence: int | None = None

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "timestamp_s": self.timestamp_s,
            "severity": self.severity,
            "message": self.message,
            "value": self.value,
            "threshold": self.threshold,
            "sequence": self.sequence,
        }
