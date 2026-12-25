"""Lenovo NM-D562 / ITE IT8227E-256 workflow.

Verified here: triple-read backup agreement, image validation, erase ->
blank check -> program -> byte-for-byte readback, all against IteEcModel.
NOT verified: the DBGR eFlash register sequence and the board connection.
The firmware therefore exposes probe + gated raw register access, and this
module refuses to drive a real backend for erase/program until a validated
register map is recorded (blocker B-ITE-1 in docs/PROGRESS.md).
"""
from __future__ import annotations
from .errors import SafetyError, VerifyError
from .images import sha256, check_image_size
from .operations import confirm_token, _compare

CAPACITY = 262144

def validate_image(image: bytes, capacity=CAPACITY):
    check_image_size(image, capacity)
    if all(b == 0xFF for b in image):
        return {"size_ok": True, "blank": True,
                "note": "all-0xFF image: some boards auto-repopulate EC from BIOS, "
                        "others do not; treat as a deliberate choice, not a default"}
    return {"size_ok": True, "blank": False, "sha256": sha256(image)}

class IteWorkflow:
    """backend must provide probe/read/erase_all/program (model today;
    a qualified DBGR backend later, same interface)."""
    def __init__(self, backend, capacity=CAPACITY, physical=False):
        self.b, self.capacity, self.physical = backend, capacity, physical
    def backup_triple(self, chunk=4096):
        reads = []
        for _ in range(3):
            data = bytearray()
            while len(data) < self.capacity:
                n = min(chunk, self.capacity - len(data))
                part = self.b.read(len(data), n)
                if len(part) != n:
                    raise VerifyError(f"ITE short read at {len(data)}: {len(part)}/{n}")
                data += part
            reads.append(bytes(data))
        if not (reads[0] == reads[1] == reads[2]):
            raise VerifyError("three ITE reads do not byte-match; do not enable erase")
        hashes = [sha256(r) for r in reads]
        if len(set(hashes)) != 1:
            raise VerifyError("three ITE reads do not hash-match")
        return reads[0], {"sha256": hashes[0], "reads": 3, "length": self.capacity,
                           "probe": self.b.probe()}
    def program_verified(self, image, confirm=None, original=None,
                         blank_replacement=False, chunk=4096):
        info = validate_image(image, self.capacity)
        if original is None and not blank_replacement:
            raise SafetyError("preserve a verified original (triple-read backup) "
                              "before enabling erase/program, or declare blank replacement")
        if original is not None:
            validate_image(original, self.capacity)
            current = self.b.read(0, self.capacity)
            if current != original or sha256(current) != sha256(original):
                raise SafetyError("ITE contents do not match the supplied original backup")
        elif blank_replacement:
            current = self.b.read(0, self.capacity)
            if any(b != 0xFF for b in current):
                raise SafetyError("ITE replacement is not blank; refusing destructive operation")
        expected = confirm_token("IT8227E-256", image)
        if confirm != expected:
            raise SafetyError("explicit confirmation required; token mismatch")
        if self.physical:
            raise SafetyError("physical ITE erase/program is blocked pending a validated "
                              "DBGR eFlash sequence and board connection (B-ITE-1/B-ITE-2)")
        log = {"device": "IT8227E-256", "image": info, "steps": [],
               "original_sha256": sha256(original) if original else None}
        self.b.erase_all(); log["steps"].append("erase")
        blank = self.b.read(0, self.capacity)
        if any(b != 0xFF for b in blank):
            raise VerifyError("ITE blank check failed after erase")
        log["steps"].append("blank-check")
        for addr in range(0, self.capacity, chunk):
            self.b.program(addr, image[addr:addr+chunk])
        log["steps"].append("program")
        readback = bytearray()
        while len(readback) < self.capacity:
            n = min(chunk, self.capacity - len(readback))
            readback += self.b.read(len(readback), n)
        _compare(image, bytes(readback), 0)
        log["steps"].append("verify")
        log["readback_sha256"] = sha256(bytes(readback))
        log["result"] = "verified (simulated)" if not self.physical else "verified"
        return log
