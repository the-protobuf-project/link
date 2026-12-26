"""Admission, part 3 (5.4 steps 3, 4, 7, 9; 7.3): fragmented items, items above max_message, handler results, kinds 9 to 15, NOT_OPEN."""

import lk_pkt as P
import lk_strm as S
from gen_rel_vec import refused
from gen_strm_adm import NAMES, body
from gen_strm_adm2 import HERE
from gen_strm_lib import callee, caller, pay
from gen_strm_sc2 import Sx
from lk_out import count
from lk_wire import u16

ALLOWED = [("busy", "BUSY", 1), ("no_handler", "NO_HANDLER", 6), ("unknown_id", "UNKNOWN_ID", 3), ("unsupported", "UNSUPPORTED", 4),
           ("malformed", "MALFORMED", 7)]
NOT_ALLOWED = ["WOULD_BLOCK", "NOT_OPEN", "TOO_LARGE", "NO_CODEC", "NOT_FOUND"]
ROLES = (("callee", callee), ("caller", caller))


def fragmented(v):
    """A 40-byte item in three packets: delivered with the last one (5.4 step 8 at the first fragment, completion at the last); sent in three."""
    for who, mk in ROLES:
        s = Sx(v, mk(2, 2))
        s.open()
        m = s.m(s.k_in, bytes(range(40)))
        assert len(m.pkts) == 3
        for k, pk in enumerate(m.pkts):
            s.rx(pk)
            if k < 2:
                s.o("tx -")
        s.o("got %s call=1 payload=%s" % ("ritem" if s.caller else "item", bytes(range(40)).hex().upper()))
        s.rcv.deliver()
        s.answer(m)
        s.consume(1)
        s.grant_out()
        s.o("tx -", "state OPEN")
        s.case("adm_item_fragmented_%s" % who, "5.4, 6.2: %s: a 40-byte item in 3 fragments is delivered with the last one" % who)
        s = Sx(v, mk(2, 2))
        s.open()
        s.acked(s.put(bytes(range(40))))
        s.o("tx -", "state OPEN")
        s.case("adm_item_fragmented_send_%s" % who, "6.1, 7.7: %s sends a 40-byte item as 3 packets with one seq" % who)


def fragmented_refused(v):
    """The answer is given at the first fragment (step 8: OK, MALFORMED; step 7: TOO_LARGE; step 9: BUSY); later fragments are copies."""
    for who, mk in ROLES:
        for name, st, kw, call, first in (("outside_window", 7, {}, 1, True), ("too_large", 2, {"max_message": 16}, 1, False),
                                          ("no_entry", 0, {}, 7, False)):
            s = Sx(v, mk(1, 2, **kw))
            s.open()
            if first:
                s.get(pay(0))
            m = s.raw(s.k_in, u16(call), 3, None)
            pk = P.split(3, s.k_in, m.seq, u16(call), bytes(range(40)), 20, True)
            for k, x in enumerate(pk):
                s.rx(x)
                s.tx(P.ack_final(3, st, m.seq))
            s.o("count STALE_SEQ=2", "tx -", "state OPEN")
            s.case("adm_item_fragments_%s_%s" % (name, who), "5.4, 5.2: %s, fragmented item, %s: answered at the first fragment, copies repeat it" % (who, name.replace("_", " ")))
    s = Sx(v, callee(2, 2, rx_slots=1))
    s.open()
    p1 = P.split(1, 0, 0, P.h_publish(32), bytes(range(40)), 20, True)
    s.rx(p1[0])
    m = s.raw(S.ITEM, u16(1))
    s.rx(P.split(3, S.ITEM, m.seq, u16(1), bytes(range(40)), 20, True)[0])
    s.tx(P.ack_final(3, 1, m.seq))
    s.o("count REFUSED_BUSY=1", "tx -", "state OPEN")
    s.case("adm_item_fragmented_no_slot", "5.4 step 9, 6.2: the first fragment of an item finds no free slot: BUSY")


def too_large(v):
    """5.4 step 7 comes before step 8: an item above max_message is TOO_LARGE, also with the window full or no entry; 16 bytes go."""
    for who, mk in ROLES:
        for name, call, full in (("open", 1, False), ("window_full", 1, True), ("no_entry", 7, False)):
            s = Sx(v, mk(1, 2, max_message=16))
            s.open()
            if full:
                s.get(pay(0))
            m = s.rx(s.raw(s.k_in, u16(call) + bytes(17)))
            s.tx(P.ack_final(3, 2, m.seq))
            s.o(refused(TOO_LARGE=1), "tx -")
            if name == "open":
                s.get(bytes(16))
            s.o("state OPEN")
            s.case("adm_item_above_max_message_%s_%s" % (name, who), "5.4 step 7: %s: 17-byte item, max_message 16, %s: TOO_LARGE" % (who, name.replace("_", " ")))


def handler_results(v):
    """7.3: every result of the item handler is the final status; one Link cannot use is MALFORMED with HANDLER_BAD_RESULT; the item is not counted."""
    for who, mk in ROLES:
        for name, res, st in ALLOWED + [("bad_" + r.lower(), r, 7) for r in NOT_ALLOWED]:
            s = Sx(v, mk(1, 2))
            s.open()
            s.o("on_item -> " + res)
            s.get(pay(1), st)
            s.o(count(HANDLER_BAD_RESULT=1) if name.startswith("bad_") else count(HANDLER_BAD_RESULT=0),
                refused(**{"MALFORMED" if st == 7 else res: 1}), "on_item -> OK")
            s.get(pay(2))
            s.o("tx -", "state OPEN")
            s.case("item_handler_%s_%s" % (name, who), "7.3: %s: item handler returns %s: final ACK %d, item not counted" % (who, res, st))


def reserved_kinds(v):
    """5.4 step 4: the kinds 9 to 15 are answered UNSUPPORTED (best effort: dropped, counted)."""
    for who, mk in ROLES:
        for kind in range(9, 16):
            s = Sx(v, mk(2, 2))
            s.open()
            m = s.rx(s.raw(kind, u16(1) + b"\x55"))
            s.tx(P.ack_final(3, 4, m.seq))
            s.o(refused(UNSUPPORTED=1), "tx -", "state OPEN")
            s.case("adm_kind_%d_%s" % (kind, who), "5.4 step 4, 7.1: kind %d is reserved: UNSUPPORTED, nothing delivered (%s)" % (kind, who))
    s = Sx(v, callee(2, 2))
    s.open()
    s.rx(s.raw(9, u16(1), ack=False))
    s.o(refused(UNSUPPORTED=1), "tx -", "state OPEN")
    s.case("adm_kind_9_best_effort", "5.4 step 4, 3.6: kind 9 without ACKREQ: dropped, counted REFUSED_UNSUPPORTED")


def not_open(v):
    """5.4 step 3 comes before step 4: a stream kind before this side is receive-ready is answered NOT_OPEN."""
    for kind in (S.ITEM, S.END, S.RGRANT, S.RITEM, S.GRANT):
        s = Sx(v, HERE[kind](2, 2))
        s.o(v.run(s.p, "estab", not s.caller))
        m = s.rx(s.raw(kind, body(kind)))
        s.tx(P.ack_final(3, 5, m.seq))
        s.o(refused(NOT_OPEN=1), "tx -", "state ESTABLISHED")
        s.case("adm_%s_not_open" % NAMES[kind], "5.4 step 3: %s before receive-ready: NOT_OPEN, nothing delivered" % NAMES[kind].upper())
