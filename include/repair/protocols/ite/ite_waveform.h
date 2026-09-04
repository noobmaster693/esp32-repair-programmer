#pragma once

namespace repair::ite_waveform {

// Generate the ITE DBGR/DFU entry waveform on the configured SDA/SCL pins.
// Electrical behavior is open-drain: the ESP32 only pulls LOW or releases.
// This command does not erase or write EC flash.
bool sendActivationWaveform();

}  // namespace repair::ite_waveform
