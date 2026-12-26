"""Byte helpers of the Link vectors, written from spec sections 1, 4.3 and 4.4.

Hex text, varints, little-endian integers, CRC-32/ISO-HDLC and COBS.
Nothing here reads a runtime; every rule is the one of the specification.
"""


def hx(data):
    """Return data as upper-case hex, or "-" when it is empty (a linkvec byte string)."""
    return bytes(data).hex().upper() or "-"


def unhx(text):
    """Parse hex as the spec writes it (spaces allowed, "-" is empty) into bytes."""
    t = text.replace(" ", "")
    return b"" if t in ("", "-") else bytes.fromhex(t)


def varint(n):
    """Return n as a minimal unsigned LEB128 varint (spec section 1)."""
    out = bytearray()
    while True:
        low = n & 0x7F
        n >>= 7
        if n:
            out.append(low | 0x80)
        else:
            out.append(low)
            return bytes(out)


def u16(n):
    """Return n as 2 bytes, little-endian."""
    return n.to_bytes(2, "little")


def u32(n):
    """Return n as 4 bytes, little-endian."""
    return n.to_bytes(4, "little")


def crc_engine(data, poly, init, xorout, width=32):
    """Compute a reflected (refin, refout true) CRC from its parameters (spec 4.3)."""
    rpoly = int(format(poly, "0%db" % width)[::-1], 2)
    reg = init
    for byte in data:
        reg ^= byte
        for _ in range(8):
            reg = (reg >> 1) ^ (rpoly if reg & 1 else 0)
    return reg ^ xorout


def crc32(data):
    """CRC-32/ISO-HDLC of data: poly 04C11DB7, init and xorout FFFFFFFF, reflected."""
    return crc_engine(data, 0x04C11DB7, 0xFFFFFFFF, 0xFFFFFFFF)


def crc_with_prefix(prefix, packet):
    """CRC of an 8-byte prefix (never sent) followed by the packet bytes."""
    return crc32(prefix + packet)


def cobs_encode(d):
    """Canonical COBS encoder of spec section 4.4 (no delimiter)."""
    out = bytearray()
    i, n = 0, len(d)
    while True:
        j = i
        while j < n and d[j] != 0 and j - i < 254:
            j += 1
        run = d[i:j]
        out.append(len(run) + 1)
        out += run
        if len(run) == 254:
            i = j
            if i == n:
                break
        elif j < n and d[j] == 0:
            i = j + 1
        else:
            break
    return bytes(out)


def cobs_decode(e):
    """COBS decoder of spec section 4.4; raises ValueError where the spec says error (a 00 anywhere is one)."""
    out = bytearray()
    i, n = 0, len(e)
    while i < n:
        c = e[i]
        i += 1
        if c == 0 or n - i < c - 1:
            raise ValueError("COBS")
        if 0 in e[i:i + c - 1]:
            raise ValueError("COBS: 00 inside a block")
        out += e[i:i + c - 1]
        i += c - 1
        if c < 255 and i < n:
            out.append(0)
    return bytes(out)
