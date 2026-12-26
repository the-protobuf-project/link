"""cancel(), deadline expiry and REPLY while stream messages are queued, in flight or waiting for a BUSY resend (spec 7.4, 7.7, 14.4, 14.5)."""

import lk_pkt as P
from gen_strm_lib import callee, caller, pay
from gen_strm_sc2 import Sx
from lk_strm import END

HOWS = ("cancel", "deadline", "reply")
PUBLISH = "publish ch=3 id=32 ack=1 payload=01 -> OK"
GOT = {"cancel": 1, "deadline": 4}      # the status of the completion


def stop(s, how, at=1000):
    """The event that ends the call at the caller: cancel(), the deadline at 'at' ms, or the REPLY (status 0, no payload)."""
    if how == "reply":
        s.reply_in()
    else:
        s.o("cancel call=1 -> OK" if how == "cancel" else "now %d" % at, "got result call=1 status=%d payload=-" % GOT[how])


def new(v, how, w=2, dl=1000):
    """The caller script of a case (deadline 1000 ms for the case 'deadline') with the REQUEST acknowledged."""
    s = Sx(v, caller(w, 2), dl=dl if how == "deadline" else 5000)
    s.open()
    return s


def queued_item(v):
    """An ITEM accepted and not taken is dropped and its seq (1) given back: the CANCEL carries 1, or the next publish does."""
    for how in HOWS:
        s = new(v, how)
        s.put(pay(1), take=False)
        stop(s, how)
        s.back("c")
        if how == "reply":
            s.o("item call=1 payload=02 -> NOT_FOUND", PUBLISH)
            s.tx(P.data(3, P.PUBLISH, 1, P.h_publish(32) + b"\x01", True))
            s.rx(P.ack_final(3, 0, 1))
        else:
            c = s.tx(s.m(3))
            s.o("item call=1 payload=02 -> NOT_FOUND", "end call=1 -> NOT_FOUND", "tx -")
            s.acked(c)
        s.o("tx -", "state OPEN")
        s.case("stop_%s_item_queued" % how, "7.7, 14.4, 5.2: %s: the ITEM with no packet taken is dropped, seq 1 given back" % how)


def behind_item(v):
    """An END and a pending RGRANT wait behind an ITEM in flight: dropped; the CANCEL goes after the ITEM's ACK, a REPLY sends none."""
    for how in HOWS:
        s = new(v, how, 1)
        m = s.put(pay(1))
        s.o("end call=1 -> OK")
        s.get(pay(9))
        s.consume(1)
        s.o("tx -")
        stop(s, how)
        s.o("tx -")
        s.acked(m)
        if how == "reply":
            s.o("tx -", "cancel call=1 -> NOT_FOUND", "now 10000", "tx -")
        else:
            s.acked(s.tx(s.m(3)))
            s.o("tx -")
        s.o("state OPEN")
        s.case("stop_%s_end_and_rgrant_waiting" % how, "7.7, 14.4: %s: END and RGRANT behind an ITEM in flight are dropped" % how)


def item_busy(v):
    """An ITEM in flight when the call ends: its BUSY is not answered by a resend; the CANCEL goes (Replied: free, no CANCEL)."""
    for how in HOWS:
        s = new(v, how)
        m = s.put(pay(1))
        stop(s, how)
        s.acked(m, 1)
        if how == "reply":
            s.o("tx -", "cancel call=1 -> NOT_FOUND")
        else:
            s.acked(s.tx(s.m(3)))
        s.o("now 1500", "tx -", "state OPEN")
        s.case("stop_%s_item_in_flight_busy" % how, "7.7, 14.4: %s: ITEM in flight answered BUSY: no resend" % how)
    s = new(v, "reply")
    m = s.put(pay(1))
    stop(s, "reply")
    s.acked(m, 7)
    s.o("tx -", "cancel call=1 -> NOT_FOUND", "state OPEN")
    s.case("stop_reply_item_refused", "14.4: Replied, ITEM answered MALFORMED: the entry is freed, nothing is reported again")


