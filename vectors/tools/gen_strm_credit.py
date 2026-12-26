"""Credit rules 1 to 3 of spec 7.7: WOULD_BLOCK at the limit, CAN_SEND on a grant, and when a grant is due (W = 1, 2, 3, 4, 15)."""

from gen_strm_lib import Sc, callee, caller, pay

ROLES = (("caller", caller), ("callee", callee))


def at_limit(v):
    """Rule 1: sent = limit gives WOULD_BLOCK (nothing sent, no timer runs); a grant that raises the limit gives CAN_SEND."""
    for who, mk in ROLES:
        s = Sc(v, mk(2, 2))
        s.open()
        for i in (1, 2):
            s.acked(s.put(pay(i)))
        s.put(pay(3), "WOULD_BLOCK")
        s.o("now 4000", "tx -")
        s.grant_in(3)
        s.acked(s.put(pay(3)))
        s.put(pay(4), "WOULD_BLOCK")
        s.o("tx -", "state OPEN")
        s.case("credit_block_%s" % who, "7.7 rule 1, 6.7: %s: the 3rd item is WOULD_BLOCK until a grant; CAN_SEND once" % who)
        s = Sc(v, mk(2, 2))
        s.open()
        for i in (1, 2):
            s.acked(s.put(pay(i)))
        s.put(pay(3), "WOULD_BLOCK")
        s.put(pay(3), "WOULD_BLOCK")
        s.grant_in(3)
        s.grant_in(3)
        s.acked(s.put(pay(3)))
        s.o("tx -", "state OPEN")
        s.case("credit_can_send_once_%s" % who, "6.7, 7.7: %s: two refused sends, one grant: one CAN_SEND; a repeat grant none" % who)
        s = Sc(v, mk(1, 1))
        s.open()
        s.grant_in(2)
        s.acked(s.put(pay(1)))
        s.grant_in(3)
        s.o("tx -", "state OPEN")
        s.case("credit_grant_no_flag_%s" % who, "7.7 rule 5, 6.7: %s: a grant that raises the limit reports CAN_SEND only with the flag" % who)


def no_credit_needed(v):
    """Rule 1: END, CANCEL, REPLY and the grants need no credit (and no transmit slot) at sent = limit."""
    s = Sc(v, caller(2, 2))
    s.open()
    for i in (1, 2):
        s.acked(s.put(pay(i)))
    s.put(pay(3), "WOULD_BLOCK")
    s.o("end call=1 -> OK")
    s.acked(s.tx(s.m(5)))
    s.o("tx -", "state OPEN")
    s.case("credit_end_at_limit", "7.7 rule 1: the END needs no credit: sent = limit, END goes (a refused item set the flag: CAN_SEND)")
    s = Sc(v, caller(2, 2))
    s.open()
    for i in (1, 2):
        s.acked(s.put(pay(i)))
    s.o("cancel call=1 -> OK", "got result call=1 status=1 payload=-")
    s.acked(s.tx(s.m(3)))
    s.o("tx -", "state OPEN")
    s.case("credit_cancel_at_limit", "7.7 rule 1: the CANCEL needs no credit")
    s = Sc(v, callee(2, 2))
    s.open()
    for i in (1, 2):
        s.acked(s.put(pay(i)))
    s.put(pay(3), "WOULD_BLOCK")
    s.reply_out(0, b"")
    s.o("tx -", "state OPEN")
    s.case("credit_reply_at_limit", "7.7 rule 1: the REPLY needs no credit: sent = limit, the REPLY goes")
    for who, mk in ROLES:
        s = Sc(v, mk(2, 2))
        s.open()
        for i in (1, 2):
            s.acked(s.put(pay(i)))
        s.get(pay(9))
        s.consume(1)
        s.grant_out()
        s.o("tx -", "state OPEN")
        s.case("credit_grant_at_limit_%s" % who, "7.7 rule 1: %s: a grant needs no credit: its own stream is at the limit" % who)


def threshold(v):
    """Rules 2 and 3: after every consume the receiver tests (limit - granted) >= ceil(W / 2); W = 1, 2, 3, 4, 15."""
    for who, mk in ROLES:
        for w in (1, 2, 3, 4, 15):
            s = Sc(v, mk(w, 2))
            s.open()
            for i in range(w):
                s.get(pay(i))
            for _ in range(w):
                s.grant_out() if s.consume(1) else s.o("tx -")
            for i in range((s.rcv.granted - s.rcv.received) % 256):
                s.get(pay(100 + i))
            s.o("tx -", "state OPEN")
            s.case("threshold_w%d_%s" % (w, who), "7.7 rules 2, 3: %s, W=%d: a grant after every %d consumed, with the limit" % (who, w, -(-w // 2)))


def consume_many(v):
    """Rule 3: one consume of several items tests once; a grant below the threshold waits for the next consume."""
    for who, mk in ROLES:
        s = Sc(v, mk(4, 2))
        s.open()
        for i in range(4):
            s.get(pay(i))
        s.consume(4)
        s.grant_out()
        s.o("tx -", "state OPEN")
        s.case("consume_all_at_once_%s" % who, "7.7 rule 3: %s: W=4, 4 items taken in one call: one grant with limit 8" % who)
        s = Sc(v, mk(15, 2))
        s.open()
        for i in range(15):
            s.get(pay(i))
        s.consume(7)
        s.o("tx -")
        s.consume(1)
        s.grant_out()
        s.consume(7)
        s.o("tx -", "state OPEN")
        s.case("consume_threshold_split_%s" % who, "7.7 rule 3: %s: W=15: 7 taken: no grant (8 needed); 1 more: a grant; 7 more: none" % who)
