"""Device and board profiles.

Geometry is recorded from public datasheet conventions for the named parts.
`qualification` never claims bench validation that has not happened; see
docs/COMPATIBILITY.md for the evidence behind each entry.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict

@dataclass(frozen=True)
class SpiNorProfile:
    name: str
    jedec_id: bytes | None          # 3 bytes, or None if not asserted
    capacity: int
    page_size: int = 256
    sector_size: int = 4096
    block_size: int = 65536
    voltage: float = 3.3
    address_bytes: int = 3
    qualification: str = "simulated"
    notes: str = ""

@dataclass(frozen=True)
class I2cEepromProfile:
    name: str
    capacity: int
    page_size: int
    address_bytes: int              # 1 for 24C01/02, 2 for 24C32+
    base_address: int = 0x50
    voltage: float = 3.3
    qualification: str = "simulated"
    notes: str = ""

@dataclass(frozen=True)
class SpiEepromProfile:
    name: str
    capacity: int
    page_size: int
    address_bytes: int
    voltage: float = 3.3
    qualification: str = "simulated"

@dataclass(frozen=True)
class MicrowireProfile:
    name: str
    words: int
    word_bits: int = 16             # ORG=1 default; x8 selectable at runtime
    address_bits: int = 6           # for x16 organisation
    voltage: float = 3.3
    qualification: str = "simulated"
    @property
    def capacity(self) -> int:
        return self.words * (self.word_bits // 8)

@dataclass(frozen=True)
class EcProfile:
    name: str
    family: str                     # ITE / ENE / Nuvoton / Microchip MEC
    flash_capacity: int | None
    connection: str
    adapter: str
    voltage: float | None
    operations: tuple = ()          # operations with recorded evidence
    qualification: str = "profile"
    notes: str = ""

@dataclass(frozen=True)
class BoardProfile:
    name: str
    target: str
    connector: str
    voltage: float | None
    qualification: str = "named"
    notes: str = ""

SPI_NOR = {p.name: p for p in [
    # Named Lenovo UB3 target. 128 Mbit = 16 MiB, 1.8 V, SOP8-208.
    # JEDEC manufacturer 0xC8 (GigaDevice); memory-type/capacity bytes are
    # intentionally not asserted until read from the actual part, so
    # identification matches on manufacturer + SFDP/capacity checks instead.
    SpiNorProfile("GD25LR128DSIG", bytes([0xC8]), 16*1024*1024, voltage=1.8,
                  qualification="named",
                  notes="Lenovo NM-D562 UB3 BIOS flash; 1.8V adapter required. "
                        "Full JEDEC ID to be recorded from the physical part."),
    SpiNorProfile("W25Q128JV", bytes([0xEF,0x40,0x18]), 16*1024*1024),
    SpiNorProfile("W25Q64JV",  bytes([0xEF,0x40,0x17]), 8*1024*1024),
    SpiNorProfile("W25Q32JV",  bytes([0xEF,0x40,0x16]), 4*1024*1024),
    SpiNorProfile("W25Q16JV",  bytes([0xEF,0x40,0x15]), 2*1024*1024),
    SpiNorProfile("W25Q80DV",  bytes([0xEF,0x40,0x14]), 1*1024*1024),
    SpiNorProfile("MX25L12835F", bytes([0xC2,0x20,0x18]), 16*1024*1024),
    SpiNorProfile("MX25L6406E",  bytes([0xC2,0x20,0x17]), 8*1024*1024),
    SpiNorProfile("GD25Q128C",   bytes([0xC8,0x40,0x18]), 16*1024*1024),
    SpiNorProfile("SST25VF016B", bytes([0xBF,0x25,0x41]), 2*1024*1024,
                  notes="AAI word program not implemented; page program only."),
    SpiNorProfile("GENERIC-25-16M", None, 16*1024*1024,
                  notes="Geometry-only fallback; verify JEDEC manually."),
]}

I2C_EEPROM = {p.name: p for p in [
    I2cEepromProfile("24C02", 256, 8, 1, notes="Also typical display EDID EEPROM (128-256 B used)."),
    I2cEepromProfile("24C04", 512, 16, 1),
    I2cEepromProfile("24C08", 1024, 16, 1),
    I2cEepromProfile("24C16", 2048, 16, 1),
    I2cEepromProfile("24C32", 4096, 32, 2),
    I2cEepromProfile("24C64", 8192, 32, 2),
    I2cEepromProfile("24C128", 16384, 64, 2),
    I2cEepromProfile("24C256", 32768, 64, 2),
    I2cEepromProfile("24C512", 65536, 128, 2),
]}

SPI_EEPROM = {p.name: p for p in [
    SpiEepromProfile("25LC256", 32768, 64, 2),
    SpiEepromProfile("25LC512", 65536, 128, 2),
    SpiEepromProfile("25LC1024", 131072, 256, 3),
    SpiEepromProfile("AT25080", 1024, 32, 2),
    SpiEepromProfile("AT25160", 2048, 32, 2),
]}

MICROWIRE = {p.name: p for p in [
    MicrowireProfile("93C46", 64, 16, 6),
    MicrowireProfile("93C56", 128, 16, 8),
    MicrowireProfile("93C66", 256, 16, 8),
    MicrowireProfile("93C86", 1024, 16, 10),
]}

EC_PROFILES = {p.name: p for p in [
    EcProfile("IT8227E-256", "ITE", 262144,
              "SMBus/DBGR via battery-connector candidate path (unconfirmed on NM-D562)",
              "Vertyanov-style JIG / keyboard-or-battery ribbon adapter",
              None, operations=("probe-model",), qualification="named",
              notes="UE1 on Lenovo Legion 5 17ACH6H NM-D562. IT8176FN and UB3 are separate. "
                    "I/O voltage and exact connection must be measured on the board."),
    EcProfile("IT5570E-128", "ITE", 131072, "SMBus/DBGR or keyboard connector",
              "ITE JIG adapter", None),
    EcProfile("IT8586E", "ITE", 131072, "SMBus/DBGR or keyboard connector",
              "ITE JIG adapter", None),
    EcProfile("IT8987E", "ITE", 262144, "SMBus/DBGR or keyboard connector",
              "ITE JIG adapter", None),
    EcProfile("KB9022Q", "ENE", 131072, "Keyboard connector / dedicated ENE path",
              "ENE adapter", None),
    EcProfile("KB930", "ENE", None, "Keyboard connector", "ENE adapter", None),
    EcProfile("NPCX797", "Nuvoton", None, "Vendor ISP / eSPI service path",
              "Nuvoton adapter", None),
    EcProfile("NPCX998", "Nuvoton", None, "Vendor ISP / eSPI service path",
              "Nuvoton adapter", None),
    EcProfile("MEC1523", "Microchip MEC", None, "External SPI flash or vendor ISP",
              "SPI clip / MEC adapter", 3.3),
    EcProfile("MEC1723", "Microchip MEC", None, "External SPI flash or vendor ISP",
              "SPI clip / MEC adapter", 3.3),
]}

BOARDS = {p.name: p for p in [
    BoardProfile("NM-D562-UE1", "IT8227E-256 (UE1)",
                 "Battery-connector SMBus/DBGR candidate; pinout unconfirmed", None,
                 notes="Confirm connection, adapter, pinout and I/O voltage on the board "
                       "before driving the bus."),
    BoardProfile("NM-D562-UB3", "GD25LR128DSIG (UB3)",
                 "SOIC8 clip or socket, 1.8V adapter", 1.8,
                 notes="Original repair used CH341A + 1.8V adapter with verified readback; "
                       "this programmer has not yet repeated it."),
    BoardProfile("US70-2TB", "Phison PS5016-E16-32 + 4x TABHG65AWV NAND + 2x H5AN8G8NAFR-UHC DDR4",
                 "M.2 PCIe 4.0 x4; low-speed probe points unidentified", 3.3,
                 notes="No PCIe endpoint in Linux test. Record pad function and signal "
                       "voltage before attaching any probe."),
]}

def all_profiles() -> dict:
    out = {}
    for group, table in [("spi-nor", SPI_NOR), ("i2c-eeprom", I2C_EEPROM),
                         ("spi-eeprom", SPI_EEPROM), ("microwire", MICROWIRE),
                         ("ec", EC_PROFILES), ("board", BOARDS)]:
        for name, p in table.items():
            d = asdict(p)
            if isinstance(d.get("jedec_id"), bytes):
                d["jedec_id"] = d["jedec_id"].hex()
            out[f"{group}:{name}"] = d
    return out

def get(table: dict, name: str):
    try:
        return table[name]
    except KeyError:
        from .errors import ProfileError
        raise ProfileError(f"unknown profile {name!r}; known: {', '.join(sorted(table))}")
