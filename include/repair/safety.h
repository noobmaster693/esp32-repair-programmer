#pragma once

namespace repair::safety {

// Phase 1 is intentionally read-only. No EC erase, flash program, SPI NOR
// erase/write, EEPROM write, or other destructive operation is compiled in.
constexpr bool kDestructiveCommandsEnabled = false;

static_assert(!kDestructiveCommandsEnabled,
              "Phase 1 firmware must remain read-only");

}  // namespace repair::safety
