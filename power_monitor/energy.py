"""Energy integration over a stream of power samples.

Power is integrated with the trapezoidal rule: between two samples the
load is assumed to ramp linearly, which is a better guess than holding
the first value flat (rectangle rule) when a motor is spinning up.

If the gap between samples is longer than ``max_gap_s`` the interval is
skipped entirely. Integrating across a 10-minute serial dropout would
invent energy that may never have been consumed; I would rather report
"unknown" via the gap counter and under-count slightly.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import Sample


@dataclass
class EnergySummary:
    sample_count: int
    duration_s: float
    energy_wh: float
    average_power_w: float
    peak_power_w: float
    peak_current_a: float
    min_voltage_v: float | None
    max_voltage_v: float | None
    gap_count: int
    gap_duration_s: float

    @property
    def energy_kwh(self) -> float:
        return self.energy_wh / 1000.0

    def to_dict(self) -> dict:
        return {
            "sample_count": self.sample_count,
            "duration_s": round(self.duration_s, 3),
            "energy_wh": round(self.energy_wh, 6),
            "energy_kwh": round(self.energy_kwh, 9),
            "average_power_w": round(self.average_power_w, 4),
            "peak_power_w": round(self.peak_power_w, 4),
            "peak_current_a": round(self.peak_current_a, 4),
            "min_voltage_v": self.min_voltage_v,
            "max_voltage_v": self.max_voltage_v,
            "gap_count": self.gap_count,
            "gap_duration_s": round(self.gap_duration_s, 3),
        }


class EnergyIntegrator:
    def __init__(self, max_gap_s: float = 5.0) -> None:
        if max_gap_s <= 0:
            raise ValueError("max_gap_s must be positive")
        self.max_gap_s = max_gap_s
        self._previous: Sample | None = None
        self._first_timestamp: float | None = None
        self._last_timestamp: float | None = None
        self._energy_ws = 0.0  # watt-seconds; convert at the end
        self._integrated_s = 0.0
        self._sample_count = 0
        self._peak_power_w = 0.0
        self._peak_current_a = 0.0
        self._min_voltage_v: float | None = None
        self._max_voltage_v: float | None = None
        self._gap_count = 0
        self._gap_duration_s = 0.0

    def add(self, sample: Sample) -> None:
        if self._previous is not None and sample.timestamp_s < self._previous.timestamp_s:
            raise ValueError(
                "samples must arrive in timestamp order "
                f"({sample.timestamp_s} after {self._previous.timestamp_s})"
            )
        if self._first_timestamp is None:
            self._first_timestamp = sample.timestamp_s
        self._last_timestamp = sample.timestamp_s
        self._sample_count += 1
        self._peak_power_w = max(self._peak_power_w, sample.power_w)
        self._peak_current_a = max(self._peak_current_a, abs(sample.current_a))
        voltage = sample.bus_voltage_v
        self._min_voltage_v = voltage if self._min_voltage_v is None else min(self._min_voltage_v, voltage)
        self._max_voltage_v = voltage if self._max_voltage_v is None else max(self._max_voltage_v, voltage)

        if self._previous is not None:
            dt = sample.timestamp_s - self._previous.timestamp_s
            if dt == 0:
                pass  # duplicate timestamp: no time passed, no energy
            elif dt > self.max_gap_s:
                self._gap_count += 1
                self._gap_duration_s += dt
            else:
                average_power = 0.5 * (self._previous.power_w + sample.power_w)
                self._energy_ws += average_power * dt
                self._integrated_s += dt
        self._previous = sample

    def add_all(self, samples) -> None:
        for sample in samples:
            self.add(sample)

    def summary(self) -> EnergySummary:
        if self._sample_count == 0:
            return EnergySummary(0, 0.0, 0.0, 0.0, 0.0, 0.0, None, None, 0, 0.0)
        duration = (self._last_timestamp or 0.0) - (self._first_timestamp or 0.0)
        average = self._energy_ws / self._integrated_s if self._integrated_s else 0.0
        return EnergySummary(
            sample_count=self._sample_count,
            duration_s=duration,
            energy_wh=self._energy_ws / 3600.0,
            average_power_w=average,
            peak_power_w=self._peak_power_w,
            peak_current_a=self._peak_current_a,
            min_voltage_v=self._min_voltage_v,
            max_voltage_v=self._max_voltage_v,
            gap_count=self._gap_count,
            gap_duration_s=self._gap_duration_s,
        )


def integrate(samples, max_gap_s: float = 5.0) -> EnergySummary:
    integrator = EnergyIntegrator(max_gap_s=max_gap_s)
    integrator.add_all(samples)
    return integrator.summary()
