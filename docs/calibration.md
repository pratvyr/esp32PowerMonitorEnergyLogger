# Calibration notes

The INA219 math in the firmware assumes an exact 0.1 Ω shunt. Real
breakout boards use 1% (sometimes 5%) resistors, so expect the current
reading to be off by a few percent until calibrated. I have **not**
done this on hardware yet — this is the procedure I plan to follow,
and the host code already supports the correction factors.

## Two-point calibration (host side)

1. Power a load whose current you can also measure with a multimeter in
   series (or use a bench supply with a trusted current readout).
2. Record the monitor's reported current at a low load and a high load,
   with the multimeter value next to each.
3. Fit `true = gain * raw + offset` through the two points. In Python:

   ```python
   from power_monitor import LinearCorrection
   corr = LinearCorrection.from_two_points(
       raw_low=0.102, true_low=0.100,    # amps, low load
       raw_high=1.94, true_high=1.90,    # amps, high load
   )
   print(corr)  # put gain/offset into your config JSON
   ```

4. Same idea for bus voltage against the multimeter in parallel.
5. Put the numbers under `calibration` in your config file (see
   `config.example.json`). Power is recomputed from corrected V × I.

## Things that will still be wrong

- The shunt heats up at high current, so its resistance drifts a little
  during long high-load runs. A two-point fit at room temperature will
  not capture that.
- Below ~10 mA the INA219's offset error is a meaningful fraction of
  the reading. Do not trust idle-current numbers to three decimals.
- This measures DC on one rail. It says nothing about AC mains loads,
  and the INA219 must never be wired into mains.
