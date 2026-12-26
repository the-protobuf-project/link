"""Admission of the five stream kinds, 5.4 step 8: a message for a call with no open entry is answered OK and delivers nothing."""

import lk_pkt as P
import lk_strm as S
from gen_strm_lib import callee, caller, pay
from gen_strm_sc2 import Sx
from lk_wire import u16

NAMES = {S.ITEM: "item", S.END: "end", S.RGRANT: "rgrant", S.RITEM: "ritem", S.GRANT: "grant"}


def body(kind, call=1):
    """The message header and payload of a stream message for call: an item has one payload byte, a grant a limit of 5."""
    return u16(call) + (b"\x55" if kind in (S.ITEM, S.RITEM) else b"\x05" if kind in (S.GRANT, S.RGRANT) else b"")


def stray(s, kind, call=1, ch=3, seq=None):
    """Steps: the peer's message of this kind arrives for call; the answer is OK and nothing is delivered."""
    m = s.rx(s.raw(kind, body(kind, call), ch, seq))
    s.tx(P.ack_final(ch, 0, m.seq))
    s.o("tx -")
    return m


def callee_states(v):
    """ITEM, END and RGRANT for a served call that is not Handling: unknown, freed by a CANCEL, Reserved, Replying (14.5)."""
    for kind in (S.ITEM, S.END, S.RGRANT):
        name = NAMES[kind]
        s = Sx(v, callee(2, 2))
        s.open()
        stray(s, kind, 7)
        s.reply_out()
        s.o("tx -", "state OPEN")
        s.case("adm_%s_unknown_call_callee" % name, "5.4 step 8: %s for call 7, which is not served: OK, nothing delivered" % name.upper())
        s = Sx(v, callee(2, 2))
        s.open()
        c = s.rx(s.m(3))
        s.o("got event CALL_CANCELLED arg=1")
        s.answer(c)
        stray(s, kind)
        s.o("state OPEN")
        s.case("adm_%s_freed_callee" % name, "5.4 step 8, 14.5: %s for a call freed by a CANCEL: OK, nothing delivered" % name.upper())
        s = Sx(v, callee(2, 2))
        s.o(v.run(s.p, "open", True))
        r = s.m(P.REQUEST, bytes(range(20)))
        s.rx(r.pkts[0])
        s.o("tx -")
        stray(s, kind, 1, 2, 0)
        s.rx(r.pkts[1])
        s.o("got request ch=3 id=34 call=1 deadline=5000 payload=" + bytes(range(20)).hex().upper())
        s.answer(r)
        s.o("tx -", "state OPEN")
        s.case("adm_%s_reserved_callee" % name, "5.4 step 8, 14.5: %s on channel 2 while the REQUEST is only reserved: OK, "
               "nothing delivered" % name.upper())
        s = Sx(v, callee(2, 2))
        s.open()
        m = s.m(P.REPLY, arg=0)
        s.o("reply call=1 status=0 payload=- -> OK")
        s.tx(m)
        stray(s, kind)
        s.acked(m)
        s.o("tx -", "state OPEN")
        s.case("adm_%s_replying_callee" % name, "5.4 step 8, 7.3: %s while the call is REPLYING: dropped, answered OK" % name.upper())
    for kind in (S.RITEM, S.GRANT):
        s = Sx(v, callee(2, 2))
        s.open()
        stray(s, kind)
        s.reply_out()
        s.o("tx -", "state OPEN")
        s.case("adm_%s_wrong_table_callee" % NAMES[kind], "5.4 step 8, 7.1: %s looks in the issued calls; the callee has none: OK" % NAMES[kind].upper())


def caller_states(v):
    """RITEM and GRANT for an issued call that is not open: unknown, completed, Replied, Cancelling (14.4); and the wrong table."""
    for kind in (S.RITEM, S.GRANT):
        name = NAMES[kind]
        s = Sx(v, caller(2, 2))
        s.open()
        stray(s, kind, 7)
        s.reply_in()
        s.o("tx -", "state OPEN")
        s.case("adm_%s_unknown_call_caller" % name, "5.4 step 8: %s for call 7, which was not issued: OK, nothing delivered" % name.upper())
        s = Sx(v, caller(2, 2))
        s.open()
        s.reply_in()
        stray(s, kind)
        s.o("state OPEN")
        s.case("adm_%s_completed_caller" % name, "5.4 step 8, 14.4: %s after the call completed: OK, nothing delivered" % name.upper())
        s = Sx(v, caller(2, 2))
        r = s.open(acked=False)
        s.reply_in()
        stray(s, kind)
        s.acked(r)
        s.o("tx -", "state OPEN")
        s.case("adm_%s_replied_caller" % name, "5.4 step 8, 14.4: %s in Replied (the REQUEST is not acknowledged): OK, nothing delivered" % name.upper())
        s = Sx(v, caller(2, 2))
        s.open()
        s.o("cancel call=1 -> OK", "got result call=1 status=1 payload=-")
        c = s.tx(s.m(3))
        stray(s, kind)
        s.acked(c)
        s.o("tx -", "state OPEN")
        s.case("adm_%s_cancelling_caller" % name, "5.4 step 8, 14.4: %s in Cancelling: OK, nothing delivered" % name.upper())
    for kind in (S.ITEM, S.END, S.RGRANT):
        s = Sx(v, caller(2, 2))
        s.open()
        stray(s, kind)
        s.reply_in()
        s.o("tx -", "state OPEN")
        s.case("adm_%s_wrong_table_caller" % NAMES[kind], "5.4 step 8, 7.1: %s looks in the served calls; the caller has none: OK" % NAMES[kind].upper())


def issued_and_waiting(v):
    """RITEM and GRANT in Issued (the REQUEST has no final ACK yet) are taken like those of Waiting (14.4)."""
    s = Sx(v, caller(2, 2))
    r = s.open(acked=False)
    s.get(pay(1))
    s.acked(r)
    s.o("tx -", "state OPEN")
    s.case("adm_ritem_in_issued_delivered", "14.4: an RITEM in Issued is delivered")
    s = Sx(v, caller(2, 2))
    r = s.open(acked=False)
    s.grant_in(4)
    s.acked(r)
    for i in range(4):
        s.acked(s.put(pay(i)))
    s.put(pay(9), "WOULD_BLOCK")
    s.o("tx -", "state OPEN")
    s.case("adm_grant_in_issued_applied", "14.4: a GRANT in Issued sets the limit (4): four items go, the fifth is WOULD_BLOCK")
