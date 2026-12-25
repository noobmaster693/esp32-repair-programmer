#pragma once
namespace repair::serprog {
// Enter flashrom serprog mode on the console serial port. Returns after
// idleTimeoutMs with no bytes. Destructive SPI opcodes still require the
// safety unlock to have been issued before entering serprog mode.
void run(unsigned long idleTimeoutMs);
}  // namespace repair::serprog
