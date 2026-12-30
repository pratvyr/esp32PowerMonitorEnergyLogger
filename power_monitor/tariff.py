"""Slab (tiered) electricity tariff calculator.

Most Indian domestic tariffs charge per-unit rates that rise with total
monthly consumption: the first block of kWh is cheap, later blocks cost
more. This module models that as a list of slabs plus an optional fixed
monthly charge and a tax percentage.

The default slabs in ``config.example.json`` are illustrative round
numbers, not a claim about any real DISCOM's current tariff. Put your
own bill's numbers in the config before trusting the rupee figure.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Slab:
    up_to_kwh: float | None  # None means "everything above the last slab"
    rate_per_kwh: float

    def __post_init__(self) -> None:
        if self.up_to_kwh is not None and self.up_to_kwh <= 0:
            raise ValueError("slab up_to_kwh must be positive or null")
        if self.rate_per_kwh < 0:
            raise ValueError("slab rate_per_kwh cannot be negative")


@dataclass
class CostBreakdown:
    energy_kwh: float
    energy_charge: float
    fixed_charge: float
    tax_percent: float
    tax_amount: float
    total: float
    slab_lines: list[dict]

    def to_dict(self) -> dict:
        return {
            "energy_kwh": round(self.energy_kwh, 6),
            "energy_charge": round(self.energy_charge, 2),
            "fixed_charge": round(self.fixed_charge, 2),
            "tax_percent": self.tax_percent,
            "tax_amount": round(self.tax_amount, 2),
            "total": round(self.total, 2),
            "slabs": self.slab_lines,
        }


class Tariff:
    def __init__(
        self,
        slabs: list[Slab],
        fixed_charge: float = 0.0,
        tax_percent: float = 0.0,
        currency: str = "INR",
    ) -> None:
        if not slabs:
            raise ValueError("tariff needs at least one slab")
        limits = [s.up_to_kwh for s in slabs if s.up_to_kwh is not None]
        if limits != sorted(limits) or len(set(limits)) != len(limits):
            raise ValueError("slab limits must be strictly increasing")
        if any(s.up_to_kwh is None for s in slabs[:-1]):
            raise ValueError("only the last slab may be open-ended (up_to_kwh null)")
        if fixed_charge < 0 or tax_percent < 0:
            raise ValueError("fixed_charge and tax_percent cannot be negative")
        self.slabs = slabs
        self.fixed_charge = fixed_charge
        self.tax_percent = tax_percent
        self.currency = currency

    def cost(self, energy_kwh: float, *, include_fixed: bool = True) -> CostBreakdown:
        if not math.isfinite(energy_kwh) or energy_kwh < 0:
            raise ValueError("energy_kwh must be a non-negative number")
        remaining = energy_kwh
        previous_limit = 0.0
        energy_charge = 0.0
        lines: list[dict] = []
        for slab in self.slabs:
            if remaining <= 0:
                break
            if slab.up_to_kwh is None:
                units = remaining
            else:
                units = min(remaining, slab.up_to_kwh - previous_limit)
                previous_limit = slab.up_to_kwh
            if units <= 0:
                continue
            amount = units * slab.rate_per_kwh
            energy_charge += amount
            lines.append(
                {
                    "up_to_kwh": slab.up_to_kwh,
                    "units_kwh": round(units, 6),
                    "rate_per_kwh": slab.rate_per_kwh,
                    "amount": round(amount, 2),
                }
            )
            remaining -= units
        if remaining > 1e-9:
            raise ValueError(
                "energy exceeds the last slab; add an open-ended final slab"
            )
        fixed = self.fixed_charge if include_fixed else 0.0
        subtotal = energy_charge + fixed
        tax = subtotal * self.tax_percent / 100.0
        return CostBreakdown(
            energy_kwh=energy_kwh,
            energy_charge=energy_charge,
            fixed_charge=fixed,
            tax_percent=self.tax_percent,
            tax_amount=tax,
            total=subtotal + tax,
            slab_lines=lines,
        )

    def projected_monthly_cost(
        self, energy_kwh: float, observed_days: float
    ) -> CostBreakdown:
        """Scale a short observation up to a 30-day month, then price it."""
        if observed_days <= 0:
            raise ValueError("observed_days must be positive")
        return self.cost(energy_kwh * 30.0 / observed_days)

    @classmethod
    def from_dict(cls, data: dict) -> "Tariff":
        slabs = [
            Slab(
                up_to_kwh=(None if s.get("up_to_kwh") is None else float(s["up_to_kwh"])),
                rate_per_kwh=float(s["rate_per_kwh"]),
            )
            for s in data["slabs"]
        ]
        return cls(
            slabs=slabs,
            fixed_charge=float(data.get("fixed_charge", 0.0)),
            tax_percent=float(data.get("tax_percent", 0.0)),
            currency=str(data.get("currency", "INR")),
        )
