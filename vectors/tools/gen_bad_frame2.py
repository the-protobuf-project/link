"""bad_input cases decided late: the control byte first (3.5 step 2), HELLO and OVERSIZE, short units, stream frames."""

import lk_pkt as P
from gen_bad_frame import SER, UDP
from gen_bad_lib import A, Raw, drop, probe_ack
from lk_out import count
from lk_pair import Pair
from lk_wire import cobs_encode, crc_with_prefix, hx, u32


def control_first(v):
    """Step 2: a wrong format is BAD_FORMAT whatever the type bits say, and step 2 comes before the CRC."""
    both = [bytes([0x70, 0x10, 0x00, 0x20, 0x01]), bytes([0xF0]), bytes([0xB3, 0x10, 0x00]),
            bytes([0xB0, 0x10, 0x00, 0x20])]
    for upto in ("open", "hello", None):
        t = upto or "closed"
        drop(v, "bad_format_with_bad_type_" + t, "3.1, 3.5 step 2: format 1, 2, 3 with type 3 is BAD_FORMAT, "
             "not BAD_TYPE", A, upto, both, dict(BAD_FORMAT=4, BAD_TYPE=0), probe_ack if upto == "open" else None)
    u = Pair("u", **UDP)
    drop(v, "bad_format_before_crc", "3.5 step 2 before step 3: a 1-byte or 2-byte unit with a wrong format is "
         "BAD_FORMAT, not CRC", u, "open", [Raw(b"\xF0"), Raw(b"\x70\x10")], dict(BAD_FORMAT=2, CRC=0), probe_ack)
    drop(v, "bad_type_before_crc", "3.5 step 2 before step 3: a 1-byte unit of type 3 is BAD_TYPE, not CRC", u,
         "open", [Raw(b"\x30"), Raw(b"\x3F\x10")], dict(BAD_TYPE=2, CRC=0), probe_ack)


def hello_oversize(v):
    """3.4, 3.5 step 4: a HELLO longer than own max_packet is OVERSIZE in every state; 20 bytes still pass."""
    h = Pair("h20", max_packet=20, names=3)
    long_, edge = h.hello_pr(0, 0) + bytes(3), h.hello_pr(0, 0) + bytes(2)
    assert len(long_) == 21 and len(edge) == 20
    ref = "3.4, 3.5 step 4: a 21-byte HELLO, own max_packet 20: "
    drop(v, "oversize_hello_in_hello", ref + "OVERSIZE, nothing is sent", h, "hello", [long_], dict(OVERSIZE=1, NOT_ESTABLISHED=0))
    drop(v, "oversize_hello_in_closed", ref + "OVERSIZE before the state", h, None, [long_],
         dict(OVERSIZE=1, NOT_ESTABLISHED=0))
    restart = P.hello(0x0BADF00D, h.nonce, 1, max_message=256, frag_window=4, names=3) + bytes(3)
    drop(v, "oversize_hello_in_open", ref + "OVERSIZE, not a restart", h,
         "open", [restart], dict(OVERSIZE=1, BAD_HELLO=0), probe_ack)
    v.case("hello_of_own_max_packet_accepted", "3.4, 3.5 step 4: a HELLO of exactly 20 bytes is accepted (the extra "
           "bytes are ignored) and answered", h,
           [v.run(h, "hello"), h.rx(edge), h.tx(h.hello_me(0, h.pr["nonce"])), "tx -", count(OVERSIZE=0),
            "state HELLO"])
    u = Pair("u20", max_packet=20, **UDP)
    drop(v, "oversize_hello_crc_binding", ref + "OVERSIZE, size after the trailer", u, "hello",
         [u.hello_pr(0, 0) + bytes(3)], dict(OVERSIZE=1, CRC=0))
    drop(v, "oversize_ack_packet", "3.5 step 4: a packet of any type: a 21-byte ACK (the bytes after its end are "
         "ignored) is OVERSIZE", Pair("s20b", max_packet=20, names=3), "open", [P.ack_final(1, 0, 0) + bytes(18)],
         dict(OVERSIZE=1, UNSOLICITED_ACK=0))


def short_units(v):
    """4.3, 3.5 step 3: a unit shorter than 5 bytes is a CRC drop in every state; 5 bytes are not."""
    u = Pair("u", **UDP)
    shorts = [Raw(b"\x10"), Raw(b"\x10\x10\x00\x20"), Raw(u.hello_pr(0, 0)[:4])]
    for upto, t in (("hello", "hello"), (None, "closed")):
        drop(v, "crc_short_unit_" + t, "3.5 step 3, 4.3: shorter than 5 bytes is CRC in every state, before the "
             "state is looked at (no stray HELLO)", u, upto, shorts, dict(CRC=3, NOT_ESTABLISHED=0, TRUNCATED=0))
        drop(v, "crc_unit_of_5_bytes_" + t, "3.5 step 3, 5: 5 bytes: trailer stripped, not compared; "
             "packet of 1 byte is TRUNCATED", u, upto, [Raw(b"\x10\x10\x00\x20\x01")],
             dict(CRC=0, TRUNCATED=1, NOT_ESTABLISHED=0))


def stream_frames(v):
    """4.4: a frame of exactly Fmax in chunks, the 00 in front of a frame, a decode longer than the packet."""
    s20 = Pair("s20", boundaries=0, integrity=0, ordered=1, reliable=0, max_packet=20, mtu=20, names=3)
    exact = cobs_encode(b"\x30" + bytes(range(1, 20)) + b"\xaa" * 4) + b"\x00"
    assert len(exact) == 26
    v.case("frame_fmax_exact_in_chunks", "4.4: a frame of exactly Fmax = 25 bytes is legal, whatever the chunks", s20,
           ["rx " + hx(exact[:20]), "rx " + hx(exact[20:]), count(FRAME_TOO_LONG=0, BAD_TYPE=1, PACKETS_IN=1), "tx -",
            "state CLOSED"])
    s = Pair("s", **SER)
    data = P.data(1, 0, 0, P.h_publish(32) + b"\x01", True)
    v.case("empty_frame_leading_zero", "4.4: the 00 in front of a frame is an empty frame (not a unit of PACKETS_IN); "
           "the frame after it is handled", s,
           [s.rx(data, lead=True), count(EMPTY_FRAME=1, NOT_ESTABLISHED=1, PACKETS_IN=1), "tx -", "state CLOSED"])
    s251 = Pair("s251", boundaries=0, integrity=0, ordered=1, reliable=0, max_packet=251, mtu=251, names=3)
    packet = bytes(252)
    content = packet + u32(crc_with_prefix(bytes(8), packet))
    frame = cobs_encode(content)
    assert len(frame) == 257, "n = 255, Fmax = 257: the frame fits and decodes to 256 bytes"
    v.case("oversize_stream_decode_longer_than_n", "4.4: n = 255, Fmax = 257: the frame decodes to 256 bytes "
           "(more than n needs n >= 255): OVERSIZE", s251,
           ["rx " + hx(frame + b"\x00"), count(OVERSIZE=1, CRC=0, COBS=0, FRAME_TOO_LONG=0, NOT_ESTABLISHED=0, PACKETS_IN=1),
            "tx -", "state CLOSED"])
