"""A fake INA219 so the host side can be developed without hardware.

Profiles are deliberately simple shapes (a fridge-style duty cycle, a
motor inrush spike, a voltage sag) with seeded noise. They exist to
exercise the parser/integrator/detector, not to model any real appliance
accurately. Everything produced here is simulated data and is labelled
as such in the CLI output.
"""

from __future__ import annotations

import math
import random

from .models import Sample
from .protocol import format_sample_line

PROFILES = ("idle", "fridge", "motor", "sag", "mixed")


def _profile_current(profile: str, t: float) -> tuple[float, float]:
    """Return (bus_voltage_v, current_a) for a profile at time ``t``."""
    if profile == "idle":
        return 12.1, 0.08
    if profile == "fridge":
        # Compressor on for 40 s, off for 20 s, small inrush at switch-on.
        phase = t % 60.0
        if phase < 1.0:
            return 11.6, 2.2
        if phase < 40.0:
            return 11.9, 0.85
        return 12.15, 0.05
    if profile == "motor":
        # Inrush spike every 30 s decaying into a steady draw.
        phase = t % 30.0
        current = 0.6 + 2.6 * math.exp(-phase / 1.5)
        voltage = 12.0 - 0.35 * math.exp(-phase / 1.5)
        return voltage, current
    if profile == "sag":
        # Healthy most of the time, supply sags for 5 s every 45 s.
        phase = t % 45.0
        if 20.0 <= phase < 25.0:
            return 10.4, 1.4
        return 12.05, 1.1
    if profile == "mixed":
        voltage, current = _profile_current("fridge", t)
        if 90.0 <= t < 95.0:
            voltage, current = 10.3, 2.9  # one nasty event
        return voltage, current
    raise ValueError(f"unknown profile {profile!r}; choose from {PROFILES}")


def simulate(
    profile: str = "fridge",
    duration_s: float = 120.0,
    sample_period_s: float = 0.5,
    seed: int = 42,
    noise_fraction: float = 0.01,
    shunt_ohms: float = 0.1,
) -> list[Sample]:
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}; choose from {PROFILES}")
    if duration_s <= 0 or sample_period_s <= 0:
        raise ValueError("duration_s and sample_period_s must be positive")
    if sample_period_s > duration_s:
        raise ValueError("sample_period_s cannot exceed duration_s")
    rng = random.Random(seed)
    samples: list[Sample] = []
    count = int(duration_s / sample_period_s) + 1
    for index in range(count):
        t = index * sample_period_s
        voltage, current = _profile_current(profile, t)
        voltage *= 1.0 + rng.uniform(-noise_fraction, noise_fraction)
        current *= 1.0 + rng.uniform(-noise_fraction, noise_fraction)
        samples.append(
            Sample(
                timestamp_s=t,
                bus_voltage_v=round(voltage, 3),
                shunt_voltage_mv=round(current * shunt_ohms * 1000.0, 2),
                current_a=round(current, 4),
                power_w=round(voltage * current, 3),
                sequence=index,
            )
        )
    return samples


def simulate_lines(**kwargs) -> list[str]:
    """Simulated samples rendered as firmware-style serial lines."""
    return [format_sample_line(sample) for sample in simulate(**kwargs)]
