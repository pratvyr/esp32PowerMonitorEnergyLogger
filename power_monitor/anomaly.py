"""Anomaly detection: over-current, voltage sag, stuck sensor, dropouts.

The detector is edge-triggered: a load sitting above the current limit
for a minute produces one event when it crosses, not 120 identical
warnings. It re-arms once the reading comes back inside the limit.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import Anomaly, Sample


@dataclass
class AnomalyThresholds:
    max_current_a: float = 2.5
    critical_current_a: float = 3.0
    max_power_w: float = 60.0
    min_voltage_v: float = 10.8   # sag threshold for a nominal 12 V rail
    critical_voltage_v: float = 10.0
    max_voltage_v: float = 13.5
    stuck_sample_count: int = 20  # identical current readings in a row
    dropout_gap_s: float = 5.0

    def __post_init__(self) -> None:
        if self.critical_current_a < self.max_current_a:
            raise ValueError("critical_current_a must be >= max_current_a")
        if self.critical_voltage_v > self.min_voltage_v:
            raise ValueError("critical_voltage_v must be <= min_voltage_v")
        if self.stuck_sample_count < 2:
            raise ValueError("stuck_sample_count must be at least 2")

    @classmethod
    def from_dict(cls, data: dict | None) -> "AnomalyThresholds":
        if not data:
            return cls()
        known = {f for f in cls.__dataclass_fields__}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown anomaly threshold keys: {sorted(unknown)}")
        return cls(**data)


class AnomalyDetector:
    def __init__(self, thresholds: AnomalyThresholds | None = None) -> None:
        self.thresholds = thresholds or AnomalyThresholds()
        self._active: set[str] = set()
        self._previous: Sample | None = None
        self._same_current_run = 0
        self._stuck_reported = False

    def _edge(self, kind: str, condition: bool) -> bool:
        """True only on the sample where ``condition`` first becomes true."""
        if condition and kind not in self._active:
            self._active.add(kind)
            return True
        if not condition:
            self._active.discard(kind)
        return False

    def check(self, sample: Sample) -> list[Anomaly]:
        t = self.thresholds
        events: list[Anomaly] = []

        def add(kind, severity, message, value, threshold):
            events.append(
                Anomaly(kind, sample.timestamp_s, severity, message, value,
                        threshold, sample.sequence)
            )

        current = abs(sample.current_a)
        if self._edge("over_current", current > t.max_current_a):
            severity = "critical" if current > t.critical_current_a else "warning"
            add("over_current", severity,
                f"current {current:.3f} A exceeds limit {t.max_current_a} A",
                current, t.max_current_a)
        if self._edge("over_power", sample.power_w > t.max_power_w):
            add("over_power", "warning",
                f"power {sample.power_w:.2f} W exceeds limit {t.max_power_w} W",
                sample.power_w, t.max_power_w)
        if self._edge("voltage_sag", sample.bus_voltage_v < t.min_voltage_v):
            severity = (
                "critical" if sample.bus_voltage_v < t.critical_voltage_v else "warning"
            )
            add("voltage_sag", severity,
                f"bus voltage sagged to {sample.bus_voltage_v:.2f} V "
                f"(limit {t.min_voltage_v} V)",
                sample.bus_voltage_v, t.min_voltage_v)
        if self._edge("over_voltage", sample.bus_voltage_v > t.max_voltage_v):
            add("over_voltage", "warning",
                f"bus voltage {sample.bus_voltage_v:.2f} V above limit "
                f"{t.max_voltage_v} V",
                sample.bus_voltage_v, t.max_voltage_v)

        # Stuck sensor: bit-identical current for many samples in a row
        # usually means the I2C reads are failing and returning stale data.
        if self._previous is not None and sample.current_a == self._previous.current_a:
            self._same_current_run += 1
        else:
            self._same_current_run = 1
            self._stuck_reported = False
        if self._same_current_run >= t.stuck_sample_count and not self._stuck_reported:
            self._stuck_reported = True
            add("stuck_sensor", "warning",
                f"current unchanged at {sample.current_a:.4f} A for "
                f"{self._same_current_run} samples",
                float(self._same_current_run), float(t.stuck_sample_count))

        if self._previous is not None:
            gap = sample.timestamp_s - self._previous.timestamp_s
            if gap > t.dropout_gap_s:
                add("dropout", "warning",
                    f"no samples for {gap:.1f} s", gap, t.dropout_gap_s)

        self._previous = sample
        return events

    def check_all(self, samples) -> list[Anomaly]:
        events: list[Anomaly] = []
        for sample in samples:
            events.extend(self.check(sample))
        return events
