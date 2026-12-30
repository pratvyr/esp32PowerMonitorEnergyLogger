"""Two-point (gain + offset) calibration for voltage and current.

Cheap INA219 breakout boards are usually a few percent off because the
shunt resistor tolerance alone can be 1%. The fix I trust is boring:
measure the same load with a multimeter at two operating points, fit a
straight line, and apply ``corrected = gain * raw + offset`` on the host.
That keeps the firmware simple and lets me recalibrate without reflashing.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .models import Sample


@dataclass(frozen=True)
class LinearCorrection:
    gain: float = 1.0
    offset: float = 0.0

    def apply(self, value: float) -> float:
        return self.gain * value + self.offset

    @classmethod
    def from_two_points(
        cls, raw_low: float, true_low: float, raw_high: float, true_high: float
    ) -> "LinearCorrection":
        if raw_high == raw_low:
            raise ValueError("calibration points must have different raw values")
        gain = (true_high - true_low) / (raw_high - raw_low)
        offset = true_low - gain * raw_low
        return cls(gain=gain, offset=offset)

    @classmethod
    def from_dict(cls, data: dict | None) -> "LinearCorrection":
        if not data:
            return cls()
        return cls(gain=float(data.get("gain", 1.0)), offset=float(data.get("offset", 0.0)))

    def to_dict(self) -> dict:
        return {"gain": self.gain, "offset": self.offset}


@dataclass(frozen=True)
class Calibration:
    voltage: LinearCorrection = LinearCorrection()
    current: LinearCorrection = LinearCorrection()

    def apply(self, sample: Sample) -> Sample:
        voltage = self.voltage.apply(sample.bus_voltage_v)
        current = self.current.apply(sample.current_a)
        # Recompute power from corrected V and I rather than scaling the
        # reported power, so the three numbers stay consistent.
        return replace(
            sample,
            bus_voltage_v=voltage,
            current_a=current,
            power_w=voltage * current,
        )

    def apply_all(self, samples) -> list[Sample]:
        return [self.apply(sample) for sample in samples]

    @classmethod
    def from_dict(cls, data: dict | None) -> "Calibration":
        if not data:
            return cls()
        return cls(
            voltage=LinearCorrection.from_dict(data.get("voltage")),
            current=LinearCorrection.from_dict(data.get("current")),
        )

    def to_dict(self) -> dict:
        return {"voltage": self.voltage.to_dict(), "current": self.current.to_dict()}
