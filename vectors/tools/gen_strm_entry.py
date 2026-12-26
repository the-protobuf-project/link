"""Messages built from a call entry (spec 5.5, 6.7, 7.4, 7.7): the END behind an ITEM, the order of CANCEL, grants and END."""

import lk_pkt as P
from gen_strm_lib import callee, caller, pay
from gen_strm_sc2 import Sx
from lk_strm import END

PUB = "publish ch=3 id=32 ack=1 payload=01 -> WOULD_BLOCK"


def end_behind(v):
    """The END waits for the position behind an ITEM in flight or queued, and takes it when the ITEM is acknowledged (7.7)."""
    s = Sx(v, caller(2, 2))
    s.open()
    m = s.put(pay(1))
    s.o("end call=1 -> OK", "tx -")
    s.acked(m)
    s.acked(s.tx(s.m(END)))
    s.reply_in()
    s.o("tx -", "state OPEN")
    s.case("end_behind_item_in_flight", "7.7: the END reserves the position behind the ITEM in flight and goes at its final ACK")
    s = Sx(v, caller(2, 2))
    s.open()
    m = s.put(pay(1), take=False)
    s.o("end call=1 -> OK")
    s.tx(m)
    s.o("tx -")
    s.acked(m)
    s.acked(s.tx(s.m(END)))
    s.o("tx -", "state OPEN")
    s.case("end_behind_item_queued", "7.7: ITEM accepted and END accepted before any tx: the ITEM first, the END is never ahead of it")
    s = Sx(v, caller(2, 2))
    s.open()
    s.o("end call=1 -> OK")
    s.blocked(PUB, False)
    s.o("item call=1 payload=01 -> INVALID_ARGUMENT", "end call=1 -> INVALID_ARGUMENT")
    s.blocked("call ch=3 id=34 deadline=5000 payload=- -> WOULD_BLOCK", False)
    s.acked(s.tx(s.m(END)))
    s.o("tx -", "state OPEN")
    s.case("end_takes_free_position", "6.7, 7.7: an END at a free position holds it (WOULD_BLOCK, ITEM and END INVALID_ARGUMENT) and is the next tx")


def can_send_hint(v):
    """6.7, 7.4: the ITEM's slot is freed and CAN_SEND is reported although the END takes the position: WOULD_BLOCK again."""
    s = Sx(v, caller(2, 2))
    s.open()
    m = s.put(pay(1))
    s.o("end call=1 -> OK")
    s.blocked(PUB)
    s.acked(m)
    s.blocked(PUB, False)
    s.acked(s.tx(s.m(END)))
    s.o("publish ch=3 id=32 ack=1 payload=01 -> OK")
    s.tx(P.data(3, P.PUBLISH, 3, P.h_publish(32) + b"\x01", True))
    s.o("tx -", "state OPEN")
    s.case("end_can_send_is_a_hint", "6.7, 7.7: CAN_SEND at the ITEM's ACK, the END takes the position and is the next tx; CAN_SEND again at its ACK")


def grant_before_end(v):
    """5.5: when a grant and an END wait for the position, the grant goes first (before the END), whichever was asked first."""
    for first in ("end", "consume"):
        s = Sx(v, caller(2, 2))
        s.open()
        s.get(pay(1))
        m = s.put(pay(2))
        if first == "end":
            s.o("end call=1 -> OK")
            s.consume(1)
        else:
            s.consume(1)
            s.o("end call=1 -> OK")
        s.o("tx -")
        s.acked(m)
        s.grant_out()
        s.acked(s.tx(s.m(END)))
        s.o("tx -", "state OPEN")
        s.case("order_grant_then_end_%s_first" % first, "5.5, 7.7: ITEM in flight, END and a pending RGRANT wait: the RGRANT, then the END")


def cancel_grant_end(v):
    """5.5: call 1 needs a CANCEL, call 2 a grant, call 3 an END, all behind the ITEM of call 3: CANCEL, grant, END."""
    s1 = Sx(v, caller(2, 2))
    s1.open()
    s2, s3 = s1.sibling(2), s1.sibling(3)
    s2.start()
    s3.start()
    s2.get(pay(1))
    m = s3.put(pay(2))
    s3.o("end call=3 -> OK")
    s2.consume(1)
    s1.o("cancel call=1 -> OK", "got result call=1 status=1 payload=-", "tx -")
    s3.acked(m)
    s1.acked(s1.tx(s1.m(3)))
    s2.grant_out()
    s3.acked(s3.tx(s3.m(END)))
    s1.o("tx -", "state OPEN")
    s1.case("order_cancel_grant_end", "5.5: waiting on channel 3: the CANCEL of call 1, the RGRANT of call 2, the END of call 3, in that order")


def callee_grant_waits(v):
    """The GRANT of the callee waits behind an RITEM in flight; reply() is WOULD_BLOCK meanwhile (7.7, 14.5)."""
    s = Sx(v, callee(2, 2))
    s.open()
    s.get(pay(1))
    r = s.put(pay(2))
    s.consume(1)
    s.blocked("reply call=1 status=0 payload=- -> WOULD_BLOCK")
    s.acked(r)
    g = s.grant_out(ack=False)
    s.blocked("reply call=1 status=0 payload=- -> WOULD_BLOCK")
    s.acked(g)
    s.reply_out()
    s.o("tx -", "state OPEN")
    s.case("callee_grant_waits_behind_ritem", "7.7, 14.5: GRANT behind the RITEM in flight; reply() is WOULD_BLOCK until it is acknowledged")


def grant_replaced_behind_item(v):
    """4 and 7.7 rule 4: a grant that waits behind an ITEM is replaced by the newer limit and built when the position passes."""
    s = Sx(v, caller(2, 2))
    s.open()
    for i in range(2):
        s.get(pay(i))
    m = s.put(pay(9))
    s.consume(1)
    s.consume(1)
    s.o("tx -")
    s.acked(m)
    s.grant_out()
    s.o("tx -", "state OPEN")
    s.case("grant_waits_replaced_behind_item", "7.7 rule 4: two consumes behind an ITEM in flight: one RGRANT, limit 4, at the ITEM's ACK")


def grant_behind_request(v):
    """7.4, 7.7: an RITEM is delivered before the REQUEST has its final ACK; the grant waits for the REQUEST's ACK OK."""
    s = Sx(v, caller(2, 2))
    r = s.open(acked=False)
    s.get(pay(1))
    s.consume(1)
    s.o("tx -")
    s.acked(r)
    s.grant_out()
    s.o("tx -", "state OPEN")
    s.case("grant_waits_behind_request", "7.4, 7.7: RITEM delivered in Issued; the RGRANT waits for the REQUEST's final ACK OK")
