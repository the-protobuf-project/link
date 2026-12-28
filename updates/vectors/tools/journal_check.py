"""The check of journal.vec: every CRC and every reading of a cell, computed again with zlib and code written here."""
import zlib

from vecio import fail, lines, unhex


def reading(cell):
    """The reading of a cell of 96 bytes, written here from journal.md section 2: empty, torn or valid with the fields."""
    if cell[:4] != b"UPJR":
        return ["empty"]
    if zlib.crc32(cell[:92]) != int.from_bytes(cell[92:], "little"):
        return ["torn"]
    u = lambda o: str(int.from_bytes(cell[o:o + 4], "little"))
    ver = lambda o: f"{cell[o]}.{cell[o + 1]}.{int.from_bytes(cell[o + 2:o + 4], 'little')}.{int.from_bytes(cell[o + 4:o + 8], 'little')}"
    return ["valid", "seq=" + u(4), "attempt_id=" + u(8), f"layout={cell[12]}", f"state={cell[13]}", f"reason={cell[14]}", f"slot={cell[15]}",
            "offset=" + u(16), "size=" + u(20), "image_digest=" + cell[24:56].hex().upper(), "to_version=" + ver(56), "from_version=" + ver(64),
            "security_version=" + u(72), "uptime_s=" + u(76), "flags=" + u(80), "security_floor=" + u(84), "image_tag=" + cell[88:92].hex().upper()]


def check_journal():
    """Computes every CRC and every reading again; returns the counts."""
    n = 0
    for verb, nm, kv, res in lines("journal.vec"):
        n += verb in ("crc", "read", "newer")
        if verb == "crc" and res != ["%08X" % zlib.crc32(unhex(kv["data"]))]:
            fail(f"{nm}: crc differs from zlib: {res}")
        if verb == "read" and res != reading(unhex(kv["cell"])):
            fail(f"{nm}: reading differs: {res[:1]}")
        if verb == "newer":
            d = (int(kv["a"]) - int(kv["b"])) % 2**32
            if res != ["A" if 0 < d < 2**31 else "B"]:
                fail(f"{nm}: newer differs")
    return n
