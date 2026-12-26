"""bad_input cases of steps 1 to 4 of spec 3.5: framing, control byte, CRC, size."""

import lk_pkt as P
from gen_bad_lib import A, Raw, drop, probe_ack, pub
from lk_out import count, got_msg
from lk_pair import Pair
from lk_wire import cobs_encode, crc_with_prefix, hx, u32

SER = dict(boundaries=0, integrity=0, ordered=1, reliable=0, names=3)
UDP = dict(boundaries=1, integrity=0, ordered=0, reliable=0, mtu=24, names=3)


def deframe(v):
    """Step 1: EMPTY_FRAME, COBS, FRAME_TOO_LONG; the stream cases run in CLOSED (no tx needed)."""
    drop(v, "empty_unit_open", "3.5 step 1: a unit of zero length", A, "open", [b""], dict(EMPTY_FRAME=1), probe_ack)
    drop(v, "empty_unit_hello", "3.5 step 1 and 5: no stray HELLO for a unit that fails; an empty unit is not "
         "counted in PACKETS_IN (3.6)", A, "hello", [b""], dict(EMPTY_FRAME=1, PACKETS_IN=0))
    s = Pair("s", **SER)
    for name, raw, n in (("one", "00", 1), ("two", "0000", 2)):
        v.case("empty_frame_stream_" + name, "3.5 step 1, 4.4: 00 after 00 is an empty frame", s,
               ["rx " + raw, count(EMPTY_FRAME=n, PACKETS_IN=0), "tx -", "state CLOSED"])
    for name, raw in (("cut", "0200"), ("short_run", "05112200"), ("short_ff", "FF010200")):
        v.case("cobs_error_" + name, "4.4 decoder: fewer than c-1 bytes remain; not handed to 3.5, not in PACKETS_IN (3.6)", s,
               ["rx " + raw, count(COBS=1, PACKETS_IN=0), "tx -", "state CLOSED"])
    v.case("empty_frame_cobs_01", "3.5 step 1, 4.4: the frame 01 decodes to zero bytes: an empty unit (EMPTY_FRAME, not COBS; "
           "not in PACKETS_IN)", s, ["rx 0100", count(EMPTY_FRAME=1, COBS=0, PACKETS_IN=0), "tx -", "state CLOSED"])
    v.case("empty_frame_cobs_01_and_00", "3.5 step 1, 4.4: 01 00, 00 and 01 00 are three empty units; none in PACKETS_IN", s,
           ["rx 0100", "rx 00", "rx 0100", count(EMPTY_FRAME=3, COBS=0, PACKETS_IN=0, NOT_ESTABLISHED=0), "tx -",
            "state CLOSED"])
    v.case("empty_frame_cobs_01_then_frame", "4.4: after the frame 01 the next frame is read: DATA in CLOSED is NOT_ESTABLISHED, "
           "counted once in PACKETS_IN", s,
           ["rx 0100", s.rx(pub(0, True)), count(EMPTY_FRAME=1, NOT_ESTABLISHED=1, COBS=0, PACKETS_IN=1), "tx -",
            "state CLOSED"])
    s20 = Pair("s20", boundaries=0, integrity=0, ordered=1, reliable=0, max_packet=20, mtu=20, names=3)
    long26, last = b"\x11" * 26, cobs_encode(b"\x30" + bytes(range(1, 20)) + b"\xaa" * 4)
    assert len(last) == 25
    v.case("frame_too_long_resync", "4.4: Fmax is 25 for max_packet 20 with CRC; 26 bytes overflow (not in PACKETS_IN), 00 resyncs", s20,
           ["rx " + hx(long26 + b"\x00"), count(FRAME_TOO_LONG=1, PACKETS_IN=0), "rx " + hx(last + b"\x00"),
            count(FRAME_TOO_LONG=1, BAD_TYPE=1, PACKETS_IN=1), "tx -", "state CLOSED"])
    v.case("frame_too_long_chunks", "4.4: bytes after the overflow are discarded up to the next 00", s20,
           ["rx " + hx(long26[:20]), "rx " + hx(long26[:10]), "rx " + hx(b"\x00"), count(FRAME_TOO_LONG=1, PACKETS_IN=0),
            "tx -", "state CLOSED"])


def control(v):
    """Step 2: format and type; they come before the CRC and in every state."""
    fmt = [bytes([0x50, 0x10, 0x00, 0x20, 0x01]), bytes([0x41]) + A.hello_pr(0, 0)[1:],
           bytes([0x90, 0x10, 0x00, 0x20, 0x01]), bytes([0xE0, 0x10, 0x00])]
    typ = [bytes([0x30, 0x10, 0x00, 0x20, 0x01]), bytes([0x3F, 0x10, 0x00]), bytes([0x30])]
    for upto in ("open", "hello", None):
        t = upto or "closed"
        drop(v, "bad_format_" + t, "3.5 step 2: format other than 0", A, upto, fmt, dict(BAD_FORMAT=4),
             probe_ack if upto == "open" else None)
        drop(v, "bad_type_" + t, "3.5 step 2: type 3 is reserved", A, upto, typ, dict(BAD_TYPE=3),
             probe_ack if upto == "open" else None)


