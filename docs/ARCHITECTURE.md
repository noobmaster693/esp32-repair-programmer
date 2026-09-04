# Architecture

The project is intentionally a generic board-repair interface with protocol modules on top, not an ITE-only sketch.

## Safety foundation

- All configured target-facing GPIOs are returned to input/floating (Hi-Z) during application startup.
- No internal 3.3 V pull-ups are used on target buses.
- Phase 1 compiles with destructive commands disabled.
- ITE entry signalling is open-drain: the ESP32 only pulls LOW or releases the line.
- A future interface PCB should add a hardware output-enable gate that defaults OFF independently of ESP32 firmware, plus protected target-voltage sensing and selectable 1.8/3.3 V translation.

Firmware can improve safety, but firmware alone cannot replace a hardware-default-disabled output stage for a universal repair tool.

## Layers

1. USB serial command protocol
2. Safety / GPIO ownership layer
3. Bus engines: I2C/SMBus, SPI, UART, later eMMC-oriented experiments
4. Generic timing/waveform engine
5. Device protocols: ITE EC first, then SPI NOR, EEPROM, etc.
6. PC-side CLI for higher-level workflows and file streaming

## Phase 1: Lenovo / ITE IT8227E-256

The first real target is the IT8227E-256 on the Lenovo NM-D562 board. The initial firmware can only:

- hold target pins Hi-Z
- inspect managed GPIO levels
- emit the ITE DBGR activation waveform when explicitly commanded
- use I2C/SMBus DBGR addresses 0x5A (command) and 0x35 (data)
- read CHIPID1, CHIPID2 and CHIPVER

There is no EC erase/write implementation in Phase 1.

## Repair-oriented requirements to preserve

Planned features that should not require architectural rewrites:

- selectable 1.8 V / 3.3 V target I/O through external level translation
- external target-voltage measurement through a protected divider/buffer
- UART RX-only capture
- UART auto-baud analysis
- timestamped power-on UART capture
- passive I2C/SMBus sniffing
- passive SPI sniffing where ESP32 bandwidth permits
- SPI NOR JEDEC identification/read/erase/write/verify
- GPIO high/low/floating diagnostics
- arbitrary reset/boot waveform generation
- hardware safe output-enable control
- later eMMC ISP research for suitable older Android devices
- board-repair signal monitoring such as RESET/PERST#/CLKREQ# at GPIO-compatible rates

High-speed PCIe/NVMe lane sniffing and UFS M-PHY are explicitly out of scope for an ESP32-class device.
