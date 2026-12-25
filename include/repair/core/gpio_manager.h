#pragma once
#include <Arduino.h>
#include "driver/gpio.h"

namespace repair::gpio_manager {
void initializeSafeState();
bool isManagedTargetPin(int pin);
bool isDrivablePin(int pin);      // managed and not input-only/strapping-critical
bool setHighZ(int pin);
bool readLevel(int pin, int& level);
bool driveLevel(int pin, int level);   // caller enforces unlock
float senseTargetVoltage(uint16_t& rawAdc);  // protected divider, see HARDWARE.md
}  // namespace repair::gpio_manager
