# Report — ESP32 Power Monitor / Energy Logger

**Date:** 2026-12-30
**Author:** Prat (2nd-year BTech ECE, DTU)

## What I built

A two-part DC power monitor:

1. **Firmware** (`firmware/esp32_power_monitor/esp32_power_monitor.ino`) —
   an Arduino sketch for ESP32 that reads an INA219 current/power sensor
   over I2C (GPIO21/22, address 0x40) by talking to its registers
   directly, no external library. Every 500 ms it prints one
   XOR-checksummed line on USB serial:
   `$PWR,<seq>,<millis>,<bus_V>,<shunt_mV>,<current_mA>,<power_mW>*<XX>`.
   Calibration follows the datasheet formulas for a 0.1 Ω shunt with a
   0.1 mA current LSB (Cal register = 4096, power LSB = 2 mW). It
   re-applies calibration before reads, retries if the sensor doesn't
   respond, and warns on the INA219 math-overflow flag.

2. **Host package** (`power_monitor/`, Python standard library only) —
   - `protocol.py`: strict line parser (checksum, physical range checks),
     dropped-sequence counting, error collection instead of crashing.
   - `calibration.py`: two-point gain/offset correction for voltage and
     current, power recomputed from corrected V × I.
   - `energy.py`: trapezoidal Wh integration; intervals longer than a
     configurable gap (default 5 s) are skipped and reported, never
     integrated across.
   - `tariff.py`: slab (tiered) tariff with fixed charge, tax, and a
     30-day projection from a short observation.
   - `anomaly.py`: edge-triggered over-current, over-power, voltage sag,
     over-voltage, stuck-sensor and dropout detection.
   - `simulator.py`: seeded fake-device profiles (idle, fridge duty
     cycle, motor inrush, voltage sag, mixed) emitting real protocol
     lines, so the whole host pipeline can be exercised without hardware.
   - `exporters.py` / `cli.py` / `config.py`: CSV+JSON export, JSON
     config, and `simulate` / `analyse` / `export` subcommands.

Docs cover wiring, the wire protocol, and the calibration procedure I
plan to follow (`docs/`). An example simulated log is in `examples/`.

## Testing

Command, run from the repo root on 2026-12-30:

```bash
python3 -m unittest discover -s tests -v
```

Result: **46 tests, all passing** (`Ran 46 tests in 0.026s — OK`),
covering checksum rejection, range validation, dropped sequences,
trapezoidal integration against hand-computed values (10 W × 1 h =
10 Wh; 0→20 W ramp), gap skipping, slab-boundary tariff math,
edge-triggered anomalies, calibration fitting, CSV round-trip,
simulator determinism, and the CLI end to end (simulate → analyse JSON
→ export CSV → re-analyse).

A manual CLI run on the bundled simulated log (361 samples, 180 s)
reported 0.387 Wh, 7.75 W average, 30.12 W peak, and flagged the
planted over-current + voltage-sag event at t=90 s. All of that is
simulated data, labelled as such in the log header.

## Honest limitations

- **The firmware has not been flashed or run on hardware.** Register
  values and scaling come from the INA219 datasheet; until I wire it
  up and compare against a multimeter, the readings are unproven.
- The tariff slabs in `config.example.json` are illustrative round
  numbers, not a real DISCOM tariff.
- Timestamps are `millis()` since boot, not wall-clock time; a reboot
  restarts them, so logs must be split per boot.
- No live serial capture on the host yet — analyse works on a saved log
  file or CSV.
- DC only, ≤32 V, ~3.2 A. Not a mains meter and must never be wired
  into mains.
- Monthly cost projection assumes the observed window is typical;
  for a 3-minute sample that is a rough estimate at best.

## Next steps

1. Wire it up, flash, compare voltage/current against a multimeter at
   two load points, and record real calibration values.
2. Add a live serial capture mode (`--port`) to the CLI.
3. Log to SD card on the ESP32 for untethered runs.