def crc(v):
    """Step 3: the CRC trailer on a datagram binding without integrity."""
    u = Pair("u", **UDP)
    good = u.wire(pub(0, True), False)
    flip = Raw(good[:-1] + bytes([good[-1] ^ 1]))
    ack = u.wire(P.ack_final(1, 0, 0), False)
    drop(v, "crc_bad_data", "3.5 step 3, 4.3: one flipped bit in the trailer of DATA", u, "open", [flip],
         dict(CRC=1), probe_ack)
    drop(v, "crc_bad_ack", "3.5 step 3, 4.3: one flipped bit in the trailer of an ACK", u, "open",
         [Raw(ack[:-1] + bytes([ack[-1] ^ 1]))], dict(CRC=1), probe_ack)
    drop(v, "crc_short_unit", "4.3: a unit shorter than 5 bytes is a CRC drop", u, "open",
         [Raw(b"\x10"), Raw(b"\x10\x10\x00\x20")], dict(CRC=2), probe_ack)
    drop(v, "crc_ok_then_truncated", "3.5 step 3 then 5: a valid CRC over 1 byte, then TRUNCATED", u, "open",
         [b"\x10"], dict(CRC=0, TRUNCATED=1), probe_ack)
    h = u.hello_pr(0, 0)
    badh = Raw(h + u32(0x0BADF00D))
    drop(v, "crc_bad_hello", "4.3: HELLO is checked with the zero prefix in every state", u, "hello", [badh],
         dict(CRC=1))
    dataprefix = Raw(h + u32(crc_with_prefix(u32(u.pr["nonce"]) + u32(u.nonce), h)))
    drop(v, "crc_hello_with_nonce_prefix", "4.3: a HELLO whose CRC used the nonce prefix fails", u, "hello",
         [dataprefix], dict(CRC=1))
    junk = Raw(good[:-4] + b"\xff" * 4)
    v.case("crc_data_in_hello_not_compared", "3.5 step 3, 4.3: DATA in HELLO is not compared; stray rule sends a HELLO",
           u, [v.run(u, "hello"), "rx " + hx(junk), count(CRC=0, NOT_ESTABLISHED=1), u.tx(u.hello_me(0, 0)),
               "tx -", "state HELLO"])
    drop(v, "crc_data_in_closed", "4.3: the trailer is stripped, not compared, in CLOSED", u, None, [junk],
         dict(CRC=0, NOT_ESTABLISHED=1))
    req = P.split(2, P.REQUEST, 0, P.h_request(33, 1, 5000), bytes.fromhex("08D00F"), 20, True)[0]
    sent = u.wire(req, True)
    assert sent[-4:] == bytes.fromhex("814C47E3"), "section 15: CRC of the X2 REQUEST is 0xE3474C81"
    v.case("crc_reflected_packet", "15 reflected packet: A's own REQUEST comes back; the prefix is swapped", u,
           [v.run(u, "open"), "call ch=2 id=33 deadline=5000 payload=08D00F -> OK call=1", "tx " + hx(sent),
            "rx " + hx(sent), count(CRC=1), "tx -", "state OPEN"])
    o = Pair("u35", nonce=3, peer=dict(nonce=5), **UDP)
    x1 = P.data(1, 0, 7, P.h_publish(32) + bytes.fromhex("08CC2110901C"))
    old = x1 + bytes.fromhex("33159562")
    assert o.wire(x1, False)[-4:] == bytes.fromhex("A442C810"), "section 15: session 2 CRC is 0x10C842A4"
    v.case("crc_old_session", "15 duplicate after a reconnect: nonces A=3, B=5 against a packet of A=2, B=4", o,
           [v.run(o, "open"), "rx " + hx(old), count(CRC=1), "tx -", "state OPEN", o.rx(x1),
            got_msg(1, 32, 0, bytes.fromhex("08CC2110901C")), count(CRC=1), "tx -"])
    o2 = Pair("us", max_packet=20, **UDP)
    p21 = pub(0, False, payload=bytes(17))
    assert len(p21) == 21
    ok21 = o2.wire(p21, False)
    drop(v, "crc_before_oversize", "3.5 steps 3 and 4: a bad trailer is a CRC drop, a good one OVERSIZE", o2,
         "open", [Raw(ok21[:-1] + bytes([ok21[-1] ^ 1])), p21], dict(CRC=1, OVERSIZE=1), probe_ack)


def size(v):
    """Step 4: a packet longer than own max_packet (boundary: exactly 20 is accepted)."""
    s = Pair("s20b", max_packet=20, names=3)
    v.case("oversize_boundary", "3.5 step 4: 21 bytes with max_packet 20 is OVERSIZE; 20 bytes is delivered", s,
           [v.run(s, "open"), s.rx(pub(0, False, payload=bytes(17))), count(OVERSIZE=1), "tx -",
            s.rx(pub(0, False, payload=bytes(16))), got_msg(1, 32, 0, bytes(16)), count(OVERSIZE=1), "tx -",
            "state OPEN"])
    drop(v, "oversize_ack", "3.5 step 4: an acknowledged 21-byte packet is dropped, not answered", s, "open",
         [pub(0, True, payload=bytes(17))], dict(OVERSIZE=1), probe_ack)
