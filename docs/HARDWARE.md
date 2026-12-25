# Protected interface / adapter design

Status: design only. No PCB has been fabricated or electrically qualified
(blocker B-PHYS-2). Do not connect an ESP32 directly to an unknown target
bus; measure target voltage first, every time.

## Requirements from PROJECT_GOAL.md
Target-voltage sensing, selectable 1.8 V / 3.3 V signalling, hardware
output-enable defaulting OFF, optional current-limited power for loose
chips, interchangeable clips/sockets/ribbon adapters/test leads.

## Architecture
```
ESP32 DevKit ── logic ── [OE gate, default OFF] ── [level translation] ── target connector
     │  GPIO27 OE ───────────┘  (10k pull-down)      1.8V / 3.3V select (GPIO26)
     │  GPIO26 LOW = 1.8V (safe reset default); HIGH = 3.3V
     │  GPIO25 target-power enable ── [current-limited switch] ── VCC_TGT
     └── GPIO34 ADC ◄── [100k/33k divider + clamp] ◄── VCC_TGT sense
```
- **OE gate:** 74LVC125 / TXS0108E OE input pulled down with 10 kΩ so
  outputs are disabled at reset, during flashing, and if firmware crashes.
  Firmware also drives GPIO27 low at startup and on `safe`.
- **Level translation:** TXS0108E (auto-direction, I2C/SPI/UART) or
  74LVC8T245 (direction-controlled, SPI/parallel). VCCA = selected target
  rail (1.8 V or 3.3 V LDO), VCCB = ESP32 3.3 V. Never power a 1.8 V part
  (e.g. GD25LR128DSIG) from 3.3 V.
- **Target power:** TPS2553-class current-limited switch (limit ≈ 200 mA
  for loose chips, set by resistor), enabled by GPIO25, default off.
  In-circuit targets are normally powered by their own board; then VCC_TGT
  is sense-only and the switch stays off.
- **Voltage select:** firmware drives GPIO26 to a defined state at startup
  and on lock/expiry. LOW selects 1.8 V; HIGH selects 3.3 V. Change it only
  while OE and target power are OFF, using `voltage 1.8` or `voltage 3.3`.
- **Voltage sense:** 100 kΩ / 33 kΩ divider into GPIO34 with a 3.6 V clamp;
  firmware `sense` reports raw ADC + estimated volts (ratio 133/33).
  Calibrate against a multimeter per adapter before trusting it.
- **Series protection:** 33–100 Ω series resistors on driven lines for
  in-circuit work; TVS/clamp on external connectors.

## Connectors / adapters
| Adapter | Use |
|---|---|
| SOIC8 clip + 1.8/3.3V select | SPI NOR in-circuit (UB3), 25-series EEPROM |
| SOIC8/DIP8 ZIF socket board | loose SPI NOR / EEPROM, current-limited power |
| I2C header (SDA/SCL/GND/VCC-sense) | 24-series EEPROM, EDID, SMBus, MCP23017 parallel expander |
| Keyboard/battery ribbon adapter | ITE EC candidate path (pinout per board, unconfirmed for NM-D562) |
| UART header (RX/TX/GND, RX-only option) | target boot logs; TX behind OE |
| Test leads / pogo | US70 low-speed points after pad ID + voltage recorded |

## Pin map (firmware defaults)
I2C/ITE SDA=21 SCL=22 · SPI SCK=18 MISO=19 MOSI=23 CS=5 · UART RX=16 TX=17 ·
OE=27 · voltage-select=26 (LOW=1.8 V, HIGH=3.3 V) · target-power=25 · sense ADC=34 ·
capture inputs 34/35/36/39. GPIO5 is a strapping pin: the adapter must not
pull CS at ESP32 reset. Input-only pins 34–39 are never driven.

## Bring-up checklist (before first target)
1. OE measured OFF at power-up, reset, lock and unlock expiry, and during ESP32 flashing.
2. 1.8 V and 3.3 V rails measured at the target connector, both select states.
3. Sense reading calibrated against a multimeter at 1.8/3.3/5 V (divider input).
4. Current limit verified with an electronic load / resistor decade.
5. Signal integrity at 1 MHz and 10 MHz SPI into a known chip; then qualify
   parts one at a time and update COMPATIBILITY.md with dated evidence.
