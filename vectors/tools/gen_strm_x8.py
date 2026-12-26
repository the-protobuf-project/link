"""X8 and the two streaming walk-throughs of section 15, each side as the link under test (spec 7.7, 14.4, 14.5, 15, X8)."""

from gen_strm_lib import Sc, callee, caller
from lk_strm import ITEM, RITEM

A1, A2, A3 = b"\xA1", b"\xA2", b"\xA3"
EXP = "got result call=1 status=4 payload=-"


def x8(v):
    """X8: A (W 2) calls B (W 1) for a reply stream of three items, one grant, a REPLY; both sides, and the ACK order."""
    ref = "X8, 7.7: server stream, A W=2, B W=1: "
    a = Sc(v, caller(2, 1))
    a.open(b"\x01")
    a.get(A1)
    a.get(A2)
    a.o("tx -")
    a.consume(1)
    a.grant_out()
    a.get(A3)
    a.reply_in()
    a.consume(2, "NOT_FOUND")
    a.o("tx -", "state OPEN")
    v.case("x8_caller", ref + "A as the link under test", a.p, a.steps)
    b = Sc(v, callee(1, 2))
    b.open(b"\x01")
    b.acked(b.put(A1))
    b.acked(b.put(A2))
    b.put(A3, "WOULD_BLOCK")
    b.grant_in(3)
    b.acked(b.put(A3))
    b.reply_out()
    b.o("tx -", "state OPEN")
    v.case("x8_callee", ref + "B as the link under test", b.p, b.steps)
    c = Sc(v, caller(2, 1))
    c.open(b"\x01")
    c.get(A1)
    c.rx(c.m(RITEM, A2))
    c.o("got ritem call=1 payload=A2")
    c.rcv.deliver()
    c.consume(1)
    c.answer(c.m(RITEM, seq=1))
    c.grant_out()
    v.case("x8_caller_ack_before_grant", "5.5, X8: item 1 taken before the ACK of item 2 is taken: the ACK goes first, then the RGRANT", c.p, c.steps + ["tx -"])


def slow_consumer(v):
    """Section 15, a server stream with W = 2 and a slow consumer: steps 1 to 6, then the deadline of step 3."""
    ref = "15, 7.7: "
    a = Sc(v, caller(2, 2))
    a.open(b"\x01")
    for x in (A1, A2):
        a.get(x)
    a.o("now 3000", "tx -")
    a.consume(1)
    a.grant_out()
    a.get(A3)
    a.consume(2)
    a.grant_out()
    a.get(A1)
    a.get(A2)
    bad = a.m(RITEM, b"\x06")
    a.rx(bad)
    a.answer(bad, 7)
    a.o("count REFUSED_MALFORMED=1", "tx -")
    a.reply_in()
    a.o("state OPEN")
    v.case("walk_slow_consumer_caller", ref + "slow consumer, A: grants 3 and 5; item 6 outside the window is MALFORMED", a.p, a.steps)
    b = Sc(v, callee(1, 2))
    b.open(b"\x01")
    for x in (A1, A2):
        b.acked(b.put(x))
    b.put(A3, "WOULD_BLOCK")
    b.o("now 3000", "tx -")
    b.grant_in(3)
    b.acked(b.put(A3))
    b.grant_in(5)
    for x in (A1, A2):
        b.acked(b.put(x))
    b.put(b"\x06", "WOULD_BLOCK")
    b.reply_out()
    b.o("state OPEN")
    v.case("walk_slow_consumer_callee", ref + "slow consumer, B: items 3 and 6 wait for a grant; the REPLY needs none",
           b.p, b.steps)
    a = Sc(v, caller(2, 2))
    a.open(b"\x01")
    for x in (A1, A2):
        a.get(x)
    a.o("now 4999", "tx -", "now 5000", EXP, "count CALLS_EXPIRED=1")
    a.tx(a.m(3))
    a.acked(a.m(3, seq=1))
    a.o("tx -", "state OPEN")
    v.case("walk_slow_consumer_deadline_caller", ref + "slow consumer, A: DEADLINE_EXCEEDED at 5000, then the CANCEL",
           a.p, a.steps)
    b = Sc(v, callee(1, 2))
    b.open(b"\x01")
    for x in (A1, A2):
        b.acked(b.put(x))
    b.put(A3, "WOULD_BLOCK")
    b.o("now 4999", "tx -", "now 5000", "got event CALL_EXPIRED arg=1", "count CALLS_EXPIRED=1", "ritem call=1 payload=A3 -> NOT_FOUND",
        "tx -", "state OPEN")
    v.case("walk_slow_consumer_deadline_callee", ref + "slow consumer, B: CALL_EXPIRED at 5000; the blocked item is NOT_FOUND", b.p, b.steps)
