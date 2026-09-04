#pragma once

#include <Arduino.h>
#include "driver/gpio.h"

namespace repair::i2c_bus {

bool begin(gpio_num_t sda, gpio_num_t scl, uint32_t frequencyHz);
void end(gpio_num_t sda, gpio_num_t scl);

// ITE DBGR uses one 7-bit address to select a register and another 7-bit
// address to return the byte. A STOP is intentionally placed between them.
bool readSplitRegister(uint8_t commandAddress,
                       uint8_t dataAddress,
                       uint8_t registerOffset,
                       uint8_t& value,
                       uint8_t& wireError);

}  // namespace repair::i2c_bus
