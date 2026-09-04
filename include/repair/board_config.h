#pragma once

#include <Arduino.h>
#include "driver/gpio.h"

namespace repair::board {

// Current development board: classic 38-pin ESP32-WROOM-32 DevKit-style board.
// These are logical defaults, not a statement that every future target uses them.
constexpr gpio_num_t kIteSda = GPIO_NUM_21;
constexpr gpio_num_t kIteScl = GPIO_NUM_22;
constexpr gpio_num_t kUartRx = GPIO_NUM_16;

// Reserved for the future protected target-voltage sensing circuit.
// DO NOT connect an unknown target voltage directly to this pin.
constexpr gpio_num_t kTargetVoltageSense = GPIO_NUM_34;

constexpr uint32_t kConsoleBaud = 115200;
constexpr uint32_t kIteI2cHz = 100000;

}  // namespace repair::board
