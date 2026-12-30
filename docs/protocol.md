# Serial protocol

The firmware prints one line per sample at 115200 baud, every 500 ms:

```
$PWR,42,21500,12.040,85.30,853.0,10270*5A
```

| Field | Meaning |
|---|---|
| `PWR` | message type |
| `42` | sequence number, increments per sample, resets on reboot |
| `21500` | `millis()` on the ESP32 (time since boot, **not** wall clock) |
| `12.040` | bus voltage in volts |
| `85.30` | shunt voltage in millivolts |
| `853.0` | current in milliamps (negative = current flowing backwards) |
| `10270` | power in milliwatts |
| `*5A` | XOR checksum of everything between `$` and `*`, two hex digits |

Rules the host parser enforces:

- Lines starting with `#` are comments (boot banner, error notes) and are skipped.
- A missing or wrong checksum rejects the line.
- Values outside INA219 physical limits (bus > 32 V, shunt > 320 mV,
  |current| > 3.4 A) reject the line — that is a wiring fault or corruption,
  not data.
- Gaps in the sequence number are counted as dropped samples.
- Timestamps only move forward within one boot; a reboot restarts
  `millis()` and the sequence, so split logs per boot before analysing.
