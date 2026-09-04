#include <repair/core/gpio_manager.h>

#include <repair/board_config.h>

namespace repair::gpio_manager {
namespace {

constexpr gpio_num_t kManagedPins[] = {
    board::kIteSda,
    board::kIteScl,
    board::kUartRx,
    board::kTargetVoltageSense,
};

void floatPin(gpio_num_t pin) {
  gpio_set_direction(pin, GPIO_MODE_INPUT);
  gpio_pullup_dis(pin);
  gpio_pulldown_dis(pin);
}

}  // namespace

void initializeSafeState() {
  for (gpio_num_t pin : kManagedPins) {
    floatPin(pin);
  }
}

bool isManagedTargetPin(int pin) {
  for (gpio_num_t managed : kManagedPins) {
    if (static_cast<int>(managed) == pin) {
      return true;
    }
  }
  return false;
}

bool setHighZ(int pin) {
  if (!isManagedTargetPin(pin)) {
    return false;
  }
  floatPin(static_cast<gpio_num_t>(pin));
  return true;
}

bool readLevel(int pin, int& level) {
  if (!isManagedTargetPin(pin)) {
    return false;
  }
  floatPin(static_cast<gpio_num_t>(pin));
  level = gpio_get_level(static_cast<gpio_num_t>(pin));
  return true;
}

}  // namespace repair::gpio_manager
