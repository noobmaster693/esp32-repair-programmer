"""Local device models used for offline verification.

These model command semantics (JEDEC ID, WEL/WIP, page-program AND behaviour,
sector erase, EEPROM page wrap, Microwire instructions, ITE eFlash array),
not electrical behaviour. Passing tests here is simulation evidence only.
"""
from __future__ import annotations
from .errors import DeviceError, TransportError

class Faults:
    """Fault injection shared by models/backends."""
    def __init__(self, disconnect_after_ops=None, corrupt_read_at=None,
                 short_read=False, nack_first=0):
        self.disconnect_after_ops = disconnect_after_ops
        self.corrupt_read_at = corrupt_read_at
        self.short_read = short_read
        self.nack_first = nack_first
        self.ops = 0
    def tick(self):
        self.ops += 1
        if self.disconnect_after_ops is not None and self.ops > self.disconnect_after_ops:
            raise TransportError("simulated disconnect")

class SpiNorModel:
    def __init__(self, capacity=16*1024*1024, jedec=bytes([0xEF,0x40,0x18]),
                 page_size=256, sector_size=4096, block_size=65536,
                 initial=None, faults=None):
        self.data = bytearray([0xFF])*capacity if initial is None else bytearray(initial)
        assert len(self.data) == capacity
        self.jedec, self.page_size = jedec, page_size
        self.sector_size, self.block_size = sector_size, block_size
        self.wel = False
        self.busy_polls = 0          # status reads that still report WIP
        self.faults = faults or Faults()
        self.protected = False       # SR block-protect bits set

    def _addr(self, w): return int.from_bytes(w[1:4], "big") % len(self.data)

    def spi_transfer(self, write: bytes, read_len: int) -> bytes:
        self.faults.tick()
        if not write:
            return bytes([0xFF])*read_len
        op, w = write[0], write
        if op == 0x9F:   # JEDEC ID
            return (self.jedec + bytes([0xFF])*read_len)[:read_len]
        if op == 0x90:   # manufacturer/device ID
            return (bytes([self.jedec[0], 0x17]) + bytes([0xFF])*read_len)[:read_len]
        if op == 0x5A:   # SFDP header (signature only; table parsing is host-side optional)
            sig = b"SFDP" + bytes([1,0,1,0xFF])
            return (sig + bytes([0xFF])*read_len)[:read_len]
        if op == 0x05:   # read status 1
            wip = 1 if self.busy_polls > 0 else 0
            if self.busy_polls > 0: self.busy_polls -= 1
            sr = wip | (0x02 if self.wel else 0) | (0x1C if self.protected else 0)
            return bytes([sr])*max(read_len,1)
        if op == 0x35:
            return bytes([0x00])*max(read_len,1)
        if op == 0x06: self.wel = True; return b""
        if op == 0x04: self.wel = False; return b""
        if op == 0x01:   # write status
            if self.wel and len(w) > 1:
                self.protected = bool(w[1] & 0x1C)
            self.wel = False; return b""
        if op in (0x03, 0x0B):  # read / fast read
            addr = self._addr(w)
            out = bytes(self.data[(addr+i) % len(self.data)] for i in range(read_len))
            if self.faults.corrupt_read_at is not None and addr <= self.faults.corrupt_read_at < addr+read_len:
                b = bytearray(out); b[self.faults.corrupt_read_at-addr] ^= 0xFF; out = bytes(b)
            if self.faults.short_read and read_len > 1:
                out = out[:-1]
            return out
        if not self.wel:
            return b""   # real parts silently ignore program/erase without WEL
        if op == 0x02:   # page program: bits only clear, wraps inside page
            addr = self._addr(w); payload = w[4:]
            page_base = addr - (addr % self.page_size)
            for i, byte in enumerate(payload):
                pos = page_base + ((addr - page_base + i) % self.page_size)
                if not self.protected:
                    self.data[pos] &= byte
            self.wel = False; self.busy_polls = 2; return b""
        if op in (0x20, 0x52, 0xD8):
            size = {0x20:self.sector_size, 0x52:32768, 0xD8:self.block_size}[op]
            base = self._addr(w) - (self._addr(w) % size)
            if not self.protected:
                self.data[base:base+size] = bytes([0xFF])*size
            self.wel = False; self.busy_polls = 3; return b""
        if op in (0xC7, 0x60):
            if not self.protected:
                self.data[:] = bytes([0xFF])*len(self.data)
            self.wel = False; self.busy_polls = 5; return b""
        raise DeviceError(f"SPI NOR model: unsupported opcode 0x{op:02X}")

