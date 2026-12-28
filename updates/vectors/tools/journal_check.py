"""The check of journal.vec: every CRC and every reading of a cell, computed again with zlib and code written here."""
import zlib

from vecio import fail, lines, unhex


def reading(cell):
    """The reading of a cell of 96 bytes, written here from journal.md section 2: empty, torn or valid with the fields."""
    if cell[:4] != b"UPJR":
        return ["empty"]
    if zlib.crc32(cell[:92]) != int.from_bytes(cell[92:], "little") or cell[12] == 0:  # layout 0 was never written
        return ["torn"]
    u = lambda o: str(int.from_bytes(cell[o:o + 4], "little"))
    ver = lambda o: f"{cell[o]}.{cell[o + 1]}.{int.from_bytes(cell[o + 2:o + 4], 'little')}.{int.from_bytes(cell[o + 4:o + 8], 'little')}"
    return ["valid", "seq=" + u(4), "attempt_id=" + u(8), f"layout={cell[12]}", f"state={cell[13]}", f"reason={cell[14]}", f"slot={cell[15]}",
            "offset=" + u(16), "size=" + u(20), "image_digest=" + cell[24:56].hex().upper(), "to_version=" + ver(56), "from_version=" + ver(64),
            "security_version=" + u(72), "uptime_s=" + u(76), "flags=" + u(80), "security_floor=" + u(84), "image_tag=" + cell[88:92].hex().upper()]


def newer(a, b):
    """A, B or NEITHER from the rule of journal.md section 2: a - b modulo 2^32 is 1 to 2^31 - 1 for A; 0 and 2^31 are NEITHER."""
    d = (a - b) % 2**32
    return "NEITHER" if d in (0, 2**31) else "A" if d < 2**31 else "B"


def newest(cells):
    """seq=N for the valid record newer than every other, none for no valid record, damaged for no such record."""
    valid = []
    for c in cells:
        if reading(c)[0] == "valid" and c not in valid:
            valid.append(c)
    seq = lambda c: int.from_bytes(c[4:8], "little")
    for c in valid:
        if all(c is d or newer(seq(c), seq(d)) == "A" for d in valid):
            return f"seq={seq(c)}"
    return "none" if not valid else "damaged"


def effective(cell):
    """The state and reason the core works with: a state outside 2 to 10 is FAILED (10) with STORE_ERROR (25)."""
    return ["state=10", "reason=25"] if not 2 <= cell[13] <= 10 else [f"state={cell[13]}", f"reason={cell[14]}"]


def check_journal():
    """Computes every CRC and every reading again; returns the counts."""
    n = 0
    for verb, nm, kv, res in lines("journal.vec"):
        n += verb in ("crc", "read", "newer", "newest", "effective")
        if verb == "crc" and res != ["%08X" % zlib.crc32(unhex(kv["data"]))]:
            fail(f"{nm}: crc differs from zlib: {res}")
        if verb == "read" and res != reading(unhex(kv["cell"])):
            fail(f"{nm}: reading differs: {res[:1]}")
        if verb == "newer":
            if res != [newer(int(kv["a"]), int(kv["b"]))]:
                fail(f"{nm}: newer differs")
        if verb == "newest" and res != [newest([unhex(x) for x in kv["cells"].split(",")])]:
            fail(f"{nm}: newest differs: {res}")
        if verb == "effective" and res != effective(unhex(kv["cell"])):
            fail(f"{nm}: effective differs: {res}")
    return n
