"""Examples X5, X6 and X7 of spec section 16 as link cases."""

import lk_pkt as P
from lk_out import call, got_msg, got_res, publish
from lk_pair import Pair
from lk_wire import hx, unhx

PL = bytes(i % 256 for i in range(1024))
READING = unhx("08 CC 21 10 90 1C")
X5_WIRE = unhx("01 06 11 44 33 22 11 01 01 01 02 F4 01 05 04 08 01 03 05 98 F3 EF 3C 00")
STREAM = dict(boundaries=0, integrity=0, ordered=1, reliable=0, names=3)
BIG = dict(names=3, peer=dict(max_message=1024))


def x5(v):
    """X5: the framed HELLO with its CRC: received by B, and taken by A as its first frame (00 in front, 4.4)."""
    s = Pair("sb", role="B", **STREAM)
    hello = s.hello_pr(0, 0, caps=1)
    assert s.wire(hello, False) == X5_WIRE, "X5 wire differs from the spec"
    v.case("x5_b_receives_hello_frame", "X5: COBS frame of the HELLO with its CRC over the zero prefix", s,
           ["up A1B2C3D4", s.rx(hello), "state HELLO",
            "count CRC=0 COBS=0 EMPTY_FRAME=0 BAD_HELLO=0 NOT_ESTABLISHED=0 OVERSIZE=0 PACKETS_IN=1"])
    a = Pair("sa", **dict(STREAM, reliable=1))
    assert a.wire(a.hello_me(0, 0), True) == X5_WIRE, "X5 wire differs from the spec"
    v.case("x5_a_sends_hello_frame", "X5, 4.4: the first frame after up is 00 then the 24 bytes of the spec: 25 bytes", a,
           ["up 11223344", a.tx(a.hello_me(0, 0), lead=True), "tx -", "state HELLO", "deadline 500",
            "now 500", a.tx(a.hello_me(0, 0), lead=True), "state HELLO",
            "count PACKETS_IN=0 PACKETS_OUT=2 RETRANSMITS=0 SESSIONS_LOST=0"])
    v.case("x5_a_second_frame_within_100_ms_has_no_00", "4.4: a frame taken less than 100 ms after the previous "
           "one has no extra 00 (a stray-caused HELLO at 99 ms)", a,
           ["up 11223344", a.tx(a.hello_me(0, 0), lead=True), "now 99",
            a.rx(P.data(1, P.PUBLISH, 0, P.h_publish(32) + b"\x01", True)), a.tx(a.hello_me(0, 0)), "tx -",
            "count NOT_ESTABLISHED=1 PACKETS_OUT=2 PACKETS_IN=1", "state HELLO"])


def sender_case(v, name, ref, pair, payload, size_note):
    """A 1024-byte acknowledged publish on channel 3, all packets taken, then the final ACK."""
    pk = [pair.tx(p) for p in P.split(3, P.PUBLISH, 0, P.h_publish(32), payload, pair.size(), True)]
    v.case(name, ref + size_note, pair,
           [v.run(pair, "open"), publish(3, 32, 1, payload), pk, "tx -", pair.rx(P.ack_final(3, 0, 0)),
            got_res(0, 0), "tx -"])


def receiver_case(v, name, ref, pair, payload):
    """The same transfer received: packets in, one message out, one final ACK."""
    pk = [pair.rx(p) for p in P.split(3, P.PUBLISH, 0, P.h_publish(32), payload, pair.size(), True)]
    v.case(name, ref, pair, [v.run(pair, "open"), pk, got_msg(3, 32, 1, payload),
                             pair.tx(P.ack_final(3, 0, 0)), "tx -"])


def x6_transfers(v):
    """X6: the 1024-byte transfer at packet sizes 20, 244 and 1396; one reading beside it."""
    a20, a244 = Pair("a6", **BIG), Pair("a6w", mtu=244, **BIG)
    udp = Pair("u6", names=3, boundaries=1, integrity=0, ordered=0, reliable=0, mtu=1400, max_packet=1396,
               peer=dict(max_message=1024, max_packet=1396))
    sender_case(v, "x6_send_1024_at_20", "X6: 68 packets, 334 header bytes", a20, PL, "")
    sender_case(v, "x6_send_1024_at_244", "X6: 5 packets, 27 header bytes", a244, PL, "")
    sender_case(v, "x6_send_1024_at_1396", "X6: 1 packet, 4 header bytes (UDP unit 1400, CRC on)", udp, PL, "")
    receiver_case(v, "x6_receive_1024_at_20", "X6: 68 packets in, one message out", Pair("a6r", names=3), PL)
    receiver_case(v, "x6_receive_1024_at_244", "X6: 5 packets in", Pair("a6wr", mtu=244, names=3), PL)
    for name, ch, ref in (("x6_reading_beside_transfer", 1, "X6: channel 1 outranks channel 3"),
                          ("x6_reading_same_channel_be", 3, "X6: rule (b) of 5.5, best effort first")):
        pk = P.split(3, P.PUBLISH, 0, P.h_publish(32), PL, 20, True)
        rd = a20.tx(P.data(ch, 0, 0, P.h_publish(32) + READING))
        v.case(name, ref, a20, [v.run(a20, "open"), publish(3, 32, 1, PL), a20.tx(pk[0]),
                                publish(ch, 32, 0, READING), rd, a20.tx(pk[1])])


