"""Fragments vectors for the rules of 5.4 and 6.2 that the spec states after the check of the two cores: a repeat of the first
fragment with another total_len or other bytes, what restarts the reassembly timer, and the callee entry of a refused first
fragment."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_rel_frag_rx import HDR, frags  # noqa: E402
from gen_rel_lib import P, count, got_msg, pair, pl  # noqa: E402


def first(total=40, chunk=None, seq=0, ack=True):
    """A first fragment (offset 0) of channel 3 with 14 payload bytes (or chunk) and the given total_len."""
    return P.frag(3, P.PUBLISH, seq, 0, pl(14) if chunk is None else chunk, ack, total=total, header=HDR)


def tail(a, pk, ack=True):
    """Steps: fragments 1 and 2 arrive and the message of 40 bytes is delivered (and acknowledged) from the original data."""
    done = [a.rx(pk[2]), got_msg(3, 32, int(ack), pl(40))] + ([a.tx(P.ack_final(3, 0, 0))] if ack else []) + ["tx -"]
    return [a.rx(pk[1]), "tx -"] + done


def repeats(v):
    """A first fragment with the seq of an open slot and a payload shorter than total_len is a repeat, whatever its total_len
    and bytes: STALE_SEQ, the slot keeps its total_len and data (5.4 after step 9, 6.2 row 'slot, offset = 0')."""
    pk = frags(3)
    rows = (("longer_total_len", first(50), "total_len 50"), ("shorter_total_len", first(15), "total_len 15"),
            ("total_len_above_max_message", first(2000), "total_len 2000, no TOO_LARGE"),
            ("other_bytes", first(40, pl(14, 99)), "other bytes"))
    for name, rep, text in rows:
        for rel in (1, 0):
            a = pair("A", reliable=rel)
            ack = [] if rel else [a.tx(P.ack_progress(3, 0, 14))]
            v.case("frag_repeat_first_%s_%s" % (name, "reliable" if rel else "progress_ack"),
                   "5.4, 6.2: first fragment repeated with %s: STALE_SEQ%s, slot unchanged" % (
                       text, "" if rel else ", progress ACK 14"), a,
                   [v.run(a, "open"), a.rx(pk[0]), "tx -", a.rx(rep), ack, "tx -", count(STALE_SEQ=1, REFUSED_TOO_LARGE=0),
                    tail(a, pk)])


def restart(v):
    """The reassembly timer (3000 ms) restarts on a repeat of the first fragment and on a best-effort duplicate continuation
    (an acknowledged duplicate and gap: gen_rel_frag_rx); a stale best-effort first fragment never reaches the slot (6.2)."""
    a, pk, be = pair("A"), frags(3), frags(3, False, 7)
    old = frags(3, False, 5)
    ref = "6.2: the timer restarts on "
    done = [a.rx(pk[2]), got_msg(3, 32, 1, pl(40)), a.tx(P.ack_final(3, 0, 0)), "tx -"]
    v.case("frag_reasm_restart_first_repeat", ref + "a repeat of the first fragment (2000): the slot is alive at 3500", a,
           [v.run(a, "open"), a.rx(pk[0]), "tx -", "now 2000", a.rx(pk[0]), "tx -", count(STALE_SEQ=1), "now 3500",
            a.rx(pk[1]), "tx -", done])
    done = [a.rx(be[2]), got_msg(3, 32, 0, pl(40)), "tx -"]
    v.case("frag_reasm_restart_be_duplicate", ref + "a best-effort duplicate continuation (2000): the slot is alive at 3500", a,
           [v.run(a, "open"), a.rx(be[0]), "tx -", "now 100", a.rx(be[1]), "tx -", "now 2000", a.rx(be[1]), "tx -",
            count(STALE_SEQ=1), "now 3500", done])
    for name, stale, text in (("first_repeat", be[0], "a repeat of the first fragment"),
                              ("older_first", old[0], "an older first fragment (seq 5)")):
        v.case("frag_reasm_no_restart_be_stale_" + name, "5.2, 6.2: best effort, " + text + " (2000) never reaches the slot", a,
               [v.run(a, "open"), a.rx(be[0]), "tx -", "now 2000", a.rx(stale), "tx -", count(STALE_SEQ=1), "now 3500",
                a.rx(be[1]), "tx -", a.rx(be[2]), "tx -", count(NO_SLOT=2, STALE_SEQ=1)])


def callee_entry(v):
    """A first fragment of the slot's seq refused UNSUPPORTED or MALFORMED, and a slot that times out, free the reserved
    callee entry of the REQUEST in the slot (5.4 completion, 6.2): with max_calls 1 the next REQUEST is not BUSY."""
    head = P.h_request(33, 1, 5000)
    rq0 = P.frag(2, P.REQUEST, 0, 0, pl(10), True, total=40, header=head)
    nxt = lambda seq: P.data(2, P.REQUEST, seq, P.h_request(33, 2, 5000) + b"\x01", True)
    bad = {"malformed": (P.frag(2, P.REQUEST, 0, 0, b"", True, total=40, header=b"\x80"), 7, "a cut id varint"),
           "unsupported": (P.frag(2, 9, 0, 0, b"\xAA\xBB", True, total=40), 4, "an unknown kind")}
    for name, (pkt, status, text) in bad.items():
        b = pair("A", max_calls=1)
        v.case("frag_first_over_slot_%s_frees_callee_entry" % name, "5.4, 6.2: %s with the seq of the slot of a REQUEST: "
               "answered, slot and callee entry freed" % text, b,
               [v.run(b, "open"), b.rx(rq0), "tx -", b.rx(pkt), b.tx(P.ack_final(2, status, 0)), "tx -", b.rx(nxt(1)),
                "got request ch=2 id=33 call=2 deadline=5000 payload=01", b.tx(P.ack_final(2, 0, 1)), "tx -",
                count(REFUSED_BUSY=0)])
    b = pair("A", max_calls=1)
    v.case("frag_slot_timeout_frees_callee_entry", "5.4, 6.2: the slot of a REQUEST times out (3000): the callee entry is freed, "
           "the seq is not consumed", b,
           [v.run(b, "open"), b.rx(rq0), "tx -", "now 3000", "tx -", b.rx(nxt(0)),
            "got request ch=2 id=33 call=2 deadline=5000 payload=01", b.tx(P.ack_final(2, 0, 0)), "tx -", count(REFUSED_BUSY=0)])
