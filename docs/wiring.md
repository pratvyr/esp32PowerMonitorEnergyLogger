# Wiring

Parts: ESP32 dev board, INA219 breakout (0.1 Ω shunt, I2C address
0x40), a DC supply (5 V or 12 V), the load, jumper wires.

```
                 INA219 breakout
              +-------------------+
  ESP32 3V3 --| VCC           VIN+|---- supply +
  ESP32 GND --| GND           VIN-|---- load +
  GPIO21    --| SDA               |
  GPIO22    --| SCL               |
              +-------------------+
  supply GND ----------------------- load -
```

Key points:

- The load current must pass **through** the shunt: supply + → VIN+,
  VIN− → load +, load − → supply GND. If you wire the load straight
  across the supply, the monitor will read ~0 A forever.
- ESP32 and load supply must share a ground, or the bus-voltage reading
  floats.
- Keep the shunt-side wires short and reasonably thick; at 2–3 A, thin
  jumper wires drop noticeable voltage and get warm.
- Address 0x40 assumes the breakout's A0/A1 jumpers are both grounded.
  If your board is strapped differently, change `INA219_ADDR` in the
  sketch (0x40–0x4F are the options).
- **DC only, max 32 V bus, ~3.2 A through the shunt.** No mains, ever.
  For mains energy metering you want a properly isolated CT-clamp
  setup, which is a different project.
