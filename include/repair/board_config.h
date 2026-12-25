#pragma once
#include <Arduino.h>
#include "driver/gpio.h"

namespace repair::board {
// Classic 38-pin ESP32-WROOM-32 DevKit defaults. Logical defaults only;
// a target/board profile decides whether they may be driven, and at what
// voltage, through the protected adapter (docs/HARDWARE.md).
constexpr gpio_num_t kIteSda = GPIO_NUM_21;   // also generic I2C/SMBus
constexpr gpio_num_t kIteScl = GPIO_NUM_22;
constexpr gpio_num_t kSpiSck = GPIO_NUM_18;   // VSPI; Microwire SK
constexpr gpio_num_t kSpiMiso = GPIO_NUM_19;  // Microwire DO
constexpr gpio_num_t kSpiMosi = GPIO_NUM_23;  // Microwire DI
constexpr gpio_num_t kSpiCs = GPIO_NUM_5;     // Microwire CS (strapping pin: adapter must not pull it at reset)
constexpr gpio_num_t kUartRx = GPIO_NUM_16;   // target UART (Serial2)
constexpr gpio_num_t kUartTx = GPIO_NUM_17;
constexpr gpio_num_t kOutputEnable = GPIO_NUM_27;  // adapter OE, default OFF
constexpr gpio_num_t kVoltageSelect = GPIO_NUM_26; // adapter 1.8/3.3V select
constexpr gpio_num_t kTargetPower = GPIO_NUM_25;   // current-limited target power, default OFF
constexpr gpio_num_t kTargetVoltageSense = GPIO_NUM_34;  // ADC, protected divider only
constexpr gpio_num_t kCapturePins[] = {GPIO_NUM_34, GPIO_NUM_35, GPIO_NUM_36, GPIO_NUM_39};

constexpr uint32_t kConsoleBaud = 115200;
constexpr uint32_t kIteI2cHz = 100000;
constexpr uint32_t kDefaultSpiHz = 1000000;
constexpr size_t kMaxTransfer = 512;
// Voltage-sense divider (adapter): Vtarget = Vadc * (R1+R2)/R2.
// Defaults match docs/HARDWARE.md (100k / 33k); calibrate per adapter.
constexpr float kSenseDividerRatio = 133.0f / 33.0f;
}  // namespace repair::board
