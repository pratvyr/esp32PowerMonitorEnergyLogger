/*
 * ESP32 + INA219 power monitor / energy logger (firmware side)
 *
 * Reads bus voltage, shunt voltage, current and power from an INA219
 * over I2C and prints one checksummed line per sample on USB serial:
 *
 *   $PWR,<seq>,<millis>,<bus_V>,<shunt_mV>,<current_mA>,<power_mW>*<XX>
 *
 * <XX> is the XOR checksum (two hex digits) of everything between
 * '$' and '*'. The Python host package in this repo parses these lines,
 * integrates energy (Wh), prices it against a slab tariff and flags
 * over-current / voltage-sag events.
 *
 * Wiring (typical INA219 breakout, 0.1 ohm shunt):
 *   ESP32 3V3 -> INA219 VCC      ESP32 GND -> INA219 GND
 *   ESP32 GPIO21 (SDA) -> SDA    ESP32 GPIO22 (SCL) -> SCL
 *   Supply + -> VIN+   VIN- -> load +   load - -> supply GND
 *   (the load current must flow through the shunt, VIN+ to VIN-)
 *
 * No external library is used on purpose: the INA219 register map is
 * small and I wanted to actually understand the calibration math
 * instead of hiding it inside a library call.
 *
 * Calibration math (datasheet formulas):
 *   R_shunt     = 0.1 ohm
 *   Current_LSB = 0.0001 A  (0.1 mA per count, chosen)
 *   Cal         = 0.04096 / (Current_LSB * R_shunt) = 4096
 *   Power_LSB   = 20 * Current_LSB = 0.002 W per count
 * Full-scale current is then about 3.2 A (320 mV shunt limit) and the
 * bus range is 32 V, so this suits 5 V / 12 V DC loads, NOT mains.
 *
 * Status: written 2026-12-30, not yet flashed or validated on real
 * hardware. Treat the numbers as unproven until checked against a
 * multimeter (see docs/calibration.md).
 */

#include <Wire.h>

// ---- Configuration -------------------------------------------------------
static const uint8_t INA219_ADDR = 0x40;      // A0/A1 both to GND
static const int I2C_SDA_PIN = 21;
static const int I2C_SCL_PIN = 22;
static const uint32_t SAMPLE_PERIOD_MS = 500;
static const float R_SHUNT_OHMS = 0.1f;
static const float CURRENT_LSB_A = 0.0001f;   // 0.1 mA per count
static const float POWER_LSB_W = 20.0f * CURRENT_LSB_A;

// INA219 registers
static const uint8_t REG_CONFIG = 0x00;
static const uint8_t REG_SHUNT = 0x01;
static const uint8_t REG_BUS = 0x02;
static const uint8_t REG_POWER = 0x03;
static const uint8_t REG_CURRENT = 0x04;
static const uint8_t REG_CALIBRATION = 0x05;

// Config: 32 V bus range, +/-320 mV shunt PGA, continuous shunt+bus
// conversion. This is the chip's power-on default value, written
// explicitly so the setup does not depend on reset state.
static const uint16_t CONFIG_VALUE = 0x399F;

// ---- I2C helpers ---------------------------------------------------------
static bool writeRegister(uint8_t reg, uint16_t value) {
  Wire.beginTransmission(INA219_ADDR);
  Wire.write(reg);
  Wire.write((uint8_t)(value >> 8));
  Wire.write((uint8_t)(value & 0xFF));
  return Wire.endTransmission() == 0;
}