def x6_headers(v):
    """X6 table: the largest payload that fits one 20-byte packet, and one byte more."""
    a = Pair("a", names=3)
    for n, ref, ch, kind, hdr, pay in (
            ("publish", "X6 PUBLISH, id 1..127: 16 payload bytes", 1, 0, P.h_publish(32), 16),):
        for extra in (0, 1):
            pl = bytes(range(pay + extra))
            pk = P.split(ch, kind, 0, hdr, pl, 20)
            v.case("x6_%s_%d" % (n, len(pl)), ref + (", one more" if extra else ""), a,
                   [v.run(a, "open"), publish(ch, 32, 0, pl), [a.tx(p) for p in pk], "tx -"])
    for dl, pay in ((100, 13), (5000, 12), (20000, 11)):
        for extra in (0, 1):
            pl = bytes(range(pay + extra))
            pk = P.split(2, P.REQUEST, 0, P.h_request(33, 1, dl), pl, 20, True)
            v.case("x6_request_dl%d_%d" % (dl, len(pl)), "X6 REQUEST, deadline %d: %d payload bytes%s"
                   % (dl, pay, ", one more" if extra else ""), a,
                   [v.run(a, "open"), call(2, 33, dl, pl), [a.tx(p) for p in pk], "tx -"])
    b = Pair("b", role="B", names=3)
    for extra in (0, 1):
        pl = bytes(range(14 + extra))
        rq = P.split(2, P.REQUEST, 0, P.h_request(33, 1, 5000), b"\x01", 20, True)[0]
        rp = P.split(2, P.REPLY, 0, P.h_reply(1, 0), pl, 20, True)
        v.case("x6_reply_%d" % len(pl), "X6 REPLY: 14 payload bytes%s" % (", one more" if extra else ""), b,
               [v.run(b, "open", True), "on_request reply status=0 payload=%s -> OK" % hx(pl), b.rx(rq),
                "got request ch=2 id=33 call=1 deadline=5000 payload=01", b.tx(P.ack_final(2, 0, 0)),
                [b.tx(p) for p in rp], "tx -"])


def x6_control(v):
    """X6: CANCEL (5 bytes), PING (3 bytes) and CLOSE on channel 0."""
    a = Pair("a", names=3)
    rq = P.split(2, P.REQUEST, 0, P.h_request(33, 1, 5000), unhx("08 D0 0F"), 20, True)[0]
    v.case("x6_cancel_whole", "X6 CANCEL: 5 bytes, after the REQUEST has its final ACK OK", a,
           [v.run(a, "open"), call(2, 33, 5000, unhx("08 D0 0F")), a.tx(rq), a.rx(P.ack_final(2, 0, 0)),
            "cancel call=1 -> OK", got_res(1, 1), a.tx(P.data(2, P.CANCEL, 1, P.h_cancel(1), True)), "tx -",
            a.rx(P.ack_final(2, 0, 1)), "tx -", "state OPEN"])
    v.case("x6_ping_3", "X6 control message on channel 0: 3 bytes; 8.5 PING", a,
           [v.run(a, "open"), "ping -> OK", a.tx(P.data(0, P.PING, 1, b"", True)), a.rx(P.ack_final(0, 0, 1)),
            got_res(0, 0), "tx -"])
    v.case("x6_close_4", "8.5 local close: the CLOSE is the next packet and the state is CLOSED at once", a,
           [v.run(a, "open"), "close reason=0 -> OK", "state CLOSED", a.tx(P.data(0, P.CLOSE, 0, b"\x00")),
            "tx -", "state CLOSED", "count SESSIONS_LOST=1"])


def x6(v):
    """X6 in three groups."""
    x6_headers(v)
    x6_control(v)
    x6_transfers(v)


def x7(v):
    """X7: a SETUP of two codecs is cut into two packets; both sides under test."""
    for key, role, second in (("a7", "A", False), ("b7", "B", True)):
        p = Pair(key, role=role, names=3, codecs="1,4")
        assert len(p.setup_packets("me")) == 2 and len(p.setup_packets("pr")) == 2
        v.case("x7_%s_setup_two_codecs" % key[0], "X7: SETUP cut in 20-byte packets, %s under test" % role,
               p, p.hs("open", second))
