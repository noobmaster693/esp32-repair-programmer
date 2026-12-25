#pragma once
#include <Arduino.h>
namespace repair::capture {
// Poll capture pins + target UART for durationMs, printing timestamped
// DATA event lines. Polling limits are reported in the result; this is a
// low-speed boot/fault recorder, not a logic analyser.
void run(uint32_t durationMs, int triggerPin, int triggerEdge);
}  // namespace repair::capture
