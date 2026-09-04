# ESP32 Repair Programmer

An open, extensible electronics repair/debug interface built around a classic ESP32-WROOM-32 development board.

The first target is the **ITE IT8227E-256 embedded controller on a Lenovo NM-D562 motherboard**. The long-term project is broader: reusable GPIO/timing, I2C/SMBus, SPI, UART and other repair-oriented modules rather than a single-purpose EC sketch.

## Current status: Phase 1 / read-only

The current firmware deliberately contains **no erase or flash-write commands**. It can boot with target-facing pins floating, provide a small serial command interface, generate the ITE DBGR entry waveform, and attempt to read CHIPID1, CHIPID2 and CHIPVER.

Default pins on the current 38-pin ESP32-WROOM-32 DevKit-style board:

- GPIO21 = ITE SDA
- GPIO22 = ITE SCL
- GPIO16 = reserved UART RX
- GPIO34 = reserved future protected target-voltage sense input

Do not connect ESP32 3V3, 5V or VIN to the laptop motherboard. Before any target test, the target bus voltage must be measured independently and confirmed compatible.

## Build

Install VS Code and the PlatformIO IDE extension, then clone this repository and open the repository folder in VS Code.

Build:

```text
pio run
```

Upload:

```text
pio run -t upload
```

Serial monitor:

```text
pio device monitor -b 115200
```

On Windows, `tools/update-and-flash.bat` performs a `git pull`, builds/uploads, then opens the monitor.

## Firmware commands

```text
help
version
status
gpio read 21
gpio hiz 21
ite probe
```

`ite probe` is read-only at the firmware/flash level, but it intentionally drives the SDA/SCL bus with the special ITE activation waveform. Do not use it on a target until the wiring and target voltage have been verified.

## PC-side CLI

Install Python 3 and:

```text
python -m pip install -r host/requirements.txt
```

Examples:

```text
python host/prog.py ports
python host/prog.py --port COM5 status
python host/prog.py --port COM5 ite-probe
```

## Why this structure?

Future repair features include selectable 1.8/3.3 V I/O through external hardware, target-voltage sensing, RX-only UART capture/autobaud, I2C/SMBus and SPI sniffing, SPI NOR support, arbitrary reset/boot waveforms and later eMMC ISP research. See `docs/ARCHITECTURE.md` and `docs/ROADMAP.md`.

## Protocol basis

The ITE Phase 1 implementation follows the publicly documented/open Chromium EC ITE DFU behavior: 5 ms pre-low, 50 ms special waveform using 100 kHz SCL and 200 kHz SDA, 10 ms settle time, and split I2C register access through 7-bit addresses `0x5A` (command) and `0x35` (data).

## License

License choice is intentionally left open for the moment; one should be selected before calling the project formally released.
