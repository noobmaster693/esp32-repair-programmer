#pragma once

#include <Arduino.h>
#include "driver/gpio.h"

namespace repair::gpio_manager {

// Put every currently configured target-facing pin into input/floating mode.
void initializeSafeState();

// True only for pins intentionally exposed by this firmware as target pins.
bool isManagedTargetPin(int pin);

// Return a managed pin to high-impedance input mode with no internal pulls.
bool setHighZ(int pin);

// Read a managed target pin without changing its direction.
bool readLevel(int pin, int& level);

}  // namespace repair::gpio_manager
