"""Checks of the helpers against the bytes printed in the spec (sections 4.4, 15 and 16).

A failure here is a finding about the spec or the helpers; it is never adjusted away.
"""

import hashlib
import zlib

import lk_pkt as P
from lk_pair import SCHEMA, Pair
from lk_wire import cobs_decode, cobs_encode, crc32, crc_with_prefix, hx, u32, unhx

X1 = unhx("10 10 07 20 08 CC 21 10 90 1C")
X2_REQ = unhx("12 21 00 21 01 00 88 27 08 D0 0F")
HELLOS = [
    "00 11 44 33 22 11 00 00 00 00 F4 00 00 04 08 01 03 00",
    "00 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 01 03 00",
    "01 11 44 33 22 11 D4 C3 B2 A1 F4 00 00 04 08 01 03 00",
    "01 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 01 03 00",
]
SETUP1 = "12 00 00 01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03 01 01"


def eq(got, want, what):
    """Assert that bytes got equal the spec text want."""
    want = unhx(want) if isinstance(want, str) else want
    assert got == want, "%s: got %s, spec says %s" % (what, hx(got), hx(want))


def check_crc_cobs():
    """Section 4.3, 4.4, 15 and X1, X5: CRC values, COBS table, frames."""
    assert crc32(b"123456789") == 0xCBF43926 == zlib.crc32(b"123456789")
    p = u32(0xA1B2C3D4) + u32(0x11223344)
    assert crc_with_prefix(p, X1) == 0x21C6D121
    eq(P.frame(X1 + u32(0x21C6D121)), "0F 10 10 07 20 08 CC 21 10 90 1C 21 D1 C6 21 00", "X1 frame")
    assert crc_with_prefix(u32(4) + u32(2), X1) == 0x62951533
    assert crc_with_prefix(u32(5) + u32(3), X1) == 0x10C842A4
    ref = u32(0x11223344) + u32(0xA1B2C3D4)
    assert crc_with_prefix(ref, X2_REQ) == 0xE3474C81
    assert crc_with_prefix(ref[4:] + ref[:4], X2_REQ) == 0x0E55CEEA
    h = unhx(HELLOS[0])
    assert crc_with_prefix(bytes(8), h) == 0x3CEFF398
    eq(P.frame(h + u32(0x3CEFF398)),
       "01 06 11 44 33 22 11 01 01 01 02 F4 01 05 04 08 01 03 05 98 F3 EF 3C 00", "X5 frame")
    rows = [("00", "01 01"), ("00 00", "01 01 01"), ("00 11 00", "01 02 11 01"),
            ("11 22 00 33", "03 11 22 02 33"), ("11 22 33 44", "05 11 22 33 44"),
            ("11 00 00 00", "02 11 01 01 01")]
    for i, o in rows:
        eq(cobs_encode(unhx(i)), o, "COBS " + i)
        eq(cobs_decode(unhx(o)), i, "COBS decode " + o)
    r254, r255 = bytes(range(1, 255)), bytes(range(1, 256))
    eq(cobs_encode(r254), b"\xff" + r254, "COBS 254 bytes")
    eq(cobs_encode(r255), b"\xff" + r255[:254] + b"\x02\xff", "COBS 255 bytes")


def check_session():
    """X2, X3, X4, X7 and section 15: packets of the examples."""
    a, b = Pair("a", names=3), Pair("b", role="B", names=3)
    got = [a.hello_me(0, 0), b.hello_me(0, a.nonce), a.hello_me(1, b.nonce), b.hello_me(1, a.nonce)]
    for i, (g, w) in enumerate(zip(got, HELLOS)):
        eq(g, w, "X3 HELLO %d" % (i + 1))
    eq(a.setup_packets("me")[0], SETUP1, "X3 SETUP (A)")
    eq(b.setup_packets("me")[0], SETUP1, "X3 SETUP (B)")
    eq(P.ack_final(0, 0, 0), "20 00 00", "X3 ACK")
    req = P.split(2, P.REQUEST, 0, P.h_request(33, 1, 5000), unhx("08 D0 0F"), 20, True)
    eq(req[0], X2_REQ, "X2 REQUEST")
    eq(P.ack_final(2, 0, 0), "20 20 00", "X2 ACK")
    eq(P.split(2, P.REPLY, 0, P.h_reply(1, 0), unhx("08 D0 0F"), 20, True)[0],
       "12 22 00 01 00 00 08 D0 0F", "X2 REPLY")
    pk = P.split(3, P.PUBLISH, 0, P.h_publish(35), bytes(range(40)), 20, True)
    for g, w in zip(pk, ["13 30 00 00 28 23 00 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D",
                         "13 30 00 0E 0E 0F 10 11 12 13 14 15 16 17 18 19 1A 1B 1C 1D",
                         "13 30 00 1E 1E 1F 20 21 22 23 24 25 26 27"]):
        eq(g, w, "X4 packet")
    eq(P.ack_progress(3, 0, 14), "21 30 00 0E", "X4 progress ACK")
    eq(P.ack_progress(3, 0, 30), "21 30 00 1E", "X4 progress ACK 2")
    eq(P.ack_final(3, 1, 0), "20 31 00", "section 15 BUSY ACK")
    eq(P.data(1, 0, 255, P.h_publish(32) + b"\x01", True), "12 10 FF 20 01", "section 15 duplicate")
    s = P.setup_payload(3, 0x14BBBE7F, SCHEMA, [1, 4])
    eq(s, "01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03 02 01 04", "X7 payload")
    x7 = P.split(0, P.SETUP, 0, b"", s, 20, True)
    eq(x7[0], "13 00 00 00 12 01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03", "X7 packet 1")
    eq(x7[1], "13 00 00 0F 02 01 04", "X7 packet 2")
    assert len(x7) == 2


