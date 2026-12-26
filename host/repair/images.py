"""Image handling: hashing, diff/edit preview, Intel HEX, range planning."""
from __future__ import annotations
import hashlib
from .errors import ProfileError

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def check_range(capacity: int, offset: int, length: int, what="range"):
    if offset < 0 or length < 0 or offset + length > capacity:
        raise ProfileError(
            f"{what} offset={offset} length={length} exceeds capacity {capacity}")

def check_image_size(image: bytes, capacity: int, offset: int = 0, allow_partial=False):
    check_range(capacity, offset, len(image), "image")
    if not allow_partial and offset == 0 and len(image) != capacity:
        raise ProfileError(
            f"image size {len(image)} != device capacity {capacity}; "
            "pass allow_partial/range explicitly for a partial image")

def diff_ranges(a: bytes, b: bytes, merge_gap=16):
    """Return [(offset, length)] where a and b differ (edit/diff preview)."""
    n = max(len(a), len(b))
    ranges, start = [], None
    for i in range(n):
        differ = (a[i] if i < len(a) else None) != (b[i] if i < len(b) else None)
        if differ and start is None:
            start = i
        if not differ and start is not None:
            if ranges and start - (ranges[-1][0] + ranges[-1][1]) <= merge_gap:
                ranges[-1] = (ranges[-1][0], i - ranges[-1][0])
            else:
                ranges.append((start, i - start))
            start = None
    if start is not None:
        ranges.append((start, n - start))
    return ranges

def hexdump(data: bytes, base=0, width=16) -> str:
    lines = []
    for i in range(0, len(data), width):
        chunk = data[i:i+width]
        hexs = " ".join(f"{b:02X}" for b in chunk)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{base+i:08X}  {hexs:<{width*3}}  {text}")
    return "\n".join(lines)

def apply_edit(image: bytes, offset: int, patch: bytes) -> bytes:
    check_range(len(image), offset, len(patch), "edit")
    out = bytearray(image); out[offset:offset+len(patch)] = patch
    return bytes(out)

def preserve_ranges(new_image: bytes, original: bytes, ranges,
                    image_offset: int = 0) -> bytes:
    """Copy device-specific regions (serials, calibration) from the original
    into the intended image before programming.

    Ranges are device-absolute offsets. ``image_offset`` is the device offset
    at which ``new_image`` will be programmed, so a range at device offset
    ``o`` lands at ``o - image_offset`` in the image and is read from ``o``
    in the (full-capacity) original. Ranges outside the image span are
    refused rather than silently preserving the wrong bytes."""
    out = bytearray(new_image)
    for offset, length in ranges:
        check_range(len(original), offset, length, "preserve")
        check_range(len(out), offset - image_offset, length, "preserve")
        start = offset - image_offset
        out[start:start+length] = original[offset:offset+length]
    return bytes(out)

def parse_intel_hex(text: str) -> tuple[int, bytes]:
    """Minimal Intel HEX reader (data + extended linear address records).
    Returns (base_address, image). Gaps are filled with 0xFF."""
    base, segments = 0, {}
    upper = 0
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if not line.startswith(":"):
            raise ProfileError(f"intel hex line {lineno}: missing ':'")
        try:
            rec = bytes.fromhex(line[1:])
        except ValueError:
            raise ProfileError(f"intel hex line {lineno}: bad hex")
        if len(rec) < 5 or (sum(rec) & 0xFF) != 0:
            raise ProfileError(f"intel hex line {lineno}: bad checksum/length")
        count, addr, rtype = rec[0], int.from_bytes(rec[1:3], "big"), rec[3]
        data = rec[4:4+count]
        if rtype == 0x00:
            for i, b in enumerate(data):
                segments[upper + addr + i] = b
        elif rtype == 0x01:
            break
        elif rtype == 0x04:
            upper = int.from_bytes(data, "big") << 16
        elif rtype == 0x02:
            upper = int.from_bytes(data, "big") << 4
    if not segments:
        return 0, b""
    lo, hi = min(segments), max(segments)
    image = bytes(segments.get(a, 0xFF) for a in range(lo, hi+1))
    return lo, image

def parse_edid(data: bytes) -> dict:
    """Validate a 128-byte EDID block (display EEPROM workflow)."""
    if len(data) < 128:
        raise ProfileError("EDID block shorter than 128 bytes")
    block = data[:128]
    header_ok = block[:8] == bytes([0,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0])
    checksum_ok = (sum(block) & 0xFF) == 0
    mfr = int.from_bytes(block[8:10], "big")
    name = "".join(chr(((mfr >> s) & 0x1F) + 64) for s in (10, 5, 0))
    return {"header_ok": header_ok, "checksum_ok": checksum_ok,
            "manufacturer": name, "product": int.from_bytes(block[10:12], "little"),
            "extensions": block[126]}
