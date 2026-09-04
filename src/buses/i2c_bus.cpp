#include <repair/buses/i2c_bus.h>

#include <Wire.h>

namespace repair::i2c_bus {

bool begin(gpio_num_t sda, gpio_num_t scl, uint32_t frequencyHz) {
  Wire.end();
  Wire.begin(static_cast<int>(sda), static_cast<int>(scl), frequencyHz);
  Wire.setTimeOut(50);

  // Never use the ESP32's internal 3.3 V pull-ups on a repair target.
  gpio_pullup_dis(sda);
  gpio_pullup_dis(scl);
  gpio_pulldown_dis(sda);
  gpio_pulldown_dis(scl);
  return true;
}

void end(gpio_num_t sda, gpio_num_t scl) {
  Wire.end();
  gpio_set_direction(sda, GPIO_MODE_INPUT);
  gpio_set_direction(scl, GPIO_MODE_INPUT);
  gpio_pullup_dis(sda);
  gpio_pullup_dis(scl);
  gpio_pulldown_dis(sda);
  gpio_pulldown_dis(scl);
}

bool readSplitRegister(uint8_t commandAddress,
                       uint8_t dataAddress,
                       uint8_t registerOffset,
                       uint8_t& value,
                       uint8_t& wireError) {
  wireError = 0;

  Wire.beginTransmission(commandAddress);
  Wire.write(registerOffset);
  const uint8_t txResult = Wire.endTransmission(true);
  if (txResult != 0) {
    wireError = txResult;
    return false;
  }

  const uint8_t received = Wire.requestFrom(dataAddress, static_cast<uint8_t>(1));
  if (received != 1 || !Wire.available()) {
    wireError = 0xFE;  // Local marker: read did not return one byte.
    return false;
  }

  value = static_cast<uint8_t>(Wire.read());
  return true;
}

}  // namespace repair::i2c_bus