static bool readRegister(uint8_t reg, uint16_t &value) {
  Wire.beginTransmission(INA219_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;  // repeated start
  if (Wire.requestFrom(INA219_ADDR, (uint8_t)2) != 2) return false;
  value = ((uint16_t)Wire.read() << 8) | (uint16_t)Wire.read();
  return true;
}

// ---- INA219 setup --------------------------------------------------------
static bool ina219Begin() {
  if (!writeRegister(REG_CONFIG, CONFIG_VALUE)) return false;
  // Cal = 0.04096 / (Current_LSB * R_shunt)
  uint16_t cal = (uint16_t)(0.04096f / (CURRENT_LSB_A * R_SHUNT_OHMS));
  return writeRegister(REG_CALIBRATION, cal);
}

// Calibration is lost if the INA219 browns out, so re-apply it before
// every current/power read. Cheap insurance, costs one I2C write.
static bool ina219Recalibrate() {
  uint16_t cal = (uint16_t)(0.04096f / (CURRENT_LSB_A * R_SHUNT_OHMS));
  return writeRegister(REG_CALIBRATION, cal);
}

struct Reading {
  float busVoltageV;
  float shuntVoltageMv;
  float currentMa;
  float powerMw;
  bool overflow;  // math overflow flag from the bus register
};

static bool ina219Read(Reading &out) {
  uint16_t rawShunt, rawBus, rawCurrent, rawPower;
  if (!ina219Recalibrate()) return false;
  if (!readRegister(REG_SHUNT, rawShunt)) return false;
  if (!readRegister(REG_BUS, rawBus)) return false;
  if (!readRegister(REG_CURRENT, rawCurrent)) return false;
  if (!readRegister(REG_POWER, rawPower)) return false;

  out.shuntVoltageMv = (int16_t)rawShunt * 0.01f;        // 10 uV per count
  out.busVoltageV = (rawBus >> 3) * 0.004f;              // 4 mV per count
  out.overflow = (rawBus & 0x0001) != 0;
  out.currentMa = (int16_t)rawCurrent * CURRENT_LSB_A * 1000.0f;
  out.powerMw = rawPower * POWER_LSB_W * 1000.0f;
  return true;
}

// ---- Serial protocol -----------------------------------------------------
static uint8_t xorChecksum(const String &payload) {
  uint8_t value = 0;
  for (size_t i = 0; i < payload.length(); i++) {
    value ^= (uint8_t)payload[i];
  }
  return value;
}

static void printSample(uint32_t sequence, const Reading &r) {
  String payload = "PWR,";
  payload += sequence;
  payload += ',';
  payload += millis();
  payload += ',';
  payload += String(r.busVoltageV, 3);
  payload += ',';
  payload += String(r.shuntVoltageMv, 2);
  payload += ',';
  payload += String(r.currentMa, 1);
  payload += ',';
  payload += String(r.powerMw, 0);

  char checksum[3];
  snprintf(checksum, sizeof(checksum), "%02X", xorChecksum(payload));
  Serial.print('$');
  Serial.print(payload);
  Serial.print('*');
  Serial.println(checksum);
}

// ---- Arduino entry points ------------------------------------------------
static uint32_t sequenceNumber = 0;
static uint32_t lastSampleMs = 0;
static bool sensorOk = false;

void setup() {
  Serial.begin(115200);
  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  sensorOk = ina219Begin();
  // '#' lines are comments; the host parser skips them.
  Serial.println("# esp32-power-monitor boot");
  Serial.println(sensorOk ? "# INA219 found at 0x40"
                          : "# ERROR: INA219 not responding at 0x40");
}

void loop() {
  uint32_t now = millis();
  if (now - lastSampleMs < SAMPLE_PERIOD_MS) return;
  lastSampleMs = now;

  if (!sensorOk) {
    sensorOk = ina219Begin();  // keep retrying; wiring gets fixed live
    if (!sensorOk) {
      Serial.println("# ERROR: INA219 still not responding");
      return;
    }
    Serial.println("# INA219 recovered");
  }

  Reading reading;
  if (!ina219Read(reading)) {
    Serial.println("# ERROR: I2C read failed");
    sensorOk = false;
    return;
  }
  if (reading.overflow) {
    Serial.println("# WARNING: INA219 math overflow, current/power clipped");
  }
  printSample(sequenceNumber++, reading);
}
