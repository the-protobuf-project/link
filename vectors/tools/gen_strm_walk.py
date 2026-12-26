"""Section 15, a CANCEL while an ITEM is in flight (spec 7.4, 7.7, 14.4, 14.5): A and B as the link under test, BUSY, a deadline."""

from gen_strm_lib import Sc, callee, caller, pay
from lk_strm import ITEM

PUB = "publish ch=3 id=32 ack=1 payload=01 -> WOULD_BLOCK"
GONE = ["item call=1 payload=02 -> NOT_FOUND", "end call=1 -> NOT_FOUND"]


def start(v, dl=5000):
    """A: the REQUEST (seq 0, no payload) acknowledged, ITEM 1 (seq 1) acknowledged, ITEM 2 (seq 2) taken; END accepted."""
    a = Sc(v, caller(2, 2), dl=dl)
    a.open()
    a.acked(a.put(pay(0xB1)))
    m2 = a.put(pay(0xB2))
    a.o("end call=1 -> OK")
    return a, m2


def caller_side(v):
    """15: cancel() or a deadline while ITEM 2 is in flight: the END is dropped, the CANCEL waits for ITEM 2 and goes with seq 3."""
    ref = "15, 7.4: "
    for how in ("cancel", "deadline"):
        a, m2 = start(v, 1500 if how == "deadline" else 5000)
        a.o("cancel call=1 -> OK" if how == "cancel" else "now 1500", "got result call=1 status=%d payload=-" % (1 if how == "cancel" else 4))
        a.o(PUB, GONE, "tx -")
        a.flag = True
        a.o("now 2000")
        a.tx(m2)
        a.o("tx -")
        a.acked(m2)
        c = a.tx(a.m(3))
        r = a.m(6, pay(0xC1), seq=0)
        a.rx(r)
        a.answer(r)
        a.acked(c)
        a.o("tx -", "cancel call=1 -> NOT_FOUND", "state OPEN")
        a.case("walk_cancel_caller_" + how, ref + "A, %s; an RITEM in flight meets the Cancelling call" % how)
    a, m2 = start(v)
    a.o("cancel call=1 -> OK", "got result call=1 status=1 payload=-", PUB, "tx -")
    a.flag = True
    a.rx(a.ack(m2, 1))
    a.can_send()   # the message ended with its ACK: its slot is free (6.7), though the CANCEL takes the position
    a.tx(a.m(3))
    a.o("now 100", "tx -", "state OPEN")
    a.case("walk_cancel_caller_busy", ref + "A, ITEM 2 answered BUSY: no resend, the CANCEL goes at once")


def callee_side(v):
    """15: B received ITEMs 1 and 2, its own RITEM is in flight; a copy of ITEM 2, then the CANCEL: CALL_CANCELLED, no report."""
    ref = "15, 7.3, 14.5: B, "
    b = Sc(v, callee(2, 2))
    b.open()
    b.get(pay(0xB1))
    i2 = b.get(pay(0xB2))
    b.o("now 1500")
    r = b.put(pay(0xC1))
    b.o("now 2000")
    b.rx(i2)
    b.answer(i2)
    b.o("count STALE_SEQ=1")
    cn = b.rx(b.m(3))
    b.o("got event CALL_CANCELLED arg=1")
    b.answer(cn)
    b.acked(r)
    b.o("tx -", "ritem call=1 payload=C1 -> NOT_FOUND", "reply call=1 status=0 payload=- -> NOT_FOUND", "state OPEN")
    b.case("walk_cancel_callee", ref + "copy of ITEM 2 re-acknowledged; the CANCEL frees the call; RITEM ACK silent")
    b = Sc(v, callee(2, 2))
    b.open()
    b.get(pay(0xB1))
    b.o("on_item -> BUSY")
    b.get(pay(0xB2), st=1)
    b.o("on_item -> OK", "count REFUSED_BUSY=1")
    cn = b.rx(b.m(3))
    b.o("got event CALL_CANCELLED arg=1")
    b.answer(cn)
    b.o("now 5000", "tx -", "state OPEN")
    b.case("walk_cancel_callee_busy", ref + "ITEM 2 answered BUSY by the handler, then the CANCEL")
