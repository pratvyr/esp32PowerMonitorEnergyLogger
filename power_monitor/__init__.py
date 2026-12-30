"""Host-side tools for the ESP32 + INA219 power monitor."""

from .anomaly import AnomalyDetector, AnomalyThresholds
from .calibration import Calibration, LinearCorrection
from .config import Config
from .energy import EnergyIntegrator, EnergySummary, integrate
from .models import Anomaly, Sample
from .protocol import ProtocolError, format_sample_line, parse_line, parse_lines
from .simulator import PROFILES, simulate, simulate_lines
from .tariff import Slab, Tariff

__version__ = "0.1.0"

__all__ = [
    "Anomaly",
    "AnomalyDetector",
    "AnomalyThresholds",
    "Calibration",
    "Config",
    "EnergyIntegrator",
    "EnergySummary",
    "LinearCorrection",
    "PROFILES",
    "ProtocolError",
    "Sample",
    "Slab",
    "Tariff",
    "format_sample_line",
    "integrate",
    "parse_line",
    "parse_lines",
    "simulate",
    "simulate_lines",
]
