"""Common programming workflow (PROJECT_GOAL.md 'Common programming workflow').

Guards enforced here, independent of backend:
 1. profile / image size / range agreement before any bus traffic
 2. explicit confirmation token naming device + image hash for destructive ops
 3. verified original required unless caller declares a blank replacement
 4. erase -> blank check -> program -> full readback compare
 5. result log dict with identity, ranges, hashes, verification outcome
 6. after an interruption, inspect actual contents before continuing
"""
from __future__ import annotations
import time
from .errors import DeviceError, ProfileError, SafetyError, TransportError, VerifyError
from .images import sha256, check_range, check_image_size, preserve_ranges

CHUNK = 512

def confirm_token(profile_name: str, image: bytes) -> str:
    return f"PROGRAM {profile_name} {sha256(image)[:12]}"

def _require_confirm(profile_name, image, confirm):
    expected = confirm_token(profile_name, image)
    if confirm != expected:
        # Never disclose the expected token in an exception or log.
        raise SafetyError("destructive operation refused; confirmation token mismatch")

def _prepare_target(backend, voltage):
    prepare = getattr(backend, "prepare_target", None)
    if prepare is not None:
        prepare(voltage)

def _verify_original(backend, read_fn, capacity, original, blank_replacement, label):
    if original is not None:
        if len(original) != capacity:
            raise SafetyError(f"{label} original must be a full-capacity verified image")
        current = read_fn(0, capacity)
        if current != original or sha256(current) != sha256(original):
            raise SafetyError(f"{label} contents do not match the supplied original backup")
        return sha256(original)
    if not blank_replacement:
        raise SafetyError(f"{label} requires a verified full-device original or explicit blank replacement")
    current = read_fn(0, capacity)
    if any(b != 0xFF for b in current):
        raise VerifyError(f"{label} blank-replacement check failed; target is not erased")
    return None

def _compare(expected: bytes, actual: bytes, base=0):
    if len(actual) != len(expected):
        raise VerifyError(f"readback length {len(actual)} != expected {len(expected)}")
    for i, (e, a) in enumerate(zip(expected, actual)):
        if e != a:
            raise VerifyError(
                f"verify mismatch at 0x{base+i:X}: expected 0x{e:02X}, read 0x{a:02X}",
                offset=base+i, expected=e, actual=a)

