#include <repair/buses/i2c_bus.h>
#include <Wire.h>

namespace repair::i2c_bus {

bool begin(gpio_num_t sda, gpio_num_t scl, uint32_t frequencyHz) {
  Wire.end();
  // Baseline bug fix: Wire.begin() can fail; report it instead of success.
  if (!Wire.begin(static_cast<int>(sda), static_cast<int>(scl), frequencyHz)) {
    Wire.end();
    gpio_set_direction(sda, GPIO_MODE_INPUT);
    gpio_set_direction(scl, GPIO_MODE_INPUT);
    gpio_pullup_dis(sda); gpio_pullup_dis(scl);
    gpio_pulldown_dis(sda); gpio_pulldown_dis(scl);
    return false;
  }
  Wire.setTimeOut(50);
  // Never use the ESP32's internal 3.3 V pull-ups on a repair target.
  gpio_pullup_dis(sda); gpio_pullup_dis(scl);
  gpio_pulldown_dis(sda); gpio_pulldown_dis(scl);
  return true;
}
void end(gpio_num_t sda, gpio_num_t scl) {
  Wire.end();
  gpio_set_direction(sda, GPIO_MODE_INPUT);
  gpio_set_direction(scl, GPIO_MODE_INPUT);
  gpio_pullup_dis(sda); gpio_pullup_dis(scl);
  gpio_pulldown_dis(sda); gpio_pulldown_dis(scl);
}
bool write(uint8_t addr, const uint8_t* data, size_t len, uint8_t& wireError) {
  if (len > 128) { wireError = 0xFD; return false; }
  Wire.beginTransmission(addr);
  if (len && Wire.write(data, len) != len) {
    Wire.end();  // abort; never transmit a truncated EEPROM page
    wireError = 0xFD; return false;
  }
  wireError = Wire.endTransmission(true);
  return wireError == 0;
}
bool read(uint8_t addr, uint8_t* data, size_t len, uint8_t& wireError) {
  wireError = 0;
  size_t got = 0;
  while (got < len) {
    size_t chunk = len - got > 128 ? 128 : len - got;  // Wire buffer limit
    uint8_t received = Wire.requestFrom(addr, static_cast<uint8_t>(chunk));
    if (received != chunk) { wireError = 0xFE; return false; }
    while (Wire.available() && got < len) data[got++] = Wire.read();
  }
  return got == len;
}
bool writeRead(uint8_t addr, const uint8_t* w, size_t wlen,
               uint8_t* r, size_t rlen, uint8_t& wireError) {
  if (wlen > 128) { wireError = 0xFD; return false; }
  Wire.beginTransmission(addr);
  if (wlen && Wire.write(w, wlen) != wlen) {
    Wire.end();  // abort; never transmit a truncated register/address phase
    wireError = 0xFD; return false;
  }
  wireError = Wire.endTransmission(false);   // repeated start
  if (wireError != 0) return false;
  return read(addr, r, rlen, wireError);
}
uint8_t scan(uint8_t* found, uint8_t maxFound) {
  uint8_t n = 0;
  for (uint8_t addr = 0x08; addr < 0x78 && n < maxFound; ++addr) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission(true) == 0) found[n++] = addr;
  }
  return n;
}
bool readSplitRegister(uint8_t commandAddress, uint8_t dataAddress,
                       uint8_t registerOffset, uint8_t& value, uint8_t& wireError) {
  if (!write(commandAddress, &registerOffset, 1, wireError)) return false;
  return read(dataAddress, &value, 1, wireError);
}
bool writeSplitRegister(uint8_t commandAddress, uint8_t dataAddress,
                        uint8_t registerOffset, uint8_t value, uint8_t& wireError) {
  // Experimental mirror of the read path; only reachable while unlocked.
  if (!write(commandAddress, &registerOffset, 1, wireError)) return false;
  return write(dataAddress, &value, 1, wireError);
}
}  // namespace repair::i2c_bus
