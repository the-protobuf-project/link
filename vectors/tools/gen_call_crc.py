"""Generator of vectors/crc_binding.linkvec: the CRC trailer on a binding with boundaries=1 integrity=0 ordered=0
reliable=0 (spec 4.3, 15, 3.5 steps 1 to 4). Run: python3 -I vectors/tools/gen_call_crc.py [--check]."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_call_crc2  # noqa: E402
import gen_call_lib  # noqa: E402
import lk_pkt as P  # noqa: E402
from gen_rel_vec import NVec  # noqa: E402
from lk_out import count, got_msg, got_res, publish  # noqa: E402
from lk_pair import Pair  # noqa: E402
from lk_wire import crc_with_prefix, hx, u32, unhx  # noqa: E402

X1 = unhx("10 10 07 20 08 CC 21 10 90 1C")
X2_REQ = unhx("12 21 00 21 01 00 88 27 08 D0 0F")
READING = unhx("08 CC 21 10 90 1C")
P1, P2 = u32(4) + u32(2), u32(5) + u32(3)  # prefixes (B then A) of the worked case of 15: session 1 and 2


def link(key, **kw):
    """The link under test on a datagram binding without integrity and order; mtu 24 unless kw says more."""
    kw = dict(dict(boundaries=1, integrity=0, ordered=0, reliable=0, mtu=24, names=3), **kw)
    return Pair(key, **kw)


def unit(pkt, prefix):
    """A unit: pkt and the CRC trailer computed with the given 8-byte prefix."""
    return pkt + u32(crc_with_prefix(prefix, pkt))


def rxu(data):
    """The rx step of a unit as it is."""
    return "rx " + hx(data)


def session(v):
    """A whole session with the trailer on every packet, both sides under test (4.3)."""
    for role, second in (("A", False), ("B", True)):
        p = link("c" + role.lower(), role=role)
        steps = [v.run(p, "open", second), p.rx(P.data(1, 0, 7, P.h_publish(32) + READING)),
                 got_msg(1, 32, 0, READING), publish(1, 32, 0, READING), p.tx(P.data(1, 0, 0, P.h_publish(32) + READING)),
                 p.rx(P.data(2, 0, 0, P.h_publish(33) + b"\x01", True)), got_msg(2, 33, 1, b"\x01"),
                 p.tx(P.ack_final(2, 0, 0)), publish(3, 34, 1, b"\x02"),
                 p.tx(P.data(3, 0, 0, P.h_publish(34) + b"\x02", True)), p.rx(P.ack_final(3, 0, 0)), got_res(0, 0),
                 "tx -", count(CRC=0), "state OPEN"]
        v.case("crc_session_%s_all_packets_have_trailer" % role.lower(),
               "4.3: handshake to OPEN, BE and acknowledged messages: every unit has the trailer (%s under test)" % role,
               p, steps)


def old_session(v):
    """15 worked case: X1 of session 1 (nonces 2, 4) in session 2 (nonces 3, 5) is dropped by the CRC."""
    assert crc_with_prefix(P1, X1) == 0x62951533 and crc_with_prefix(P2, X1) == 0x10C842A4
    p = link("c35", nonce=3, peer=dict(nonce=5))
    ok = [p.rx(X1), got_msg(1, 32, 0, READING)]
    v.case("crc_old_session_packet_dropped", "15: prefix of session 1 on a packet of session 2: CRC, nothing sent", p,
           [v.run(p, "open"), rxu(unit(X1, P1)), count(CRC=1), "tx -", "state OPEN", ok, count(CRC=1), "tx -"])
    v.case("crc_new_session_packet_accepted", "15: the same X1 with the prefix of session 2 (B 5, then A 3)", p,
           [v.run(p, "open"), ok, count(CRC=0), "tx -", "state OPEN"])
    v.case("crc_old_session_data_in_hello", "15: old data arriving in HELLO is not compared: NOT_ESTABLISHED, stray HELLO at once", p,
           ["up 00000003", p.tx(p.hello_me(0, 0)), "now 40", rxu(unit(X1, P1)), count(NOT_ESTABLISHED=1, CRC=0),
            p.tx(p.hello_me(0, 0)), "tx -", "state HELLO"])


def reflected(v):
    """15 reflected packets: a DATA packet comes back to its sender (CRC), a HELLO comes back (own nonce)."""
    ab, ba = u32(0x11223344) + u32(0xA1B2C3D4), u32(0xA1B2C3D4) + u32(0x11223344)
    assert crc_with_prefix(ab, X2_REQ) == 0xE3474C81 and crc_with_prefix(ba, X2_REQ) == 0x0E55CEEA
    a = link("c")
    wire = a.wire(P.data(2, P.REQUEST, 0, P.h_request(33, 1, 5000) + unhx("08 D0 0F"), True), True)
    assert wire[:-4] == X2_REQ and wire[-4:] == u32(0xE3474C81)
    v.case("crc_reflected_data_dropped", "15: the REQUEST of X2 reflected: checked with the swapped prefix, CRC", a,
           [v.run(a, "open"), "call ch=2 id=33 deadline=5000 payload=08D00F -> OK call=1", "tx " + hx(wire), rxu(wire),
            count(CRC=1), "tx -", a.rx(P.ack_final(2, 0, 0)), "tx -", "state OPEN"])
    h = link("c")
    v.case("crc_reflected_hello_in_hello", "8.2 step 1: own HELLO back in HELLO: BAD_HELLO, nothing sent; the 500 ms "
           "HELLO has the new nonce", h,
           ["nonce 55667788", "up 11223344", h.tx(h.hello_me(0, 0)), rxu(h.wire(h.hello_me(0, 0), True)),
            count(BAD_HELLO=1, CRC=0), "tx -", "state HELLO", "now 499", "tx -", "now 500",
            link("c", nonce=0x55667788).tx(link("c", nonce=0x55667788).hello_me(0, 0)), "tx -"])
    for upto in ("estab", "open"):
        v.case("crc_reflected_hello_in_" + upto, "8.2 step 1: the own HELLO(E=1) back in a session: BAD_HELLO, nothing sent", h,
               [v.run(h, upto), rxu(h.wire(h.hello_me(1, h.pr["nonce"]), True)), count(BAD_HELLO=1), "tx -",
                "state ESTABLISHED" if upto == "estab" else "state OPEN"])


def wrong_prefix(v):
    """The prefix decides: DATA with the zero prefix of a HELLO, HELLO with a nonce prefix, bad trailers."""
    a = link("c")
    nonces = u32(0xA1B2C3D4) + u32(0x11223344)
    pkt = P.data(1, 0, 7, P.h_publish(32) + READING)
    assert crc_with_prefix(bytes(8), pkt) != crc_with_prefix(nonces, pkt)
    v.case("crc_data_with_zero_prefix", "4.3: only HELLO uses the zero prefix; DATA with it fails: CRC", a,
           [v.run(a, "open"), rxu(unit(pkt, bytes(8))), count(CRC=1), "tx -", a.rx(pkt), got_msg(1, 32, 0, READING),
            "state OPEN"])
    hello = a.hello_pr(0, 0)
    assert crc_with_prefix(nonces, hello) != crc_with_prefix(bytes(8), hello)
    v.case("crc_hello_with_nonce_prefix", "4.3: HELLO with a nonce prefix fails: CRC; with the zero prefix it is answered", a,
           ["up 11223344", a.tx(a.hello_me(0, 0)), rxu(unit(hello, nonces)), count(CRC=1), "tx -", "state HELLO",
            a.rx(hello), a.tx(a.hello_me(0, a.pr["nonce"])), "state HELLO"])
    v.case("crc_data_in_hello_not_compared", "3.5 step 3, 4.3: DATA with a wrong trailer in HELLO: NOT_ESTABLISHED, not CRC",
           a, ["up 11223344", a.tx(a.hello_me(0, 0)), "now 150", rxu(pkt + bytes(4)), count(NOT_ESTABLISHED=1, CRC=0),
               a.tx(a.hello_me(0, 0)), "tx -", "state HELLO"])
    v.case("crc_ack_in_hello_not_compared", "3.5 step 6: an ACK in HELLO is not compared either; stray HELLO", a,
           ["up 11223344", a.tx(a.hello_me(0, 0)), "now 150", rxu(P.ack_final(1, 0, 0) + bytes(4)),
            count(NOT_ESTABLISHED=1, CRC=0), a.tx(a.hello_me(0, 0)), "tx -", "state HELLO"])
    v.case("crc_data_in_closed_not_compared", "3.5 step 6: DATA in CLOSED: NOT_ESTABLISHED, nothing sent", a,
           [rxu(pkt + bytes(4)), count(NOT_ESTABLISHED=1, CRC=0), "tx -", "state CLOSED"])
    v.case("crc_hello_bad_trailer", "4.3: a HELLO is compared in every state: bad trailer, CRC, no reply", a,
           ["up 11223344", a.tx(a.hello_me(0, 0)), rxu(hello + bytes(4)), count(CRC=1), "tx -", "state HELLO"])
    v.case("crc_data_bad_trailer_in_open", "4.3: DATA with a wrong trailer in OPEN: CRC, the seq is not used", a,
           [v.run(a, "open"), rxu(pkt + bytes(4)), count(CRC=1), "tx -", a.rx(pkt), got_msg(1, 32, 0, READING)])


def short_units(v):
    """A unit under 5 bytes is a CRC drop; 5 bytes with a valid trailer pass the CRC; an empty unit is EMPTY_FRAME."""
    a = link("c")
    pre = [v.run(a, "open")]
    for n in (1, 4):
        v.case("crc_unit_of_%d_bytes" % n, "4.3: a unit shorter than 5 bytes: CRC", a,
               pre + [rxu(X1[:n]), count(CRC=1, TRUNCATED=0), "tx -", "state OPEN"])
    v.case("crc_unit_of_4_bytes_ack", "4.3: an ACK-type unit of 4 bytes: CRC", a,
           pre + [rxu(unhx("20 10 00 00")), count(CRC=1), "tx -", "state OPEN"])
    v.case("crc_unit_of_5_bytes_valid", "4.3, 3.5: 1 packet byte and a valid trailer pass the CRC, then TRUNCATED", a,
           pre + [a.rx(X1[:1]), count(CRC=0, TRUNCATED=1), "tx -", "state OPEN"])
    v.case("crc_empty_unit", "3.5 step 1: a unit of zero length is EMPTY_FRAME", a, pre + ["rx -", count(EMPTY_FRAME=1, CRC=0),
                                                                                    "tx -", "state OPEN"])


def mtu24(v):
    """mtu 24 is the smallest unit: 20 packet bytes and 4 trailer bytes (2, 4.1, 4.2)."""
    a = link("c")
    assert a.size() == 20
    full, over = bytes(range(16)), bytes(range(17))
    v.case("crc_mtu24_send_full_packet", "4.2: the largest whole PUBLISH is 20 bytes, so the unit is 24 bytes", a,
           [v.run(a, "open"), publish(1, 32, 0, full), a.tx(P.data(1, 0, 0, P.h_publish(32) + full)), "tx -"])
    pk = P.split(1, P.PUBLISH, 0, P.h_publish(32), over, 20, True)
    v.case("crc_mtu24_send_fragments", "4.2, 6.1: one payload byte more is cut into two 20-byte packets", a,
           [v.run(a, "open"), publish(1, 32, 1, over), [a.tx(x) for x in pk], "tx -", a.rx(P.ack_final(1, 0, 0)),
            got_res(0, 0), "tx -"])
    v.case("crc_mtu24_receive_full_packet", "4.2: a unit of 24 bytes is delivered", a,
           [v.run(a, "open"), a.rx(P.data(1, 0, 0, P.h_publish(32) + full)), got_msg(1, 32, 0, full), "tx -"])
    s = link("c20", max_packet=20)
    big = P.data(1, 0, 0, P.h_publish(32) + bytes(17))
    v.case("crc_oversize_after_crc", "3.5 steps 3, 4: 21 bytes over own max_packet 20: OVERSIZE if the CRC is valid, else CRC", s,
           [v.run(s, "open"), rxu(big + bytes(4)), count(CRC=1, OVERSIZE=0), s.rx(big), count(CRC=1, OVERSIZE=1), "tx -",
            s.rx(P.data(1, 0, 0, P.h_publish(32) + bytes(16))), got_msg(1, 32, 0, bytes(16)), "state OPEN"])


def more(v):
    """The cases of gen_call_crc2: short units in every state, the order of the checks, a HELLO above max_packet, the stray limit."""
    gen_call_crc2.short_units(v, link, rxu, unit)
    gen_call_crc2.order(v, link, rxu)
    gen_call_crc2.hello_size(v, link, rxu, unit)
    gen_call_crc2.repeat_schedule(v, link, rxu)
    gen_call_crc2.stray_limit(v, link, rxu)


def build():
    """Return the text of crc_binding.linkvec."""
    v = NVec("crc_binding.linkvec: the CRC trailer (spec 4.3, 15) with boundaries=1 integrity=0 ordered=0 reliable=0.")
    v.head.append("Generated by gen_call_crc.py. mtu 24 (the smallest unit): the packet is 20 bytes. Nonces: A 11223344, B A1B2C3D4.")
    for group in (session, old_session, reflected, wrong_prefix, short_units, mtu24, more):
        group(v)
    return v.text() + "\n"


if __name__ == "__main__":
    sys.exit(gen_call_lib.main("crc_binding.linkvec", build, sys.argv[1:]))
