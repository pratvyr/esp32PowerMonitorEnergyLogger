"""Parser for the serial line protocol spoken by the firmware.

One sample per line, for example::

    $PWR,42,21500,12.04,85.30,0.853,10270*5A

Fields: sequence, device millis, bus voltage (V), shunt voltage (mV),
current (mA), power (mW). The two hex digits after ``*`` are the XOR of
every character between ``$`` and ``*`` (exclusive), the same style of
checksum NMEA sentences use. It catches most single-character corruption
on a noisy serial link; it is not error correction.

Blank lines and lines starting with ``#`` are treated as comments so the
firmware can print a boot banner without breaking the parser.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import Sample

# Sanity bounds for an INA219 on a 0.1 ohm shunt. Readings outside these
# are almost certainly a wiring fault or a corrupted line, not real data.
MAX_BUS_VOLTAGE_V = 32.0
MAX_SHUNT_VOLTAGE_MV = 320.0
MAX_CURRENT_MA = 3400.0
MAX_POWER_MW = 110_000.0


class ProtocolError(ValueError):
    """Raised when a line cannot be trusted as a power sample."""


def xor_checksum(payload: str) -> int:
    value = 0
    for char in payload:
        value ^= ord(char)
    return value


def format_sample_line(sample: Sample) -> str:
    """Render a sample back into wire format (used by the simulator)."""
    sequence = sample.sequence if sample.sequence is not None else 0
    payload = (
        f"PWR,{sequence},{int(round(sample.timestamp_s * 1000))},"
        f"{sample.bus_voltage_v:.3f},{sample.shunt_voltage_mv:.2f},"
        f"{sample.current_a * 1000:.1f},{sample.power_w * 1000:.0f}"
    )
    return f"${payload}*{xor_checksum(payload):02X}"


def parse_line(line: str, *, require_checksum: bool = True) -> Sample | None:
    """Parse one line. Returns ``None`` for comments/blank lines."""
    text = line.strip()
    if not text or text.startswith("#"):
        return None
    if not text.startswith("$"):
        raise ProtocolError(f"line does not start with '$': {text!r}")

    body = text[1:]
    if "*" in body:
        payload, _, checksum_text = body.rpartition("*")
        try:
            expected = int(checksum_text, 16)
        except ValueError:
            raise ProtocolError(f"bad checksum field: {checksum_text!r}") from None
        actual = xor_checksum(payload)
        if actual != expected:
            raise ProtocolError(
                f"checksum mismatch: computed {actual:02X}, line says {expected:02X}"
            )
    elif require_checksum:
        raise ProtocolError("missing '*XX' checksum")
    else:
        payload = body

    fields = payload.split(",")
    if len(fields) != 7 or fields[0] != "PWR":
        raise ProtocolError(f"expected $PWR with 6 fields, got: {text!r}")

    try:
        sequence = int(fields[1])
        millis = int(fields[2])
        bus_v = float(fields[3])
        shunt_mv = float(fields[4])
        current_ma = float(fields[5])
        power_mw = float(fields[6])
    except ValueError:
        raise ProtocolError(f"non-numeric field in line: {text!r}") from None

    if sequence < 0 or millis < 0:
        raise ProtocolError("sequence and millis must be non-negative")
    if not (0.0 <= bus_v <= MAX_BUS_VOLTAGE_V):
        raise ProtocolError(f"bus voltage out of range: {bus_v} V")
    if abs(shunt_mv) > MAX_SHUNT_VOLTAGE_MV:
        raise ProtocolError(f"shunt voltage out of range: {shunt_mv} mV")
    if abs(current_ma) > MAX_CURRENT_MA:
        raise ProtocolError(f"current out of range: {current_ma} mA")
    if not (0.0 <= power_mw <= MAX_POWER_MW):
        raise ProtocolError(f"power out of range: {power_mw} mW")

    return Sample(
        timestamp_s=millis / 1000.0,
        bus_voltage_v=bus_v,
        shunt_voltage_mv=shunt_mv,
        current_a=current_ma / 1000.0,
        power_w=power_mw / 1000.0,
        sequence=sequence,
    )


@dataclass
class ParseResult:
    samples: list[Sample] = field(default_factory=list)
    errors: list[tuple[int, str]] = field(default_factory=list)  # (line no, msg)
    dropped_sequences: int = 0


def parse_lines(lines, *, require_checksum: bool = True) -> ParseResult:
    """Parse many lines, collecting errors instead of dying on the first."""
    result = ParseResult()
    previous_sequence: int | None = None
    for line_number, line in enumerate(lines, start=1):
        try:
            sample = parse_line(line, require_checksum=require_checksum)
        except ProtocolError as exc:
            result.errors.append((line_number, str(exc)))
            continue
        if sample is None:
            continue
        if previous_sequence is not None and sample.sequence is not None:
            gap = sample.sequence - previous_sequence - 1
            if gap > 0:
                result.dropped_sequences += gap
        previous_sequence = sample.sequence
        result.samples.append(sample)
    return result
