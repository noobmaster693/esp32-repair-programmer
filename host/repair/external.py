"""Broader targets: established-tool integration and specialist storage.

These are workflow/planning layers around vendor tools and external
programmers, exactly as PROJECT_GOAL.md scopes them ("use established
tools", "integrate a dedicated external programmer"). Command construction
is tested; no target here is claimed as validated on hardware.
"""
from __future__ import annotations
import shlex
from dataclasses import dataclass
from .errors import ProfileError, SafetyError
from .images import sha256

@dataclass
class ToolPlan:
    target: str
    tool: str
    argv: list
    destructive: bool
    qualification: str = "integration-plan"
    notes: str = ""
    def shell(self): return shlex.join(self.argv)

def _require_image(image: bytes, name: str):
    if not image:
        raise ProfileError(f"{name}: empty image")

def esp_plan(port, image_path, image: bytes, offset=0):
    _require_image(image, "ESP")
    return ToolPlan("ESP32/ESP8266 bootloader", "esptool",
        ["esptool.py", "--port", port, "write_flash", hex(offset), image_path],
        destructive=True, notes=f"image sha256={sha256(image)}; coordinate EN/BOOT0 sequence")

def stm32_uart_plan(port, image_path, image: bytes):
    _require_image(image, "STM32")
    return ToolPlan("STM32 USART bootloader", "stm32flash",
        ["stm32flash", "-w", image_path, "-v", "-g", "0x08000000", port],
        destructive=True, notes="BOOT0 high + reset sequence required")

def swd_plan(interface_cfg, target_cfg, image_path, image: bytes, address=0x08000000):
    _require_image(image, "SWD")
    return ToolPlan("Arm SWD/JTAG", "OpenOCD",
        ["openocd", "-f", f"interface/{interface_cfg}", "-f", f"target/{target_cfg}",
         "-c", f"program {image_path} {hex(address)} verify reset exit"],
        destructive=True, notes="compatible probe/adapter required")

def avr_isp_plan(programmer, part, image_path, image: bytes, operation="flash"):
    _require_image(image, "AVR")
    mem = {"flash": "flash", "eeprom": "eeprom"}[operation]
    return ToolPlan("AVR ISP/UPDI", "avrdude",
        ["avrdude", "-c", programmer, "-p", part,
         "-U", f"{mem}:w:{image_path}:r"], destructive=True)

def flashrom_serprog_plan(port, image_path, operation="read", chip=None):
    if operation not in ("read", "write", "verify", "erase"):
        raise ProfileError(f"flashrom operation {operation!r}")
    argv = ["flashrom", "-p", f"serprog:dev={port}:115200"]
    if chip: argv += ["-c", chip]
    flag = {"read": "-r", "write": "-w", "verify": "-v", "erase": "-E"}[operation]
    argv.append(flag)
    if operation != "erase": argv.append(image_path)
    return ToolPlan("SPI NOR via serprog", "flashrom", argv,
                    destructive=operation in ("write", "erase"))

# ------------------------------------------------------------- SPI NAND
@dataclass(frozen=True)
class SpiNandProfile:
    name: str
    page_size: int          # main area
    spare_size: int         # OOB / spare area
    pages_per_block: int
    blocks: int
    ecc_bytes_per_512: int
    qualification: str = "profile"
    @property
    def capacity(self): return self.page_size * self.pages_per_block * self.blocks

SPI_NAND = {p.name: p for p in [
    SpiNandProfile("W25N01GV", 2048, 64, 64, 1024, 0),   # internal ECC
    SpiNandProfile("MT29F1G01", 2048, 128, 64, 1024, 0),
    SpiNandProfile("GD5F1GQ4", 2048, 128, 64, 1024, 0),
]}

def nand_layout(profile: SpiNandProfile, bad_blocks=()):
    """Backup/restore plan honouring spare area and bad blocks. Raw NAND
    reads cannot reconstruct an FTL; this preserves pages+spare verbatim."""
    bad = sorted(set(bad_blocks))
    for b in bad:
        if not (0 <= b < profile.blocks):
            raise ProfileError(f"bad block {b} out of range")
    good = [b for b in range(profile.blocks) if b not in bad]
    return {"profile": profile.name, "page_size": profile.page_size,
            "spare_size": profile.spare_size, "bad_blocks": bad,
            "good_blocks": len(good),
            "raw_bytes_incl_spare": len(good) * profile.pages_per_block
                                    * (profile.page_size + profile.spare_size),
            "ecc": "device-internal" if profile.ecc_bytes_per_512 == 0
                   else f"{profile.ecc_bytes_per_512}B/512B host ECC required",
            "qualification": profile.qualification}

# ------------------------------------------------------------- eMMC / UFS
EMMC_PARTITIONS = ("boot0", "boot1", "rpmb", "gp1", "gp2", "gp3", "gp4", "user")

def emmc_plan(partition, image: bytes, operation="backup", preserve_device_data=True):
    if partition not in EMMC_PARTITIONS:
        raise ProfileError(f"eMMC partition {partition!r}; choose from {EMMC_PARTITIONS}")
    if operation not in ("backup", "restore", "erase", "info"):
        raise ProfileError(f"unsupported eMMC operation {operation!r}")
    # RPMB is authenticated and bound to the individual device. Even reads
    # require the device-specific key/nonce protocol; a generic image workflow
    # must not imply that RPMB can be backed up or restored as raw bytes.
    if partition == "rpmb" and operation != "info":
        raise SafetyError("RPMB data access is refused: authenticated, device-specific protocol and keys required")
    return {"target": "eMMC", "partition": partition, "operation": operation,
            "image_sha256": sha256(image) if image else None,
            "preserve_device_specific_data": preserve_device_data,
            "adapter": "suitable eMMC adapter (ISP/socket) required",
            "qualification": "integration-plan"}

def ufs_plan(image: bytes, operation="backup"):
    return {"target": "UFS/specialist storage", "operation": operation,
            "image_sha256": sha256(image) if image else None,
            "route": "dedicated external programmer driven from this PC application "
                     "so image selection, backup, verification and logging share one workflow",
            "qualification": "integration-plan"}

def board_recovery_plan(board, recovery_mode, vendor_tool):
    return {"board": board, "recovery_mode": recovery_mode,
            "steps": ["coordinate reset/boot signals with a validated sequence",
                      "detect the supported recovery mode",
                      f"launch vendor tool: {vendor_tool}",
                      "verify by readback/boot before declaring recovery"],
            "qualification": "profile",
            "note": "each embedded/Android profile must be individually validated"}
