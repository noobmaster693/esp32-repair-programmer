#include <repair/core/gpio_manager.h>
#include <repair/board_config.h>

namespace repair::gpio_manager {
namespace {
constexpr gpio_num_t kManagedPins[] = {
    board::kIteSda, board::kIteScl, board::kSpiSck, board::kSpiMiso,
    board::kSpiMosi, board::kSpiCs, board::kUartRx, board::kUartTx,
    GPIO_NUM_13, GPIO_NUM_14, GPIO_NUM_25, GPIO_NUM_26, GPIO_NUM_27,
    GPIO_NUM_32, GPIO_NUM_33, GPIO_NUM_34, GPIO_NUM_35, GPIO_NUM_36,
    GPIO_NUM_39,
};
// Input-only (34-39) and strapping/bus pins are never generic-drive targets.
// Power, voltage-select and OE are safety-owned control lines, never generic GPIO.
void floatPin(gpio_num_t pin) {
  gpio_set_direction(pin, GPIO_MODE_INPUT);
  gpio_pullup_dis(pin);
  gpio_pulldown_dis(pin);
}
}  // namespace

void initializeSafeState() {
  for (gpio_num_t pin : kManagedPins) floatPin(pin);
  // Adapter control lines are driven to their safe (off) state, not floated,
  // so a floating OE can never enable outputs. See docs/HARDWARE.md: the
  // adapter also pulls OE down in hardware.
  gpio_set_direction(board::kOutputEnable, GPIO_MODE_OUTPUT);
  gpio_set_level(board::kOutputEnable, 0);
  gpio_set_direction(board::kTargetPower, GPIO_MODE_OUTPUT);
  gpio_set_level(board::kTargetPower, 0);
  gpio_set_direction(board::kVoltageSelect, GPIO_MODE_OUTPUT);
  gpio_set_level(board::kVoltageSelect, 0);  // documented safe default: 1.8 V
}
bool isManagedTargetPin(int pin) {
  for (gpio_num_t m : kManagedPins) if (static_cast<int>(m) == pin) return true;
  return false;
}
bool isDrivablePin(int pin) {
  return pin == 13 || pin == 14 || pin == 32 || pin == 33;
}
bool setHighZ(int pin) {
  if (!isManagedTargetPin(pin) || pin == static_cast<int>(board::kOutputEnable) ||
      pin == static_cast<int>(board::kTargetPower) ||
      pin == static_cast<int>(board::kVoltageSelect)) return false;
  floatPin(static_cast<gpio_num_t>(pin));
  return true;
}
bool readLevel(int pin, int& level) {
  if (!isManagedTargetPin(pin)) return false;
  level = gpio_get_level(static_cast<gpio_num_t>(pin));
  return true;
}
bool driveLevel(int pin, int level) {
  if (!isDrivablePin(pin)) return false;
  gpio_set_direction(static_cast<gpio_num_t>(pin), GPIO_MODE_OUTPUT);
  gpio_set_level(static_cast<gpio_num_t>(pin), level ? 1 : 0);
  return true;
}
float senseTargetVoltage(uint16_t& rawAdc) {
  rawAdc = static_cast<uint16_t>(analogRead(board::kTargetVoltageSense));
  float vadc = (rawAdc / 4095.0f) * 3.3f;
  return vadc * board::kSenseDividerRatio;
}
}  // namespace repair::gpio_manager
