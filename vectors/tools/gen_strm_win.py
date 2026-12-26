"""stream_window 0 and the HELLO byte 15 (spec 3.4, 5.4 steps 2 to 4, 6.7, 7.7): no streaming on either side."""

import lk_pkt as P
import lk_strm as S
from gen_rel_vec import refused
from gen_strm_adm import NAMES, body
from gen_strm_adm2 import HERE
from gen_strm_lib import callee, caller, pay
from gen_strm_sc2 import Sx
from lk_out import count

WS = (0, 1, 2, 3, 4, 7, 8, 15)


def hello_byte(v):
    """3.4: byte 15 of the HELLO is RELIABLE in bit 0 and stream_window in bits 7-4; 0 gives 01, the byte of a build without streaming."""
    for w in WS:
        for who, mk in (("a", caller), ("b", callee)):
            p = mk(w, 2)
            v.case("hello_byte15_w%d_%s" % (w, who), "3.4: own stream_window %d: byte 15 of the HELLO is %02X" % (w, 1 | w << 4), p,
                   [v.run(p, "hello", who == "b"), "tx -"])
    for w in WS:
        p = caller(2, w)
        s = Sx(v, p)
        s.o(v.run(p, "estab"))
        s.o("state ESTABLISHED")
        s.case("hello_peer_w%d" % w, "3.4: the peer's stream_window %d is taken from its HELLO; ESTABLISHED" % w)


def peer_limit(v):
    """7.7: the limit of a sender starts at the peer's W (frozen at ESTABLISHED): W items go, the next is WOULD_BLOCK."""
    for w in (1, 2, 3, 4, 15):
        s = Sx(v, caller(2, w))
        s.open()
        for i in range(w):
            s.acked(s.put(pay(i)))
        s.put(pay(99), "WOULD_BLOCK")
        s.o("tx -", "state OPEN")
        s.case("limit_starts_at_peer_w%d" % w, "7.7: the peer's W is %d: %d items go, the next is WOULD_BLOCK" % (w, w))
    p = caller(2, 2)
    s = Sx(v, p)
    s.o(v.run(p, "estab"))
    s.o("state ESTABLISHED")
    s.case("hello_peer_reserved_bits", "3.4: reserved bits 3-2 of byte 15 are ignored: HELLO with 2D is W = 2")


def local_zero(v):
    """6.7, 7.7: with W = 0 on either side a send of an ITEM, END or RITEM is UNSUPPORTED, nothing is sent, no flag; NOT_FOUND first."""
    for sw, psw in ((0, 2), (2, 0), (0, 0)):
        tag = "w%d_peer_w%d" % (sw, psw)
        s = Sx(v, caller(sw, psw))
        s.open()
        s.o("item call=1 payload=01 -> UNSUPPORTED", "end call=1 -> UNSUPPORTED", "item call=9 payload=01 -> NOT_FOUND", "tx -")
        s.reply_in()
        s.o("tx -", "state OPEN")
        s.case("window0_send_caller_" + tag, "6.7, 7.7: own W %d, peer W %d: ITEM and END are UNSUPPORTED, call 9 is NOT_FOUND first" % (sw, psw))
        s = Sx(v, callee(sw, psw))
        s.open()
        s.o("ritem call=1 payload=01 -> UNSUPPORTED", "ritem call=9 payload=01 -> NOT_FOUND", "tx -")
        s.reply_out()
        s.o("tx -", "state OPEN")
        s.case("window0_send_callee_" + tag, "6.7, 7.7: own W %d, peer W %d: RITEM is UNSUPPORTED, call 9 is NOT_FOUND first" % (sw, psw))


def incoming_zero(v):
    """5.4 step 4: a side with W = 0 answers every stream kind UNSUPPORTED, whatever the call and the header (steps 5 and 8 do not run)."""
    for kind in (S.ITEM, S.END, S.RGRANT, S.RITEM, S.GRANT):
        for who, mk in (("callee", callee), ("caller", caller)):
            s = Sx(v, mk(0, 2))
            s.open()
            for call in (1, 7, 0):
                m = s.rx(s.raw(kind, body(kind, call)))
                s.tx(P.ack_final(3, 4, m.seq))
            s.o(refused(UNSUPPORTED=3), "tx -", "state OPEN")
            s.case("window0_%s_%s" % (NAMES[kind], who), "5.4 step 4, 7.7: W = 0 (%s): %s for call 1, 7 and 0: UNSUPPORTED" % (who, NAMES[kind].upper()))
    s = Sx(v, callee(0, 2))
    s.open()
    s.rx(s.raw(S.ITEM, body(S.ITEM), ack=False))
    s.o("tx -", count(PROTOCOL=0), refused(UNSUPPORTED=1), "state OPEN")
    s.case("window0_without_ackreq", "5.4 steps 2 and 4: W = 0: a best-effort ITEM is an unknown kind: REFUSED_UNSUPPORTED, no ACK, not PROTOCOL")
    s = Sx(v, callee(0, 2))
    s.o(v.run(s.p, "estab", True))
    m = s.rx(s.raw(S.ITEM, body(S.ITEM)))
    s.tx(P.ack_final(3, 5, m.seq))
    s.o(refused(NOT_OPEN=1), "state ESTABLISHED")
    s.case("window0_not_open_first", "5.4 steps 3 and 4: W = 0, not receive-ready: NOT_OPEN (step 3 first), not UNSUPPORTED")
