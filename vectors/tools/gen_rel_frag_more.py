"""Fragments vectors, extra part: what is not checked on a continuation fragment (spec 5.4, 6.2) and the reassembly timer
that a BAD_FRAGMENT does not restart (6.2)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_rel_frag_rx import HDR, frags  # noqa: E402
from gen_rel_lib import P, count, delivered, got_msg, pair, pl  # noqa: E402


def kind_of(pkt, kind):
    """The packet with another kind nibble in byte 1 (the receiver ignores it in a continuation, 3.2 rule 5)."""
    return pkt[:1] + bytes([(pkt[1] & 0xF0) | kind]) + pkt[2:]


def continuation(v):
    """No ACKREQ rule, no kind check and no NOT_OPEN answer on a continuation fragment (5.4 admission, 6.2)."""
    a, be, ack = pair("A"), frags(3, False, 7), frags(3)
    v.case("frag_continuation_kind_not_checked", "3.2 rule 5, 5.4: the kind nibble of a continuation is ignored: no PROTOCOL, no "
           "UNSUPPORTED", a,
           [v.run(a, "open"), a.rx(be[0]), "tx -", a.rx(kind_of(be[1], 1)), "tx -", a.rx(kind_of(be[2], 1)),
            got_msg(3, 32, 0, pl(40)), "tx -", a.rx(ack[0]), "tx -", a.rx(kind_of(ack[1], 6)), "tx -",
            a.rx(kind_of(ack[2], 6)), got_msg(3, 32, 1, pl(40)), a.tx(P.ack_final(3, 0, 0)), "tx -",
            count(PROTOCOL=0, REFUSED_UNSUPPORTED=0)])
    v.case("frag_continuation_not_receive_ready", "5.4, 6.2: not receive-ready: a continuation with no slot is BUSY or NO_SLOT, "
           "not NOT_OPEN", a,
           [v.run(a, "estab"), a.rx(ack[1]), a.tx(P.ack_final(3, 1, 0)), count(REFUSED_BUSY=1, REFUSED_NOT_OPEN=0), "tx -",
            a.rx(be[1]), count(NO_SLOT=1), "tx -", "state ESTABLISHED"])


def no_restart(v):
    """A fragment dropped as BAD_FRAGMENT does not restart the reassembly timer: the slot is freed at 3000 (6.2)."""
    a, pk = pair("A"), frags(3)
    for name, bad, text in (("overshoot", P.frag(3, P.PUBLISH, 0, 14, pl(30, 14), True), "past total_len"),
                            ("empty", P.frag(3, P.PUBLISH, 0, 14, b"", True), "empty")):
        v.case("frag_reasm_bad_fragment_no_restart_" + name, "6.2: BAD_FRAGMENT (%s) at 2000 does not restart the timer: "
               "the slot goes at 3000" % text, a,
               [v.run(a, "open"), a.rx(pk[0]), "tx -", "deadline 3000", "now 2000", a.rx(bad), count(BAD_FRAGMENT=1), "tx -",
                "deadline 3000", "now 3000", "tx -", "deadline -", a.rx(pk[1]), a.tx(P.ack_final(3, 1, 0)),
                count(REFUSED_BUSY=1), "tx -"])


def complete_over_open_slot(v):
    """A FRAG complete in itself with the seq of an open slot is the current message: delivered, slot freed (5.2, 6.2)."""
    a = pair("A")
    first = P.frag(3, P.PUBLISH, 0, 0, pl(10), True, total=100, header=HDR)
    whole = P.frag(3, P.PUBLISH, 0, 0, pl(5), True, total=5, header=HDR)
    old = P.frag(3, P.PUBLISH, 0, 10, pl(10, 10), True)
    v.case("frag_complete_over_open_slot_delivered", "6.2 row 1: offset 0, length = total_len (5), same seq as the open slot "
           "(total_len 100): delivered, slot freed", a,
           [v.run(a, "open"), a.rx(first), "tx -", a.rx(whole), got_msg(3, 32, 1, pl(5)), a.tx(P.ack_final(3, 0, 0)), "tx -",
            count(STALE_SEQ=0, REFUSED_BUSY=0), a.rx(old), a.tx(P.ack_final(3, 0, 0)), "tx -", count(STALE_SEQ=1),
            delivered(a, 1, ch=3), count(NO_SLOT=0)])
