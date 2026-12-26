"""BUSY for stream messages (spec 6.6, 7.7, 14.4, 14.5): resends with a new seq, END and grants built again, the 9th BUSY."""

from gen_strm_credit import ROLES
from gen_strm_lib import callee, caller, pay
from gen_strm_sc2 import Sx
from lk_strm import END

DL = 100000   # longer than the 12700 ms of the 8 resends


def resend_item(v):
    """An ITEM or RITEM answered BUSY waits 100 ms and is sent again with the next seq; meanwhile the channel is WOULD_BLOCK."""
    for who, mk in ROLES:
        s = Sx(v, mk(2, 2))
        s.open()
        s.acked(s.put(pay(1)))
        m = s.put(pay(2))
        s.acked(m, 1)
        s.o("item call=1 payload=03 -> WOULD_BLOCK" if s.caller else "ritem call=1 payload=03 -> WOULD_BLOCK", "tx -")
        s.flag = True
        s.o("now 99", "tx -", "now 100")
        m = s.tx(s.m(s.k_out, pay(2)))
        s.acked(m)
        s.o("tx -", "state OPEN")
        s.case("busy_resend_item_%s" % who, "6.6, 7.7: %s: ITEM answered BUSY: after 100 ms the same item, the next seq; the channel blocks" % who)


def resend_end(v):
    """An END answered BUSY is built again after 100 ms and taken with the next seq (6.6)."""
    s = Sx(v, caller(2, 2))
    s.open()
    s.o("end call=1 -> OK")
    m = s.tx(s.m(END))
    s.acked(m, 1)
    s.blocked("publish ch=3 id=32 ack=1 payload=01 -> WOULD_BLOCK")
    s.o("now 99", "tx -", "now 100")
    s.acked(s.tx(s.m(END)))
    s.o("tx -", "state OPEN")
    s.case("busy_resend_end", "6.6, 7.7: END answered BUSY: sent again after 100 ms, seq 3; the position is held meanwhile")


def resend_grant(v):
    """A grant answered BUSY is built again when taken: it carries the limit of that moment (7.7 rule 4, 6.6)."""
    for who, mk in ROLES:
        for more in (0, 1):
            s = Sx(v, mk(2, 2))
            s.open()
            for i in range(2):
                s.get(pay(i))
            s.consume(1)
            m = s.tx(s.m(s.k_gout, arg=s.take_now()))
            s.acked(m, 1)
            s.o("now 50")
            if more:
                s.consume(1)
            s.o("now 99", "tx -", "now 100")
            s.acked(s.tx(s.m(s.k_gout, arg=s.take_now())))
            s.o("tx -", "state OPEN")
            s.case("busy_resend_grant_%s_%s" % ("newer_limit" if more else "same_limit", who),
                   "6.6, 7.7: %s: grant answered BUSY, %s: sent again with limit %d" % (who, "1 more taken" if more else "none more", 4 if more else 3))


def ninth(v):
    """The 9th send answered BUSY: nine sends at 0, 100, 300, 700, 1500, 3100, 6300, 9500 and 12700 ms. A caller's ITEM, END or
    RGRANT completes the call with RESOURCE_EXHAUSTED and the CANCEL goes; an RITEM or GRANT of the callee is STREAM_FAILED."""
    for what in ("item", "end", "rgrant"):
        s = Sx(v, caller(2, 2), dl=DL)
        s.open()
        if what == "item":
            first, make = s.put(pay(1)), lambda: s.m(s.k_out, pay(1))
        elif what == "end":
            s.o("end call=1 -> OK")
            first, make = s.tx(s.m(END)), lambda: s.m(END)
        else:
            s.get(pay(1))
            s.get(pay(2))
            s.consume(1)
            first, make = s.tx(s.m(s.k_gout, arg=s.take_now())), lambda: s.m(s.k_gout, arg=s.take_now())
        last, t = s.busy_schedule(first, make)
        assert t == 12700
        s.acked(last, 1)
        s.o("got result call=1 status=8 payload=-")
        s.acked(s.tx(s.m(3)))
        s.o("tx -", "state OPEN")
        s.case("busy_ninth_%s_caller" % what, "6.6, 14.4: the 9th %s answered BUSY: RESOURCE_EXHAUSTED, then the CANCEL" % what.upper())
    for what in ("ritem", "grant"):
        s = Sx(v, callee(2, 2), dl=DL)
        s.open()
        if what == "ritem":
            first, make = s.put(pay(1)), lambda: s.m(s.k_out, pay(1))
        else:
            s.get(pay(1))
            s.get(pay(2))
            s.consume(1)
            first, make = s.tx(s.m(s.k_gout, arg=s.take_now())), lambda: s.m(s.k_gout, arg=s.take_now())
        last, t = s.busy_schedule(first, make)
        s.acked(last, 1)
        s.o("got event STREAM_FAILED arg=1 status=8", "tx -")
        s.reply_out(8)
        s.o("tx -", "state OPEN")
        s.case("busy_ninth_%s_callee" % what, "6.6, 14.5: the 9th %s answered BUSY: STREAM_FAILED, then reply() carries the status" % what.upper())
