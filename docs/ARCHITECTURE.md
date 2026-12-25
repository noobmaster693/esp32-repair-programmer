# Architecture

Generic board-repair interface with protocol modules on top.

## Safety foundation
- Target pins Hi-Z at startup; adapter OE and target power driven OFF;
  destructive operations locked until explicit unlock (120 s expiry).
- No internal pull-ups on target buses. ITE signalling is open-drain.
- Host workflow guards are independent of firmware: profile/image/range
  agreement, confirm token, verified original, erase→blank→program→verify,
  post-interruption inspection.
- Firmware cannot replace the hardware-default-disabled output stage;
  see HARDWARE.md.

## Layers
1. USB serial command protocol v2 (`src/core/command_protocol.cpp`)
2. Safety / GPIO ownership (`safety`, `gpio_manager`)
3. Bus engines: SPI, I2C/SMBus, UART, Microwire, parallel expander
   (separate experimental path; not exposed through serprog)
4. Capture/timing (`capture`, host `capture.py` sequences)
5. Device protocols: ITE DBGR, serprog
6. PC application (`host/repair/`): profiles, models, operations, ITE
   workflow, US70 diagnostics, vendor-tool integration, CLI (`host/prog.py`)

## Verification layers
Device models → native C++ logic tests → PlatformIO build → Espressif QEMU
boot → physical qualification. Each proves strictly less than the next;
`docs/VERIFICATION.md` states the boundaries. High-speed PCIe/NVMe lane
sniffing and UFS M-PHY are out of scope for an ESP32-class device.
