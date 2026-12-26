"""Security vectors: application traffic sealed: X1 (a reading), X2 (a call), PING and CLOSE (spec 3.7, 8.5, 16)."""

import lk_pkt as P
from gen_call_lib import PL, rep, req
from gen_sec_lib import ack, flow, go, got_pub, la, lb, noprot
from lk_out import call, got_res, publish
from lk_wire import unhx

READING = unhx("08 CC 21 10 90 1C")  # X1 payload


def x1(v):
    """X1 sealed: a reading published by the link (sealed tx) and one published by the peer (sealed rx), both roles."""
    pk = P.data(1, P.PUBLISH, 0, P.h_publish(32) + READING)
    for make in (la, lb):
        p, f = make("ap"), None
        f = flow(p)
        v.case("x1_reading_sealed_%s" % p.role.lower(), "16 X1, 3.7: the best-effort PUBLISH inside a SEALED packet, both directions", p,
               [go(v, p, "open"), publish(1, 32, 0, READING), f.tx(pk), f.rx(pk), got_pub(READING), "tx -", noprot(), "state OPEN"])


def x2(v):
    """X2 sealed: the request, its final ACK, the reply and its final ACK, with the link as caller and as callee."""
    asked = req(0, 1, 5000, PL, 2, 33, 223)[0]
    dl = "got request ch=2 id=33 call=1 deadline=5000 payload=" + PL.hex().upper()
    for make in (la, lb):
        p = make("ap")
        f = flow(p)
        v.case("x2_caller_sealed_%s" % p.role.lower(), "16 X2, 3.7: REQUEST, ACK, REPLY, ACK, each in a SEALED packet; the link calls", p,
               [go(v, p, "open"), call(2, 33, 5000, PL), f.tx(asked), f.rx(ack(0, 0, 2)), f.rx(rep(0, 1, 0, PL)[0]), got_res(1, 0, PL),
                f.tx(ack(0, 0, 2)), "tx -", noprot(), "state OPEN"])
        f = flow(p)
        v.case("x2_callee_sealed_%s" % p.role.lower(), "16 X2, 3.7: the link serves the call; its ACK and its REPLY are sealed", p,
               [go(v, p, "open"), f.rx(asked), dl, f.tx(ack(0, 0, 2)),
                "reply call=1 status=0 payload=%s -> OK" % PL.hex().upper(), f.tx(rep(0, 1, 0, PL)[0]), f.rx(ack(0, 0, 2)), "tx -",
                noprot(), "state OPEN"])


def ping_close(v):
    """A sealed PING (channel 0, seq 2: SECURE has 0 and SETUP 1) with its sealed ACK, and a sealed CLOSE (3.7, 8.5)."""
    for make in (la, lb):
        p = make("ap")
        f = flow(p)
        v.case("ping_sealed_%s" % p.role.lower(), "8.5, 3.7: PING is seq 2 of channel 0, sealed; the ACK is sealed", p,
               [go(v, p, "open"), "ping -> OK", f.tx(P.data(0, P.PING, 2, b"", True)), f.rx(ack(0, 2)),
                "got result call=0 status=0 payload=-", "tx -", noprot(), "state OPEN"])
        f = flow(p)
        v.case("ping_from_the_peer_answered_sealed_%s" % p.role.lower(), "8.5, 3.7: the peer's PING, sealed: the ACK is sealed", p,
               [go(v, p, "open"), f.rx(P.data(0, P.PING, 2, b"", True)), f.tx(ack(0, 2)), "tx -", noprot(), "state OPEN"])
        f = flow(p)
        v.case("close_sealed_%s" % p.role.lower(), "8.5, 3.7: close(1): the CLOSE is the next packet, sealed; the state is CLOSED", p,
               [go(v, p, "open"), "close reason=1 -> OK", "state CLOSED", f.tx(P.data(0, P.CLOSE, 0, b"\x01")), "tx -"])
