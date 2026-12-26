"""Fragments vectors, extra part: what is not checked on a continuation fragment (spec 5.4, 6.2) and the reassembly timer
that a BAD_FRAGMENT does not restart (6.2)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_rel_frag_rx import HDR, frags  # noqa: E402
from gen_rel_lib import P, Slot, count, delivered, ends_of, got_msg, pair, pl  # noqa: E402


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


def refused_whole_frees_slot(v):
    """A whole message, or a FRAG complete in itself, that admission refuses frees the slot of its key (5.4, 6.2)."""
    a = pair("A", rx_slots=1, max_calls=1)
    head = P.h_request(33, 1, 5000)
    first = P.frag(2, P.REQUEST, 0, 0, pl(10), True, total=40, header=head)
    dup = P.data(2, P.REQUEST, 0, head + b"\x01", True)
    other = P.data(1, P.REQUEST, 0, P.h_request(33, 2, 5000) + b"\x01", True)
    s = Slot(a, frags(3), ends_of(frags(3), HDR, 40), 8, False, ch=3, payload=pl(40))
    v.case("frag_refused_whole_frees_slot_and_entry", "6.2, 5.4: a whole REQUEST refused MALFORMED (call_id open) frees the "
           "slot and its entry", a,
           [v.run(a, "open"), a.rx(first), "tx -", a.rx(dup), a.tx(P.ack_final(2, 7, 0)), count(REFUSED_MALFORMED=1), "tx -",
            a.rx(other), "got request ch=1 id=33 call=2 deadline=5000 payload=01", a.tx(P.ack_final(1, 0, 0)), "tx -",
            s.feed(0), s.feed(1), s.feed(2), count(REFUSED_BUSY=0)])
    b = pair("A", rx_slots=1)
    bad = P.frag(3, P.PUBLISH, 0, 0, pl(5), True, total=5, header=P.h_publish(99))
    s = Slot(b, frags(1), ends_of(frags(1), HDR, 40), 8, False, ch=1, payload=pl(40))
    v.case("frag_refused_complete_in_itself_frees_slot", "6.2, 5.4: a FRAG complete in itself refused UNKNOWN_ID frees the "
           "slot of its key", b,
           [v.run(b, "open"), b.rx(frags(3)[0]), "tx -", b.rx(bad), b.tx(P.ack_final(3, 3, 0)), count(REFUSED_UNKNOWN_ID=1),
            "tx -", s.feed(0), s.feed(1), s.feed(2), count(REFUSED_BUSY=0)])


def first_over_slot(v, name, ref, p, bad, status, refused):
    """Acknowledged: the first fragment with the seq of the open slot is answered (final ACK status), which frees the slot:
    a later fragment of the old message is a d = 255 copy (the final ACK again, STALE_SEQ only), seq 1 is accepted."""
    pk, key = frags(3), "REFUSED_" + refused
    s = Slot(p, pk, ends_of(pk, HDR, 40), 8, False, ch=3, payload=pl(40))
    v.case("frag_first_over_slot_" + name, "5.4, 6.2: " + ref, p,
           [v.run(p, "open"), s.feed(0), p.rx(bad), p.tx(P.ack_final(3, status, 0)), "tx -", count(**{"STALE_SEQ": 0, key: 1}),
            p.rx(pk[1]), p.tx(P.ack_final(3, status, 0)), "tx -", count(**{"STALE_SEQ": 1, key: 1}), delivered(p, 1, ch=3),
            count(REFUSED_BUSY=0, NO_SLOT=0)])


def first_over_slot_best_effort(v, name, ref, bad):
    """Best effort: the same seq as the open slot is STALE_SEQ in 5.2, before the header is read: no answer, no REFUSED
    counter, the slot stays and the message is delivered."""
    a, be = pair("A"), frags(3, False, 7)
    v.case("frag_be_first_over_slot_" + name + "_stale_slot_stays", "5.2, 6.2: " + ref, a,
           [v.run(a, "open"), a.rx(be[0]), "tx -", a.rx(bad), "tx -", count(STALE_SEQ=1, REFUSED_MALFORMED=0,
            REFUSED_UNSUPPORTED=0), a.rx(be[1]), "tx -", a.rx(be[2]), got_msg(3, 32, 0, pl(40)), "tx -",
            count(NO_SLOT=0, STALE_SEQ=1)])


def unreadable_header_over_slot(v):
    """Offset 0 with the seq of an open slot and a header that cannot be read runs steps 1 to 5 of 5.4 like any first
    fragment: UNSUPPORTED or MALFORMED ends the message of that seq (acknowledged), whatever total_len says; one
    longer than total_len is dropped by step 6 and the slot stays."""
    cut = lambda n, ack=True, seq=0: P.frag(3, P.PUBLISH, seq, 0, b"", ack, total=n, header=b"\x80")
    kind = lambda n, ack=True, seq=0: P.frag(3, 9, seq, 0, b"\xAA\xBB", ack, total=n)
    M, U = P.MALFORMED, P.UNSUPPORTED
    first_over_slot(v, "truncated_header_malformed_frees_slot", "a cut id varint, length = total_len (1): final ACK "
                    "MALFORMED, slot freed", pair("A"), cut(1), M, "MALFORMED")
    first_over_slot(v, "truncated_header_total_40_malformed_frees_slot", "a cut id varint, total_len 40: final ACK "
                    "MALFORMED, slot freed", pair("A"), cut(40), M, "MALFORMED")
    first_over_slot(v, "unknown_kind_unsupported_frees_slot_no_progress_ack", "unknown kind, progress ACKs in use: "
                    "final ACK UNSUPPORTED, no progress ACK, slot freed",
                    pair("A", reliable=0), kind(2), U, "UNSUPPORTED")
    first_over_slot(v, "unknown_kind_total_40_unsupported_frees_slot", "an unknown kind, total_len 40: final ACK "
                    "UNSUPPORTED, slot freed", pair("A"), kind(40), U, "UNSUPPORTED")
    first_over_slot_best_effort(v, "truncated_header", "a cut id varint, same best-effort seq: STALE_SEQ, no answer", cut(1, False, 7))
    first_over_slot_best_effort(v, "unknown_kind", "an unknown kind, same best-effort seq: STALE_SEQ, no answer", kind(2, False, 7))
    a, pk = pair("A"), frags(3)
    long = P.frag(3, P.PUBLISH, 0, 0, pl(20), True, total=14, header=HDR)
    s = Slot(a, pk, ends_of(pk, HDR, 40), 8, False, ch=3, payload=pl(40))
    v.case("frag_first_over_slot_longer_than_total_bad_fragment_slot_stays", "5.4 step 6: a readable first fragment longer "
           "than total_len, seq of an open slot: BAD_FRAGMENT, slot stays", a,
           [v.run(a, "open"), s.feed(0), a.rx(long), count(BAD_FRAGMENT=1, STALE_SEQ=0), "tx -", s.feed(1), s.feed(2),
            count(REFUSED_BUSY=0)])
