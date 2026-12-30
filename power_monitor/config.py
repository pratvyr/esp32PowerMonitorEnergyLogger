"""JSON configuration: calibration, thresholds, tariff, integration."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from .anomaly import AnomalyThresholds
from .calibration import Calibration
from .tariff import Slab, Tariff

# Illustrative slabs only (round numbers). Replace with your own bill's.
DEFAULT_TARIFF = Tariff(
    slabs=[
        Slab(up_to_kwh=100, rate_per_kwh=3.0),
        Slab(up_to_kwh=200, rate_per_kwh=4.5),
        Slab(up_to_kwh=400, rate_per_kwh=6.5),
        Slab(up_to_kwh=None, rate_per_kwh=8.0),
    ],
    fixed_charge=50.0,
    tax_percent=5.0,
    currency="INR",
)


@dataclass
class Config:
    calibration: Calibration = field(default_factory=Calibration)
    thresholds: AnomalyThresholds = field(default_factory=AnomalyThresholds)
    tariff: Tariff = field(default_factory=lambda: DEFAULT_TARIFF)
    max_gap_s: float = 5.0
    require_checksum: bool = True

    def __post_init__(self) -> None:
        if self.max_gap_s <= 0:
            raise ValueError("max_gap_s must be positive")

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        known = {"calibration", "thresholds", "tariff", "max_gap_s", "require_checksum"}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown config keys: {sorted(unknown)}")
        return cls(
            calibration=Calibration.from_dict(data.get("calibration")),
            thresholds=AnomalyThresholds.from_dict(data.get("thresholds")),
            tariff=Tariff.from_dict(data["tariff"]) if "tariff" in data else DEFAULT_TARIFF,
            max_gap_s=float(data.get("max_gap_s", 5.0)),
            require_checksum=bool(data.get("require_checksum", True)),
        )

    @classmethod
    def from_file(cls, path: str) -> "Config":
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("config file must contain a JSON object")
        return cls.from_dict(data)