class I2cEepromModel:
    def __init__(self, capacity=32768, page_size=64, address_bytes=2,
                 base_address=0x50, initial=None, faults=None):
        self.data = bytearray([0xFF])*capacity if initial is None else bytearray(initial)
        self.page_size, self.address_bytes = page_size, address_bytes
        self.base_address = base_address
        self.pointer = 0
        self.faults = faults or Faults()
        self._busy = 0
    def _dev_addr_ok(self, addr, mem_addr=None):
        if self.address_bytes == 1:
            # upper address bits live in device address for 24C04/08/16
            return (addr & 0xF8) == (self.base_address & 0xF8) or addr == self.base_address
        return addr == self.base_address
    def i2c_write(self, addr, data: bytes):
        self.faults.tick()
        if self.faults.nack_first > 0:
            self.faults.nack_first -= 1; raise DeviceError("I2C NACK (simulated busy)")
        if not self._dev_addr_ok(addr):
            raise DeviceError(f"I2C NACK at 0x{addr:02X}")
        if len(data) == 0:
            return  # ACK poll
        if self.address_bytes == 1:
            block = (addr & 0x07) if len(self.data) > 256 else 0
            self.pointer = (block << 8) | data[0]
            payload = data[1:]
        else:
            self.pointer = int.from_bytes(data[:2], "big") % len(self.data)
            payload = data[2:]
        if payload:
            page_base = self.pointer - (self.pointer % self.page_size)
            for i, byte in enumerate(payload):   # page wrap, as on real parts
                pos = page_base + ((self.pointer - page_base + i) % self.page_size)
                self.data[pos % len(self.data)] = byte
            self.pointer = (self.pointer + len(payload)) % len(self.data)
            self._busy = 1
    def i2c_read(self, addr, length):
        self.faults.tick()
        if not self._dev_addr_ok(addr):
            raise DeviceError(f"I2C NACK at 0x{addr:02X}")
        out = bytes(self.data[(self.pointer+i) % len(self.data)] for i in range(length))
        self.pointer = (self.pointer + length) % len(self.data)
        if self.faults.short_read and length > 1:
            out = out[:-1]
        return out

class SpiEepromModel:
    def __init__(self, capacity=32768, page_size=64, address_bytes=2,
                 initial=None, faults=None, write_busy_polls=3, stuck_busy=False):
        self.data = bytearray([0xFF])*capacity if initial is None else bytearray(initial)
        self.page_size, self.address_bytes = page_size, address_bytes
        self.wel = False
        self.faults = faults or Faults()
        self.write_busy_polls = write_busy_polls
        self.busy_polls = 0
        self.stuck_busy = stuck_busy
    def spi_transfer(self, write, read_len):
        self.faults.tick()
        if not write:
            return bytes([0xFF])*read_len
        op = write[0]
        if op == 0x05:
            busy = self.stuck_busy or self.busy_polls > 0
            if self.busy_polls > 0 and not self.stuck_busy:
                self.busy_polls -= 1
            status = (0x01 if busy else 0x00) | (0x02 if self.wel else 0x00)
            return bytes([status])*max(read_len, 1)
        if op == 0x06:
            if not (self.stuck_busy or self.busy_polls > 0):
                self.wel = True
            return b""
        if op == 0x04:
            self.wel = False
            return b""
        if op == 0x03:
            addr = int.from_bytes(write[1:1+self.address_bytes], "big") % len(self.data)
            return bytes(self.data[(addr+i) % len(self.data)] for i in range(read_len))
        if op == 0x02 and self.wel and not (self.stuck_busy or self.busy_polls > 0):
            addr = int.from_bytes(write[1:1+self.address_bytes], "big") % len(self.data)
            payload = write[1+self.address_bytes:]
            page_base = addr - (addr % self.page_size)
            for i, byte in enumerate(payload):
                self.data[page_base + ((addr-page_base+i) % self.page_size)] = byte
            self.wel = False
            self.busy_polls = self.write_busy_polls
            return b""
        return b""

