#pragma once
#include <Arduino.h>
#include "driver/gpio.h"

namespace repair::i2c_bus {
constexpr size_t kMaxWriteBytes = 128;
bool begin(gpio_num_t sda, gpio_num_t scl, uint32_t frequencyHz);
void end(gpio_num_t sda, gpio_num_t scl);
bool write(uint8_t addr, const uint8_t* data, size_t len, uint8_t& wireError);
bool read(uint8_t addr, uint8_t* data, size_t len, uint8_t& wireError);
bool writeRead(uint8_t addr, const uint8_t* w, size_t wlen,
               uint8_t* r, size_t rlen, uint8_t& wireError);
uint8_t scan(uint8_t* found, uint8_t maxFound);
// ITE DBGR split register access (STOP between command and data addresses).
bool readSplitRegister(uint8_t commandAddress, uint8_t dataAddress,
                       uint8_t registerOffset, uint8_t& value, uint8_t& wireError);
bool writeSplitRegister(uint8_t commandAddress, uint8_t dataAddress,
                        uint8_t registerOffset, uint8_t value, uint8_t& wireError);
}  // namespace repair::i2c_bus