# ---------------------------------------------------------------- SPI NOR
class SpiNor:
    def __init__(self, backend, profile):
        self.b, self.p = backend, profile
    def _xfer(self, write, read_len=0):
        out = self.b.spi_transfer(write, read_len, device="nor")
        if len(out) != read_len:
            raise TransportError(f"SPI NOR short read: wanted {read_len}, got {len(out)}")
        return out
    def identify(self):
        _prepare_target(self.b, self.p.voltage)
        jedec = self._xfer(bytes([0x9F]), 3)
        sfdp = self._xfer(bytes([0x5A,0,0,0,0]), 4)
        # A profile is actionable only with an exact three-byte JEDEC match.
        # Manufacturer-only and generic profiles are identification hints,
        # never authorization to erase/program.
        match = (self.p.jedec_id is not None and len(self.p.jedec_id) == 3 and jedec == self.p.jedec_id
                 and jedec not in (b"\x00\x00\x00", b"\xFF\xFF\xFF"))
        return {"jedec": jedec.hex(), "sfdp_signature_ok": sfdp == b"SFDP",
                "profile": self.p.name, "profile_match": match,
                "capacity": self.p.capacity, "voltage": self.p.voltage}
    def status(self):
        return self._xfer(bytes([0x05]), 1)[0]
    def wait_ready(self, timeout=10.0, poll=0.001):
        deadline = time.monotonic() + timeout
        while True:
            if not (self.status() & 0x01):
                return
            if time.monotonic() > deadline:
                raise DeviceError("SPI NOR WIP timeout")
            time.sleep(poll)
    def write_enable(self):
        self._xfer(bytes([0x06]))
        if not (self.status() & 0x02):
            raise DeviceError("SPI NOR write-enable did not latch (check WP#/voltage)")
    def read(self, offset=0, length=None):
        _prepare_target(self.b, self.p.voltage)
        length = self.p.capacity - offset if length is None else length
        check_range(self.p.capacity, offset, length, "read")
        out = bytearray()
        while len(out) < length:
            n = min(CHUNK, length - len(out))
            addr = offset + len(out)
            out += self._xfer(bytes([0x03]) + addr.to_bytes(3, "big"), n)
        return bytes(out)
    def erase_range(self, offset, length):
        check_range(self.p.capacity, offset, length, "erase")
        sector = self.p.sector_size
        if offset % sector or length % sector:
            raise ProfileError(
                "SPI NOR erase_range requires sector-aligned offset and length; "
                "use workflow() for unaligned image ranges so adjacent bytes are preserved")
        erased = []
        end = offset + length
        addr = offset
        while addr < end:
            if addr % self.p.block_size == 0 and addr + self.p.block_size <= end:
                op, size = 0xD8, self.p.block_size
            else:
                op, size = 0x20, sector
            self.write_enable()
            self._xfer(bytes([op]) + addr.to_bytes(3, "big"))
            self.wait_ready()
            erased.append((addr, size))
            addr += size
        return erased
    def chip_erase(self):
        self.write_enable(); self._xfer(bytes([0xC7])); self.wait_ready()
    def program(self, offset, image: bytes):
        check_range(self.p.capacity, offset, len(image), "program")
        pos = 0
        while pos < len(image):
            addr = offset + pos
            page_room = self.p.page_size - (addr % self.p.page_size)
            n = min(page_room, len(image) - pos)
            chunk = image[pos:pos+n]
            if any(b != 0xFF for b in chunk):
                self.write_enable()
                self._xfer(bytes([0x02]) + addr.to_bytes(3, "big") + chunk)
                self.wait_ready()
            pos += n
    def blank_check(self, offset, length):
        data = self.read(offset, length)
        bad = next((i for i, b in enumerate(data) if b != 0xFF), None)
        if bad is not None:
            raise VerifyError(f"blank check failed at 0x{offset+bad:X}: 0x{data[bad]:02X}",
                              offset=offset+bad)
        return True
    def workflow(self, *args, **kwargs):
        # Always restore the adapter to locked/OE-off/power-off, including
        # failures during identity checks, backup verification or confirmation.
        try:
            return self._workflow_impl(*args, **kwargs)
        finally:
            try: self.b.cleanup()
            except Exception: pass

    def _workflow_impl(self, image, offset=0, confirm=None, original=None,
                 blank_replacement=False, preserve=(), full_image=True):
        """Program a range without damaging bytes in partially covered sectors."""
        if not image:
            raise ProfileError("empty SPI NOR image; refusing a no-op destructive workflow")
        if full_image:
            check_image_size(image, self.p.capacity, offset)
        else:
            check_range(self.p.capacity, offset, len(image), "image")
        identity = self.identify()
        if identity["profile_match"] is not True:
            raise ProfileError(
                f"JEDEC {identity['jedec']} is not an exact, verified match for "
                f"{self.p.name}; generic/manufacturer-only profiles cannot authorize programming")
        original_sha = _verify_original(
            self.b, self.read, self.p.capacity, original, blank_replacement, self.p.name)
        if preserve:
            if original is None:
                raise SafetyError("preserve ranges require the original image")
            image = preserve_ranges(image, original, preserve, image_offset=offset)
        _require_confirm(self.p.name, image, confirm)

        requested_end = offset + len(image)
        sector = self.p.sector_size
        erase_start = offset - (offset % sector)
        erase_end = min(self.p.capacity, ((requested_end + sector - 1) // sector) * sector)
        erase_length = erase_end - erase_start
        if erase_length <= 0 or erase_length % sector:
            raise ProfileError(
                "SPI NOR capacity/range cannot be represented as complete erase sectors")

        # Snapshot bytes outside the requested range but inside sectors that
        # must be erased. Any read error aborts before the destructive step.
        prefix = self.read(erase_start, offset - erase_start)
        suffix = self.read(requested_end, erase_end - requested_end)
        erase_image = prefix + image + suffix
        if len(erase_image) != erase_length:
            raise ProfileError("internal sector-preservation span mismatch")

        log = {"device": self.p.name, "identity": identity, "offset": offset,
               "length": len(image), "image_sha256": sha256(image),
               "original_sha256": original_sha,
               "preserve": list(preserve), "erase_offset": erase_start,
               "erase_length": erase_length,
               "preserved_prefix_bytes": len(prefix),
               "preserved_suffix_bytes": len(suffix), "steps": []}
        try:
            log["erased"] = self.erase_range(erase_start, erase_length)
            log["steps"].append("erase")
            self.blank_check(erase_start, erase_length)
            log["steps"].append("blank-check")
            self.program(erase_start, erase_image)
            log["steps"].append("program")
            readback = self.read(erase_start, erase_length)
            _compare(erase_image, readback, erase_start)
            log["steps"].append("verify")
            log["readback_sha256"] = sha256(readback)
            log["result"] = "verified"
        except Exception as exc:
            log["result"] = f"failed: {exc}"
            try:
                now = self.read(erase_start, min(erase_length, 4096))
                log["post_failure_inspection_sha256_prefix"] = sha256(now)
            except Exception as insp:
                log["post_failure_inspection"] = f"unavailable: {insp}"
            raise
        finally:
            try: self.b.cleanup()
            except Exception: pass
        return log
    def backup(self, offset=0, length=None, repeats=1):
        """Read `repeats` times; all reads must match by hash and bytes."""
        reads = [self.read(offset, length) for _ in range(repeats)]
        first = reads[0]
        for other in reads[1:]:
            if other != first or sha256(other) != sha256(first):
                raise VerifyError("repeated backups do not match; connection is not stable")
        return first, {"sha256": sha256(first), "length": len(first), "repeats": repeats}

# ---------------------------------------------------------------- I2C EEPROM
class I2cEeprom:
    def __init__(self, backend, profile):
        self.b, self.p = backend, profile
    def _dev_addr(self, mem_addr):
        if self.p.address_bytes == 1 and self.p.capacity > 256:
            return self.p.base_address | ((mem_addr >> 8) & 0x07)
        return self.p.base_address
    def _addr_bytes(self, mem_addr):
        return bytes([mem_addr & 0xFF]) if self.p.address_bytes == 1 \
            else mem_addr.to_bytes(2, "big")
    def _write_pointer(self, addr):
        for attempt in range(100):
            try:
                self.b.i2c_write(self._dev_addr(addr), self._addr_bytes(addr))
                return
            except DeviceError:
                if attempt == 99: raise
                time.sleep(0.001)
    def read(self, offset=0, length=None):
        _prepare_target(self.b, self.p.voltage)
        length = self.p.capacity - offset if length is None else length
        check_range(self.p.capacity, offset, length, "read")
        out = bytearray()
        while len(out) < length:
            addr = offset + len(out)
            n = min(256, length - len(out))
            # do not cross a device-address block boundary on 1-byte parts
            if self.p.address_bytes == 1:
                n = min(n, 256 - (addr % 256))
            self._write_pointer(addr)
            chunk = self.b.i2c_read(self._dev_addr(addr), n)
            if len(chunk) != n:
                raise TransportError(f"I2C EEPROM short read: wanted {n}, got {len(chunk)}")
            out += chunk
        return bytes(out)
    def _ack_poll(self, addr, tries=100):
        for _ in range(tries):
            try:
                self.b.i2c_write(self._dev_addr(addr), b""); return
            except DeviceError:
                time.sleep(0.001)
        raise DeviceError("I2C EEPROM ACK-poll timeout (write cycle / WP pin?)")
    def write(self, offset, image: bytes):
        _prepare_target(self.b, self.p.voltage)
        check_range(self.p.capacity, offset, len(image), "write")
        pos = 0
        while pos < len(image):
            addr = offset + pos
            n = min(self.p.page_size - (addr % self.p.page_size),
                    len(image) - pos, 128 - self.p.address_bytes)
            # ACK-poll first: a part still in its write cycle NACKs, and a
            # busy NACK must be retried, not treated as a hard failure.
            self._ack_poll(addr)
            for attempt in range(100):
                try:
                    self.b.i2c_write(self._dev_addr(addr),
                                     self._addr_bytes(addr) + image[pos:pos+n])
                    break
                except DeviceError:
                    if attempt == 99: raise
                    time.sleep(0.001)
            self._ack_poll(addr)
            pos += n
    def workflow(self, *args, **kwargs):
        # Always restore the adapter to locked/OE-off/power-off, including
        # failures during identity checks, backup verification or confirmation.
        try:
            return self._workflow_impl(*args, **kwargs)
        finally:
            try: self.b.cleanup()
            except Exception: pass

    def _workflow_impl(self, image, offset=0, confirm=None, original=None,
                 blank_replacement=False, preserve=()):
        if not image:
            raise ProfileError("empty I2C EEPROM image; refusing a no-op write")
        check_image_size(image, self.p.capacity, offset,
                         allow_partial=(offset != 0 or len(image) != self.p.capacity))
        original_sha = _verify_original(
            self.b, self.read, self.p.capacity, original, blank_replacement, self.p.name)
        if preserve:
            if original is None:
                raise SafetyError("preserve ranges require a verified original image")
            image = preserve_ranges(image, original, preserve, image_offset=offset)
        _require_confirm(self.p.name, image, confirm)
        log = {"device": self.p.name, "offset": offset, "length": len(image),
               "image_sha256": sha256(image), "original_sha256": original_sha, "steps": []}
        try:
            self.write(offset, image); log["steps"].append("write")
            readback = self.read(offset, len(image))
            _compare(image, readback, offset); log["steps"].append("verify")
            log["result"] = "verified"
        finally:
            try: self.b.cleanup()
            except Exception: pass
        return log

# ---------------------------------------------------------------- SPI EEPROM (25)
class SpiEeprom:
    def __init__(self, backend, profile, ready_timeout=1.0, poll_interval=0.001):
        self.b, self.p = backend, profile
        self.ready_timeout = ready_timeout
        self.poll_interval = poll_interval
    def _xfer(self, write, read_len=0):
        _prepare_target(self.b, self.p.voltage)
        out = self.b.spi_transfer(write, read_len, device="eeprom")
        if len(out) != read_len:
            raise TransportError("SPI EEPROM short read")
        return out
    def wait_ready(self, timeout=None, poll=None):
        """Wait for WIP to clear or fail explicitly instead of silently continuing."""
        timeout = self.ready_timeout if timeout is None else timeout
        poll = self.poll_interval if poll is None else poll
        deadline = time.monotonic() + timeout
        while True:
            status = self._xfer(bytes([0x05]), 1)[0]
            if not (status & 0x01):
                return status
            if time.monotonic() >= deadline:
                raise DeviceError("SPI EEPROM WIP timeout")
            time.sleep(poll)
    def read(self, offset=0, length=None):
        length = self.p.capacity - offset if length is None else length
        check_range(self.p.capacity, offset, length, "read")
        out = bytearray()
        while len(out) < length:
            addr = offset + len(out); n = min(CHUNK, length - len(out))
            out += self._xfer(bytes([0x03]) + addr.to_bytes(self.p.address_bytes, "big"), n)
        return bytes(out)
    def write(self, offset, image):
        check_range(self.p.capacity, offset, len(image), "write")
        self.wait_ready()
        pos = 0
        while pos < len(image):
            addr = offset + pos
            n = min(self.p.page_size - (addr % self.p.page_size), len(image) - pos)
            self._xfer(bytes([0x06]))
            if not (self._xfer(bytes([0x05]), 1)[0] & 0x02):
                raise DeviceError("SPI EEPROM write-enable did not latch")
            self._xfer(bytes([0x02]) + addr.to_bytes(self.p.address_bytes, "big")
                       + image[pos:pos+n])
            self.wait_ready()
            pos += n
    def workflow(self, *args, **kwargs):
        # Always restore the adapter to locked/OE-off/power-off, including
        # failures during identity checks, backup verification or confirmation.
        try:
            return self._workflow_impl(*args, **kwargs)
        finally:
            try: self.b.cleanup()
            except Exception: pass

    def _workflow_impl(self, image, offset=0, confirm=None, original=None, blank_replacement=False):
        check_range(self.p.capacity, offset, len(image), "image")
        if not image:
            raise ProfileError("empty SPI EEPROM image; refusing a no-op write")
        original_sha = _verify_original(
            self.b, self.read, self.p.capacity, original, blank_replacement, self.p.name)
        _require_confirm(self.p.name, image, confirm)
        try:
            self.write(offset, image)
            _compare(image, self.read(offset, len(image)), offset)
            return {"device": self.p.name, "result": "verified",
                    "image_sha256": sha256(image), "original_sha256": original_sha}
        finally:
            try: self.b.cleanup()
            except Exception: pass

# ---------------------------------------------------------------- Microwire (93)
class Microwire:
    """Words are serialised big-endian in image files (documented convention)."""
    def __init__(self, backend, profile, word_bits=None):
        self.b, self.p = backend, profile
        self.word_bits = word_bits or profile.word_bits
        # x8 organisation uses one more address bit than x16
        self.address_bits = profile.address_bits + (1 if self.word_bits == 8 else 0)
        self.words = profile.capacity // (self.word_bits // 8)
    def _instr(self, opcode, addr, data=None):
        bits = "1" + opcode + format(addr, f"0{self.address_bits}b")
        if data is not None:
            bits += format(data, f"0{self.word_bits}b")
        return bits
    def _special(self, sub, data=None):
        addr = int(sub + "0"*(self.address_bits-2), 2)
        return self._instr("00", addr, data)
    def read_words(self, start=0, count=None):
        count = self.words - start if count is None else count
        _prepare_target(self.b, self.p.voltage)
        mask = (1 << self.word_bits) - 1
        # 93-series READ returns one dummy zero bit before the data word.
        return [(self.b.microwire_transfer(
                    self._instr("10", start+i), self.word_bits + 1) & mask)
                for i in range(count)]
    def read(self, offset=0, length=None):
        data = b"".join(w.to_bytes(self.word_bits//8, "big") for w in self.read_words())
        length = len(data) - offset if length is None else length
        check_range(len(data), offset, length, "read")
        return data[offset:offset+length]
    def write_image(self, image: bytes):
        if len(image) != self.p.capacity:
            raise ProfileError(f"Microwire image {len(image)} != capacity {self.p.capacity}")
        size = self.word_bits // 8
        words = [int.from_bytes(image[i:i+size], "big")
                 for i in range(0, len(image), size)]
        self.b.microwire_transfer(self._special("11"))          # EWEN
        try:
            for addr, word in enumerate(words):
                self.b.microwire_transfer(self._instr("01", addr, word))
                wait_ready = getattr(self.b, "microwire_wait_ready", None)
                if wait_ready is not None:
                    wait_ready(20)
        finally:
            self.b.microwire_transfer(self._special("00"))      # EWDS
    def workflow(self, *args, **kwargs):
        # Always restore the adapter to locked/OE-off/power-off, including
        # failures during identity checks, backup verification or confirmation.
        try:
            return self._workflow_impl(*args, **kwargs)
        finally:
            try: self.b.cleanup()
            except Exception: pass

    def _workflow_impl(self, image, confirm=None, original=None, blank_replacement=False):
        if len(image) != self.p.capacity:
            raise ProfileError(f"Microwire image {len(image)} != capacity {self.p.capacity}")
        original_sha = _verify_original(
            self.b, self.read, self.p.capacity, original, blank_replacement, self.p.name)
        _require_confirm(self.p.name, image, confirm)
        try:
            self.write_image(image)
            _compare(image, self.read(), 0)
            return {"device": self.p.name, "result": "verified",
                    "image_sha256": sha256(image), "original_sha256": original_sha}
        finally:
            try: self.b.cleanup()
            except Exception: pass
