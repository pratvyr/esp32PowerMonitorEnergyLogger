# ESP32 Power Monitor / Energy Logger

I wanted to know how much energy my DC loads actually eat over time —
not just "it draws about an amp" but watt-hours, what that costs, and
whether the supply sags when a motor kicks in. So this is a small
ESP32 + INA219 setup: the ESP32 reads voltage/current over I2C and
streams checksummed samples over serial, and a Python package on the
host turns that stream into energy (Wh), a slab-tariff cost estimate,
and anomaly events (over-current, voltage sag, stuck sensor, dropouts).

**Status, honestly:** the host side is built and tested (46 unit
tests, all passing, against a simulator). The firmware sketch is
written from the INA219 datasheet register map but has **not been
flashed or validated on real hardware yet** — that's the next step,
along with calibrating against a multimeter. Nothing here has measured
a real load so far.

## How it fits together

```
DC supply -> [INA219 shunt] -> load
                  | I2C (GPIO21/22)
               ESP32 --serial 115200--> Python host
               $PWR,seq,millis,V,mV,mA,mW*XX
                                          |
                    parse -> calibrate -> integrate Wh
                                          -> tariff cost
                                          -> anomaly events
                                          -> CSV / JSON export
```

## Try the host side (no hardware needed)

Python 3.10+, standard library only.

```bash
# generate a fake serial log (fridge-style duty cycle + one nasty event)
python3 -m power_monitor simulate --profile mixed --duration 180 --out log.txt

# analyse it
python3 -m power_monitor analyse log.txt --config config.example.json

# or use the bundled example
python3 -m power_monitor analyse examples/simulated_mixed_log.txt

# convert to CSV for a spreadsheet, JSON for scripts
python3 -m power_monitor export log.txt --csv samples.csv
python3 -m power_monitor analyse log.txt --json
```

Example output (simulated data, seed 42):

```
samples: 361  duration: 180.0 s
energy: 0.387 Wh (0.000387 kWh)
average power: 7.75 W  peak: 30.12 W / 2.925 A
bus voltage: 10.20 - 12.27 V
projected monthly: 5.58 kWh, 70.08 INR (rough estimate)
anomalies: 2
  [warning] t=90.0s over_current: current 2.889 A exceeds limit 2.5 A
  [warning] t=90.0s voltage_sag: bus voltage sagged to 10.35 V (limit 10.8 V)
```

Simulator profiles: `idle`, `fridge` (duty cycle + inrush), `motor`
(repeated inrush spikes), `sag` (periodic supply sag), `mixed`.

## Firmware

`firmware/esp32_power_monitor/esp32_power_monitor.ino` — Arduino sketch,
no external libraries; it talks to the INA219 registers directly over
`Wire`. Calibration: 0.1 Ω shunt, current LSB 0.1 mA, so
`Cal = 0.04096 / (0.0001 × 0.1) = 4096`. Range: up to 32 V bus,
~3.2 A through the shunt. **DC only — never mains.**

Wiring, protocol format and the calibration procedure are in
[`docs/`](docs/): [wiring.md](docs/wiring.md),
[protocol.md](docs/protocol.md), [calibration.md](docs/calibration.md).

## Design choices worth knowing

- **Checksum on every line.** XOR checksum (NMEA style). A corrupted
  serial line gets rejected and counted, not silently integrated.
- **Gaps are not integrated.** If samples stop for more than
  `max_gap_s` (default 5 s), that interval contributes nothing and is
  reported as a gap. Under-counting slightly beats inventing energy.
- **Trapezoidal integration**, so a ramping motor load is approximated
  better than with a rectangle rule.
- **Calibration lives on the host** (two-point gain/offset per channel
  in the config JSON), so recalibrating doesn't mean reflashing.
- **Anomalies are edge-triggered** — one event when a limit is crossed,
  not one per sample while it stays crossed.
- **Tariff slabs in the example config are illustrative round numbers**,
  not any real DISCOM's tariff. Put your own bill's numbers in before
  trusting the rupee figure.

## Layout

```
firmware/esp32_power_monitor/   Arduino sketch
power_monitor/                  host package (stdlib only)
  protocol.py                   serial line parser + checksum
  calibration.py                two-point gain/offset correction
  energy.py                     trapezoidal Wh integration with gap handling
  tariff.py                     slab tariff + monthly projection
  anomaly.py                    over-current / sag / stuck / dropout detector
  simulator.py                  fake INA219 profiles for offline dev
  exporters.py                  CSV / JSON
  config.py, cli.py             JSON config + command line
tests/                          46 unit tests
docs/                           wiring, protocol, calibration
examples/                       a simulated log to play with
```

## Tests

```bash
python3 -m unittest discover -s tests -v
# Ran 46 tests ... OK
```

## Limitations / TODO

- [ ] Flash the firmware and validate against a multimeter (the big one)
- [ ] Real two-point calibration values in a config
- [ ] Live serial capture mode on the host (currently: analyse a saved log)
- [ ] SD-card logging on the ESP32 so it can run untethered
- [ ] Timestamps are `millis()` since boot, not wall clock — fine for
      energy, useless for "what happened at 9 pm"
- Low currents (< ~10 mA) will be offset-error dominated; don't trust
  idle readings to three decimals.
