"""Credit rules 4 to 6 and 8 of spec 7.7: a newer limit replaces a grant, a grant value that is ignored, an item outside the
window, consume() after the call ended."""

from gen_strm_credit import ROLES
from gen_strm_lib import Sc, callee, caller, pay
from lk_strm import END


def replaced(v):
    """Rule 4: a grant that is not yet taken is replaced by the newer limit: one grant, taken with the limit of that moment."""
    for who, mk in ROLES:
        s = Sc(v, mk(2, 2))
        s.open()
        for i in range(2):
            s.get(pay(i))
        s.consume(1)
        s.consume(1)
        s.grant_out()
        s.o("tx -", "state OPEN")
        s.case("grant_replaced_%s" % who, "7.7 rule 4: %s: W=2: consume 1, consume 1: one grant, limit 4 (not 3)" % who)
        s = Sc(v, mk(4, 2))
        s.open()
        for i in range(4):
            s.get(pay(i))
        s.consume(2)
        s.consume(1)
        s.grant_out()
        s.consume(1)
        s.o("tx -", "state OPEN")
        s.case("grant_replaced_w4_%s" % who, "7.7 rule 4: %s: W=4: 2 then 1 taken: one grant, limit 7; the 4th: below the threshold" % who)


def ignored(v):
    """Rule 5: a value v with (v - sent) mod 256 > 15 is ignored but answered OK; 15 ahead is taken; v = sent and a lower v are taken."""
    for who, mk in ROLES:
        s = Sc(v, mk(2, 2))
        s.open()
        for i in (1, 2):
            s.acked(s.put(pay(i)))
        s.put(pay(3), "WOULD_BLOCK")
        for val in (18, 1, 0, 130, 255):
            s.grant_in(val)
            s.put(pay(3), "WOULD_BLOCK")
        s.grant_in(3)
        s.acked(s.put(pay(3)))
        s.o("tx -", "state OPEN")
        s.case("grant_ignored_%s" % who, "7.7 rule 5: %s: sent 2: 18, 1, 0, 130 and 255 are ignored (answered OK, no CAN_SEND)" % who)
        s = Sc(v, mk(2, 2))
        s.open()
        for i in (1, 2):
            s.acked(s.put(pay(i)))
        s.put(pay(3), "WOULD_BLOCK")
        s.grant_in(17)
        for i in range(3, 18):
            s.acked(s.put(pay(i)))
        s.put(pay(18), "WOULD_BLOCK")
        s.o("tx -", "state OPEN")
        s.case("grant_fifteen_ahead_%s" % who, "7.7 rule 5: %s: 15 ahead of sent is taken: 15 items, the 16th is WOULD_BLOCK" % who)
        s = Sc(v, mk(2, 2))
        s.open()
        for i in (1, 2):
            s.acked(s.put(pay(i)))
        s.put(pay(3), "WOULD_BLOCK")
        s.grant_in(2)
        s.put(pay(3), "WOULD_BLOCK")
        s.grant_in(4)
        s.grant_in(3)
        s.acked(s.put(pay(3)))
        s.put(pay(4), "WOULD_BLOCK")
        s.o("tx -", "state OPEN")
        s.case("grant_equal_and_lower_%s" % who, "7.7 rule 5: %s: v = sent is no raise; after limit 4 a v of 3 sets limit 3" % who)


def outside_window(v):
    """Rule 6: an item that reaches admission when received = granted is MALFORMED; nothing stored, the call goes on."""
    for who, mk in ROLES:
        for w in (1, 2):
            s = Sc(v, mk(w, 2))
            s.open()
            for i in range(w):
                s.get(pay(i))
            s.get(pay(9), 7, deliver=False)
            s.o("count REFUSED_MALFORMED=1", "tx -")
            s.consume(1)
            s.grant_out()
            s.get(pay(10))
            s.reply_in() if s.caller else s.reply_out()
            s.o("tx -", "state OPEN")
            s.case("outside_window_w%d_%s" % (w, who), "7.7 rule 6, 5.4: %s, W=%d: the item over the window is MALFORMED, "
                   "the call goes on" % (who, w))
    s = Sc(v, callee(1, 2))
    s.open()
    s.get(pay(1))
    e = s.rx(s.m(END))
    s.o("got event REQUEST_END arg=1")
    s.answer(e)
    s.get(pay(2), 7, deliver=False)
    s.o("tx -", "state OPEN")
    s.case("end_is_not_window_checked", "7.7, 5.4 step 8: the END of a full window is taken; an item after it is MALFORMED")


def consume_ended(v):
    """Rule 2 and the rows 'no effect' of 14.4 and 14.5: consume() of a call that is not open is NOT_FOUND, no grant."""
    for who, mk in ROLES:
        for how in ("replied", "cancelled", "expired"):
            s = Sc(v, mk(2, 2))
            s.open()
            s.get(pay(1))
            s.get(pay(2))
            if how == "replied":
                s.reply_in() if s.caller else s.reply_out()
            elif how == "cancelled" and s.caller:
                s.o("cancel call=1 -> OK", "got result call=1 status=1 payload=-")
                s.acked(s.tx(s.m(3)))
            elif how == "cancelled":
                c = s.rx(s.m(3))
                s.o("got event CALL_CANCELLED arg=1")
                s.answer(c)
            else:
                s.o("now 5000", "got result call=1 status=4 payload=-" if s.caller else "got event CALL_EXPIRED arg=1")
                if s.caller:
                    s.acked(s.tx(s.m(3)))
            s.consume(1, "NOT_FOUND")
            s.consume(2, "NOT_FOUND")
            s.o("tx -", "state OPEN")
            s.case("consume_after_%s_%s" % (how, who), "7.7 rule 2, 14.4, 14.5: %s: consume after the call %s: no such call" % (who, how))


def consume_arguments(v):
    """consume(): n = 0 and n above the items delivered and not yet taken are INVALID_ARGUMENT; an unknown call is NOT_FOUND."""
    for who, mk in ROLES:
        s = Sc(v, mk(2, 2))
        s.open()
        s.consume(1, "INVALID_ARGUMENT")
        s.o("consume side=%s call=1 n=0 -> INVALID_ARGUMENT" % s.side)
        s.get(pay(1))
        s.consume(2, "INVALID_ARGUMENT")
        s.o("consume side=%s call=1 n=0 -> INVALID_ARGUMENT" % s.side, "consume side=%s call=7 n=1 -> NOT_FOUND" % s.side)
        s.consume(1)
        s.grant_out()
        s.consume(1, "INVALID_ARGUMENT")
        s.o("tx -", "state OPEN")
        s.case("consume_arguments_%s" % who, "7.7 rule 2: %s: n = 0 or above the delivered items is INVALID_ARGUMENT, call 7 NOT_FOUND" % who)