def busy_wait(v):
    """ITEM, END or RGRANT waiting for a BUSY resend (100 ms) when the call ends at 50 ms: dropped, it held no seq."""
    for what in ("item", "end", "rgrant"):
        for how in HOWS:
            s = new(v, how, 1, 50)
            if what == "item":
                m = s.put(pay(1))
            elif what == "end":
                s.o("end call=1 -> OK")
                m = s.tx(s.m(END))
            else:
                s.get(pay(1))
                s.consume(1)
                m = s.grant_out(ack=False)
            s.acked(m, 1)
            s.o("now 49", "tx -")
            stop(s, how, 50)
            if how == "reply":
                s.o("tx -", "now 100", "tx -", PUBLISH)
                s.tx(P.data(3, P.PUBLISH, 2, P.h_publish(32) + b"\x01", True))
            else:
                c = s.tx(s.m(3))
                s.o("now 100", "tx -")
                s.acked(c)
            s.o("tx -", "state OPEN")
            s.case("stop_%s_%s_busy_wait" % (how, what), "7.7, 14.4, 6.6: %s: %s waits for a BUSY resend: dropped" % (how, what.upper()))


def callee_queued(v):
    """An RITEM accepted and not taken is dropped at a CANCEL or the deadline, its seq 0 is given back: the next call's REPLY has 0."""
    for how in ("cancel", "deadline"):
        s = Sx(v, callee(2, 2), dl=1000 if how == "deadline" else 5000)
        s.open()
        s.put(pay(1), take=False)
        if how == "cancel":
            c = s.rx(s.m(3))
            s.o("got event CALL_CANCELLED arg=1")
            s.answer(c)
        else:
            s.o("now 1000", "got event CALL_EXPIRED arg=1")
        s.back("e")
        s.o("tx -", "ritem call=1 payload=02 -> NOT_FOUND")
        t = s.sibling(2)
        t.start()
        t.reply_out()
        s.o("tx -", "state OPEN")
        s.case("stop_%s_ritem_queued_callee" % how, "7.7, 14.5, 5.2: %s: the RITEM with no packet taken is dropped, seq 0 given back" % how)


def callee_pending(v):
    """A GRANT pending behind an RITEM in flight is dropped at a CANCEL or the deadline; the RITEM ends by its ACK, nothing reported."""
    for how in ("cancel", "deadline"):
        s = Sx(v, callee(1, 2), dl=1000 if how == "deadline" else 5000)
        s.open()
        m = s.put(pay(1))
        s.get(pay(9))
        s.consume(1)
        if how == "cancel":
            c = s.rx(s.m(3))
            s.o("got event CALL_CANCELLED arg=1")
            s.answer(c)
        else:
            s.o("now 1000", "got event CALL_EXPIRED arg=1")
        s.o("tx -")
        s.acked(m)
        s.o("tx -", "now 3000", "tx -", "state OPEN")
        s.case("stop_%s_grant_pending_callee" % how, "7.7, 14.5: %s: GRANT pending behind an RITEM in flight is dropped" % how)


def callee_busy(v):
    """An RITEM or GRANT answered BUSY at the callee: in flight at the CANCEL, or waiting for its resend: no resend, no event."""
    for what in ("ritem", "grant"):
        for when in ("flight", "wait"):
            s = Sx(v, callee(1, 2))
            s.open()
            if what == "ritem":
                m = s.put(pay(1))
            else:
                s.get(pay(1))
                s.consume(1)
                m = s.grant_out(ack=False)
            if when == "wait":
                s.acked(m, 1)
            c = s.rx(s.m(3))
            s.o("got event CALL_CANCELLED arg=1")
            s.answer(c)
            if when == "flight":
                s.acked(m, 1)
            s.o("now 400", "tx -", "state OPEN")
            s.case("stop_cancel_%s_busy_%s_callee" % (what, when), "7.7, 14.5, 6.6: CANCEL, %s answered BUSY (%s): no resend" % (what.upper(), when))
