# Compatibility record

Basis column is the evidence. `simulated` never implies a real chip worked.
Update this file as bench qualification becomes available; move an entry to
`physical` only with dated bench evidence (chip, adapter, voltage, hashes).

## SPI NOR (25-series)
| Part | Capacity | Voltage | Basis |
|---|---|---|---|
| GD25LR128DSIG (Lenovo UB3) | 16 MiB | 1.8 V | named target; profile only, JEDEC to record from part |
| W25Q128JV / 64 / 32 / 16 / 80 | 16–1 MiB | 3.3 V | simulated (JEDEC, page program, sector/block erase) |
| MX25L12835F / MX25L6406E | 16 / 8 MiB | 3.3 V | simulated |
| GD25Q128C | 16 MiB | 3.3 V | simulated |
| SST25VF016B | 2 MiB | 3.3 V | simulated, page program only (no AAI) |

## Serial EEPROM
| Family | Parts | Basis |
|---|---|---|
| 24-series I2C | 24C02–24C512, EDID | simulated incl. page wrap avoidance, ACK polling |
| 25-series SPI | 25LC256/512/1024, AT25080/160 | simulated |
| 93-series Microwire | 93C46/56/66/86, x8+x16 | simulated |

## Embedded controllers
| Part | Family | Connection | Adapter | Voltage | Operations with evidence |
|---|---|---|---|---|---|
| IT8227E-256 (NM-D562 UE1) | ITE | battery-connector SMBus/DBGR candidate, unconfirmed | Vertyanov-style JIG | unmeasured | probe implemented; workflow simulated |
| IT5570E-128, IT8586E, IT8987E | ITE | SMBus/DBGR or keyboard | ITE JIG | — | none (profile) |
| KB9022Q, KB930 | ENE | keyboard / ENE path | ENE adapter | — | none (profile) |
| NPCX797, NPCX998 | Nuvoton | vendor ISP/eSPI service | Nuvoton adapter | — | none (profile) |
| MEC1523, MEC1723 | Microchip MEC | external SPI / vendor ISP | SPI clip | 3.3 V | none (profile) |

Historical commercial references (from the repair handoff, not endorsements):
Vertyanov SUCCESSOR/JIG, SVOD4 ≈ €256 + shipping, SUCCESSOR V3 + BASE3
previously listed $410/out of stock.

## Boards / repair targets
| Board | Target | Basis |
|---|---|---|
| Lenovo NM-D562 UB3 | GD25LR128DSIG BIOS | named; original repair used CH341A+1.8V adapter |
| Lenovo NM-D562 UE1 | IT8227E-256 | named; connection unconfirmed |
| Silicon Power US70 2TB | PS5016-E16, no PCIe endpoint | diagnostic profile + report; cause unknown |

## Broader targets
ESP/STM32/SWD/AVR vendor-tool plans, SPI NAND layout, eMMC partitions,
UFS external-programmer route: integration/profile status only.