class MicrowireModel:
    """93-series: start bit, 2-bit opcode, address, optional data."""
    def __init__(self, words=64, word_bits=16, address_bits=6, initial=None, faults=None):
        self.words, self.word_bits, self.address_bits = words, word_bits, address_bits
        mask = (1 << word_bits) - 1
        self.data = [mask]*words if initial is None else list(initial)
        self.write_enabled = False
        self.faults = faults or Faults()
        self.busy_polls = 0
        self.stuck_busy = False
    def wait_ready(self, timeout_ms=20):
        if self.stuck_busy:
            raise DeviceError("Microwire write-cycle busy timeout")
        deadline = __import__("time").monotonic() + timeout_ms / 1000.0
        while self.busy_polls > 0:
            self.busy_polls -= 1
            if __import__("time").monotonic() >= deadline:
                raise DeviceError("Microwire write-cycle busy timeout")
    def transfer(self, bits: str, read_bits: int = 0) -> int:
        """bits: '0'/'1' instruction+data stream. Returns read word if any."""
        self.faults.tick()
        if not bits.startswith("1") or len(bits) < 3 + self.address_bits:
            raise DeviceError("Microwire: bad start/opcode/address framing")
        opcode = bits[1:3]
        addr_bits = bits[3:3+self.address_bits]
        rest = bits[3+self.address_bits:]
        addr = int(addr_bits, 2) if addr_bits else 0
        if opcode == "10":      # READ: dummy zero bit followed by the word
            raw = self.data[addr % self.words]
            # A caller requesting only word_bits samples misses the dummy bit
            # and receives a one-bit-shifted value. The correct transfer asks
            # for word_bits+1 and masks off the leading dummy bit.
            return raw if read_bits >= self.word_bits + 1 else raw >> 1
        if opcode == "01":      # WRITE
            if self.busy_polls:
                return 0
            if self.write_enabled and len(rest) >= self.word_bits:
                self.data[addr % self.words] = int(rest[:self.word_bits], 2)
                self.busy_polls = 5
            return 0
        if opcode == "11":      # ERASE
            if self.busy_polls:
                return 0
            if self.write_enabled:
                self.data[addr % self.words] = (1 << self.word_bits) - 1
                self.busy_polls = 5
            return 0
        # opcode 00: sub-op in top two address bits
        sub = addr_bits[:2]
        if self.busy_polls and sub in ("10", "01"):
            return 0
        if sub == "11": self.write_enabled = True
        elif sub == "00": self.write_enabled = False
        elif sub == "10" and self.write_enabled:   # ERAL
            self.data = [(1 << self.word_bits)-1]*self.words
            self.busy_polls = 5
        elif sub == "01" and self.write_enabled and len(rest) >= self.word_bits:  # WRAL
            self.data = [int(rest[:self.word_bits], 2)]*self.words
            self.busy_polls = 5
        return 0

class IteEcModel:
    """IT8227E-256 eFlash array model behind an abstract page interface.

    This deliberately does NOT model DBGR register encodings for erase/program:
    that sequence is not established from public sources for this chip (see
    docs/PROGRESS.md blocker B-ITE-1). The host workflow is verified against
    this array interface; the firmware exposes gated raw DBGR register access
    so the sequence can be qualified on hardware without redesign.
    """
    def __init__(self, capacity=262144, chip_id=(0x82,0x27), chip_ver=0x01,
                 initial=None, faults=None):
        self.data = bytearray([0xFF])*capacity if initial is None else bytearray(initial)
        self.chip_id, self.chip_ver = chip_id, chip_ver
        self.faults = faults or Faults()
        self.erased = False
    def probe(self):
        self.faults.tick()
        return {"chipid1": self.chip_id[0], "chipid2": self.chip_id[1],
                "chipver": self.chip_ver, "capacity": len(self.data)}
    def read(self, addr, length):
        self.faults.tick()
        if addr < 0 or addr+length > len(self.data):
            raise DeviceError("ITE model: read out of range")
        out = bytes(self.data[addr:addr+length])
        if self.faults.short_read and length > 1: out = out[:-1]
        if self.faults.corrupt_read_at is not None and addr <= self.faults.corrupt_read_at < addr+length:
            b = bytearray(out); b[self.faults.corrupt_read_at-addr] ^= 0xFF; out = bytes(b)
        return out
    def erase_all(self):
        self.faults.tick()
        self.data[:] = bytes([0xFF])*len(self.data); self.erased = True
    def program(self, addr, payload: bytes):
        self.faults.tick()
        if addr < 0 or addr+len(payload) > len(self.data):
            raise DeviceError("ITE model: program out of range")
        for i, byte in enumerate(payload):
            self.data[addr+i] &= byte    # flash bits only clear
