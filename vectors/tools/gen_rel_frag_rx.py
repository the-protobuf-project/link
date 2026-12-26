"""Receiver slots of fragments.linkvec: the pool, missing slots, TOO_LARGE, the reassembly timer (spec 6.2)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, Slot, clock, count, ends_of, got_msg, pair, pl  # noqa: E402
from gen_rel_vec import refused  # noqa: E402

HDR = P.h_publish(32)


def frags(ch, ack=True, seq=0, n=40):
    """The 20-byte fragments of an n-byte PUBLISH on channel ch."""
    return P.split(ch, P.PUBLISH, seq, HDR, pl(n), 20, ack)


def slots(v):
    """A full pool, a missing slot, a whole message and a complete FRAG that need none, TOO_LARGE."""
    a, ack = pair("A"), L.pair("A")
    hold = [a.rx(frags(1)[0]), "tx -", a.rx(frags(2)[0]), "tx -"]
    busy = [a.rx(frags(3)[0]), a.tx(P.ack_final(3, 1, 0)), count(REFUSED_BUSY=1), "tx -"]
    v.case("frag_pool_full_busy", "6.2: both slots held: a new acknowledged fragmented message is answered BUSY", a,
           [v.run(a, "open"), hold, busy, a.rx(frags(3)[1]), a.tx(P.ack_final(3, 1, 0)), "tx -", count(STALE_SEQ=1),
            refused(BUSY=1)])
    f1, s3 = frags(1), Slot(a, frags(3, seq=1), ends_of(frags(3, seq=1), HDR, 40), 8, False, ch=3, seq=1, payload=pl(40))
    v.case("frag_pool_busy_then_resend_takes_slot", "6.2, 6.6: a slot freed by a completion; the resend (seq 1) takes it", a,
           [v.run(a, "open"), hold, busy, a.rx(f1[1]), "tx -", a.rx(f1[2]), got_msg(1, 32, 1, pl(40)),
            a.tx(P.ack_final(1, 0, 0)), "tx -", s3.feed(0), s3.feed(1), s3.feed(2)])
    be = frags(3, False, 7)
    v.case("frag_pool_full_best_effort", "6.2: best effort with the pool full: BUSY counted, nothing sent; then NO_SLOT", a,
           [v.run(a, "open"), hold, a.rx(be[0]), count(REFUSED_BUSY=1), "tx -", a.rx(be[1]), count(NO_SLOT=1), "tx -"])
    v.case("frag_pool_full_whole_message", "6.2: a whole message needs no slot", a,
           [v.run(a, "open"), hold, L.delivered(a, 0, ch=3)])
    one = P.frag(3, P.PUBLISH, 0, 0, pl(5), True, total=5, header=HDR)
    v.case("frag_complete_in_one_packet", "6.2: a FRAG packet complete in itself needs no slot (pool full)", a,
           [v.run(a, "open"), hold, a.rx(one), got_msg(3, 32, 1, pl(5)), a.tx(P.ack_final(3, 0, 0)), count(REFUSED_BUSY=0),
            "tx -"])
    one = P.frag(3, P.PUBLISH, 7, 0, pl(5), False, total=5, header=HDR)
    v.case("frag_complete_in_one_packet_be", "6.2: the same best effort", a,
           [v.run(a, "open"), hold, a.rx(one), got_msg(3, 32, 0, pl(5)), count(REFUSED_BUSY=0), "tx -"])
    one = pair("A", rx_slots=1)
    s2 = Slot(one, frags(2), ends_of(frags(2), HDR, 40), 8, False, ch=2, payload=pl(40))
    v.case("frag_whole_message_frees_slot", "6.2: a whole current message of the key frees its slot (one slot in the pool)", one,
           [v.run(one, "open"), one.rx(frags(1)[0]), "tx -", L.delivered(one, 0), s2.feed(0), s2.feed(1), s2.feed(2)])
    v.case("frag_continuation_no_slot", "6.2: acknowledged continuation, no slot: BUSY, seq consumed, d = 255 repeats it", a,
           [v.run(a, "open"), a.rx(frags(3)[1]), a.tx(P.ack_final(3, 1, 0)), count(REFUSED_BUSY=1), "tx -",
            a.rx(frags(3)[2]), a.tx(P.ack_final(3, 1, 0)), "tx -", count(STALE_SEQ=1),
            refused(BUSY=1)])
    v.case("frag_continuation_no_slot_best_effort", "6.2: best-effort continuation, no slot: NO_SLOT, nothing sent", a,
           [v.run(a, "open"), a.rx(be[1]), count(NO_SLOT=1), "tx -"])
    b, big = pair("B"), [P.frag(3, P.PUBLISH, 0, 0, pl(14), True, total=257, header=HDR), P.frag(3, P.PUBLISH, 0, 14, pl(16, 14), True)]
    v.case("frag_too_large", "5.4 step 7: total_len 257 above max_message 256: TOO_LARGE, seq consumed, nothing stored", b,
           [v.run(b, "open", True), b.rx(big[0]), b.tx(P.ack_final(3, 2, 0)), count(REFUSED_TOO_LARGE=1), "tx -",
            b.rx(big[1]), b.tx(P.ack_final(3, 2, 0)), "tx -", count(STALE_SEQ=1),
            refused(TOO_LARGE=1)])
    big = [P.frag(3, P.PUBLISH, 7, 0, pl(14), False, total=257, header=HDR)]
    v.case("frag_too_large_best_effort", "3.6: best effort, counted as TOO_LARGE, nothing sent", b,
           [v.run(b, "open", True), b.rx(big[0]), count(REFUSED_TOO_LARGE=1), "tx -"])


def timeouts(v):
    """The reassembly timer: 3000 ms, restarted by every fragment of the message, silent."""
    a, pk = pair("A"), frags(3)
    ref = "6.2, 1: reassembly timeout 3000 ms"

    def slot():
        """A fresh receiver model for the 40-byte message on channel 3."""
        return Slot(a, pk, ends_of(pk, HDR, 40), 8, False, ch=3, payload=pl(40))
    s = slot()
    v.case("frag_reasm_timeout_then_busy", ref + ": freed at 3000, silently; a continuation then gets BUSY", a,
           [v.run(a, "open"), s.feed(0), "deadline 3000", "now 2999", "tx -", "deadline 3000", "now 3000", "tx -",
            "deadline -", a.rx(pk[1]), a.tx(P.ack_final(3, 1, 0)), count(REFUSED_BUSY=1), "tx -"])
    s = slot()
    v.case("frag_reasm_alive_at_2999", ref + ": a fragment at 2999 finds the slot; the timer restarts", a,
           [v.run(a, "open"), s.feed(0), "now 2999", s.feed(1), "deadline 5999", s.feed(2), "deadline -"])
    s = slot()
    v.case("frag_reasm_restart_duplicate", ref + ": a duplicate restarts the timer", a,
           [v.run(a, "open"), s.feed(0), "now 2000", s.feed(0), "deadline 5000", "now 4999", s.feed(1), "deadline 7999"])
    s = slot()
    v.case("frag_reasm_restart_gap", ref + ": a gap restarts the timer", a,
           [v.run(a, "open"), s.feed(0), "now 1000", s.feed(2), "deadline 4000", "now 3999", s.feed(1), "deadline 6999"])
    s = slot()
    v.case("frag_reasm_timeout_new_slot", ref + ": the seq is not consumed; a repeated first fragment takes a new slot", a,
           [v.run(a, "open"), s.feed(0), "now 3000", "tx -", s.feed(0), "deadline 6000", "now 3100", s.feed(1), s.feed(2)])


def timer_and_fragment(v):
    """The reassembly timer is due at 3000 and the next fragment arrives at exactly 3000 (clock 3000, then rx): the timer runs
    first and frees the slot silently (no seq consumed), so the fragment finds none (spec 1, 6.2)."""
    ref = "1, 6.2: reassembly timer due, a fragment arrives at 3000: the slot is gone first; "
    a, pk, be = pair("A"), frags(3), frags(3, False, 7)
    n = pair("A", reliable=0)
    for name, p, text in (("", a, "continuation BUSY"), ("_progress_acks", n, "BUSY in every mode")):
        v.case("frag_reasm_due_continuation" + name, ref + text, p,
               [v.run(p, "open"), p.rx(pk[0]), "tx -", clock(3000), p.rx(pk[1]), p.tx(P.ack_final(3, 1, 0)),
                count(REFUSED_BUSY=1), "tx -", "deadline -"])
    s = Slot(a, pk, ends_of(pk, HDR, 40), 8, False, ch=3, payload=pl(40))
    v.case("frag_reasm_due_first_fragment_again", ref + "the first fragment: a new slot", a,
           [v.run(a, "open"), a.rx(pk[0]), "tx -", clock(3000), s.feed(0), "deadline 6000", s.feed(1), s.feed(2),
            count(STALE_SEQ=0)])
    v.case("frag_reasm_due_continuation_best_effort", ref + "best effort: NO_SLOT", a,
           [v.run(a, "open"), a.rx(be[0]), "tx -", clock(3000), a.rx(be[1]), count(NO_SLOT=1), "tx -", "deadline -"])