def offsets(pkts):
    """Offsets of the fragments of one message (varint at byte 3); [0] for a whole packet."""
    out = []
    for p in pkts:
        o, shift, i = 0, 0, 3
        while p[0] & 1:
            o |= (p[i] & 0x7F) << shift
            shift += 7
            i += 1
            if not p[i - 1] & 0x80:
                break
        out.append(o)
    return out


def check_x6():
    """X6: header sizes and the packet counts of a 1024-byte transfer."""
    h = P.h_publish(32)
    assert len(P.data(1, 0, 0, h)) == 4 and len(P.data(1, 0, 0, P.h_publish(200))) == 5
    for dl, n in ((100, 7), (5000, 8), (20000, 9)):
        assert len(P.data(2, 1, 0, P.h_request(33, 1, dl))) == n
    assert len(P.data(2, 2, 0, P.h_reply(1, 0))) == 6 and len(P.data(2, 3, 0, P.h_cancel(1))) == 5
    pl = bytes(i % 256 for i in range(1024))
    for size, want in ((20, (68, 334, 13, 13)), (244, (5, 27, 237, 70)), (1396, (1, 4, 1024, 1024))):
        pk = P.split(3, 0, 0, h, pl, size, True)
        offs = offsets(pk) + [1024]
        pay = [b - a for a, b in zip(offs, offs[1:])]
        got = (len(pk), sum(len(p) for p in pk) - 1024, pay[0], pay[-1])
        assert got == want, (size, got, want)


def check_digests():
    """generator.md 5.3: d(k) from the informative construction of spec 9.3."""
    texts = ["32|topic|acme.thermo.v1.Thermometer.Reading|acme.thermo.v1.Reading|google.protobuf.Empty",
             "33|call|acme.thermo.v1.Thermometer.SetInterval|acme.thermo.v1.SetIntervalRequest|"
             "acme.thermo.v1.SetIntervalResponse",
             "34|call|acme.thermo.v1.Thermometer.Reset|google.protobuf.Empty|google.protobuf.Empty"]
    d, out = bytes(4), []
    for t in texts:
        entry = hashlib.sha256(t.encode()).digest()[:4]
        d = hashlib.sha256(d + entry).digest()[:4]
        out.append(int.from_bytes(d, "little"))
    assert out == [0x09E263A3, 0x38EFEE64, 0x14BBBE7F], [hex(x) for x in out]
    schema = "M|acme.thermo.v1.Reading\nF|1|singular|sint32|||\nF|2|singular|uint32|||\n" \
             "M|acme.thermo.v1.SetIntervalRequest\nF|1|singular|uint32|||\n" \
             "M|acme.thermo.v1.SetIntervalResponse\nF|1|singular|uint32|||\nM|google.protobuf.Empty\n"
    assert int.from_bytes(hashlib.sha256(schema.encode()).digest()[:4], "little") == 0xBCA9AFE5


def run():
    """Run every check; raises AssertionError at the first difference."""
    import lk_strm_check  # the streaming block: its own checks are in lk_strm_check.py
    lk_strm_check.run()
    check_crc_cobs()
    check_session()
    check_x6()
    check_digests()
    # --- security (vsec): the helpers of lk_seal against spec 10.10 ---
    import lk_seal_check
    lk_seal_check.run()
