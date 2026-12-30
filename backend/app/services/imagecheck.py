"""Structural checks for an uploaded product photo (no image library: header, size and end-marker checks).
This is NOT a full decode; the browser already re-encodes the photo, and the app only ever shows it in an <img>."""
import struct

MAX_SIDE = 2000


def image_dimensions(kind: str, raw: bytes) -> tuple[int, int]:
    """Returns (width, height) or raises ValueError when the structure is not a complete image of that kind."""
    if kind == "png":
        if raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR" or len(raw) < 33:
            raise ValueError("bad png header")
        if raw[-12:] != b"\x00\x00\x00\x00IEND\xaeB`\x82":
            raise ValueError("png is truncated")
        return struct.unpack(">II", raw[16:24])
    if kind == "jpeg":
        if raw[:3] != b"\xff\xd8\xff" or raw[-2:] != b"\xff\xd9":
            raise ValueError("jpeg is truncated or invalid")
        i = 2
        while i + 9 < len(raw):
            if raw[i] != 0xFF:
                raise ValueError("bad jpeg marker")
            m = raw[i + 1]
            if m == 0xFF:
                i += 1
                continue
            if m in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", raw[i + 5:i + 9])
                return w, h
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                i += 2
                continue
            i += 2 + struct.unpack(">H", raw[i + 2:i + 4])[0]
        raise ValueError("jpeg has no frame header")
    if kind == "webp":
        if raw[:4] != b"RIFF" or raw[8:12] != b"WEBP" or struct.unpack("<I", raw[4:8])[0] + 8 != len(raw):
            raise ValueError("webp is truncated or invalid")
        c = raw[12:16]
        if c == b"VP8 " and len(raw) >= 30:
            w, h = struct.unpack("<HH", raw[26:30]); return w & 0x3FFF, h & 0x3FFF
        if c == b"VP8L" and len(raw) >= 25:
            b = struct.unpack("<I", raw[21:25])[0]; return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
        if c == b"VP8X" and len(raw) >= 30:
            return int.from_bytes(raw[24:27], "little") + 1, int.from_bytes(raw[27:30], "little") + 1
        raise ValueError("unknown webp")
    raise ValueError("unsupported")
