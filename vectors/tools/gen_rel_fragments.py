"""Generator of vectors/fragments.linkvec: fragmenting and reassembling (spec 6.1, 6.2); the rest is in gen_rel_frag_rx."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_dflt_rel  # noqa: E402
import gen_rel_frag_more  # noqa: E402
import gen_rel_frag_rule  # noqa: E402
import gen_rel_frag_rx  # noqa: E402
import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, Slot, count, ends_of, got_msg, got_res, pair, pl  # noqa: E402
from gen_rel_vec import NVec  # noqa: E402
from lk_out import publish  # noqa: E402

HDR = P.h_publish(32)


def sender(v):
    """The sender cuts 40 and 1024 bytes at 20-byte packets and 1024 bytes at 244 (6.1: fill every packet but the last)."""
    for name, a, n, ack in (("40_at_20", pair("A"), 40, True), ("40_at_20_best_effort", pair("A"), 40, False),
                            ("1024_at_20", pair("A", peer=dict(max_message=1024)), 1024, True),
                            ("1024_at_244", pair("A", mtu=244, peer=dict(max_message=1024)), 1024, True)):
        pk = P.split(3, P.PUBLISH, 0, HDR, pl(n), a.size(), ack)
        steps = [v.run(a, "open"), publish(3, 32, ack, pl(n)), [a.tx(x) for x in pk], "tx -"]
        steps += [a.rx(P.ack_final(3, 0, 0)), got_res(0, 0), "tx -"] if ack else ["deadline -"]
        v.case("frag_send_" + name, "6.1: %d packets of %d bytes for %d payload bytes%s" % (
            len(pk), a.size(), n, "" if ack else ", best effort: nothing is kept"), a, steps)


def receiver_in_order(v):
    """The receiver takes the fragments in order, acknowledged and best effort."""
    a = pair("A")
    for n, size in ((40, 20), (1024, 20), (1024, 244)):
        pk = P.split(3, P.PUBLISH, 0, HDR, pl(n), size, True)
        s = Slot(a, pk, ends_of(pk, HDR, n), 8, False, ch=3, payload=pl(n))
        v.case("frag_recv_in_order_%d_at_%d" % (n, size), "6.2: %d fragments in order, one message, one final ACK" % len(pk),
               a, [v.run(a, "open"), [s.feed(i) for i in range(len(pk))]])
    be = P.split(3, P.PUBLISH, 7, HDR, pl(40), 20, False)
    v.case("frag_recv_in_order_best_effort", "6.2: best effort, in order: delivered, nothing is sent", a,
           [v.run(a, "open"), [[a.rx(x), "tx -"] for x in be[:-1]], a.rx(be[-1]), got_msg(3, 32, 0, pl(40)), "tx -"])


def gap_and_duplicates(v):
    """GAP and duplicates, acknowledged (progress ACK only when in use) and best effort."""
    a, pk = pair("A"), P.split(3, P.PUBLISH, 0, HDR, pl(40), 20, True)
    ends = ends_of(pk, HDR, 40)

    def slot(p=a, ack=False):
        """A fresh receiver model for the 40-byte message."""
        return Slot(p, pk, ends, p.cfg["frag_window"], ack, ch=3, payload=pl(40))
    s = slot()
    v.case("frag_gap_reliable", "6.2: offset above next_offset is a gap: dropped, no progress ACK when both are RELIABLE", a,
           [v.run(a, "open"), s.feed(0), s.feed(2), count(GAP=1), s.feed(1), s.feed(2)])
    s = slot()
    v.case("frag_duplicate_first_reliable", "6.2: a repeat of the first fragment is STALE_SEQ, the slot stays", a,
           [v.run(a, "open"), s.feed(0), s.feed(0), count(STALE_SEQ=1), s.feed(1), s.feed(2)])
    s = slot()
    v.case("frag_duplicate_middle_reliable", "6.2: offset below next_offset is a duplicate", a,
           [v.run(a, "open"), s.feed(0), s.feed(1), s.feed(1), count(STALE_SEQ=1), s.feed(2)])
    s, over = slot(), P.frag(3, P.PUBLISH, 0, 10, pl(10, 10), True)
    v.case("frag_duplicate_overlap", "6.2: offset 10 below next_offset 14 is a duplicate although it extends beyond it", a,
           [v.run(a, "open"), s.feed(0), a.rx(over), "tx -", count(STALE_SEQ=1), s.feed(1), s.feed(2)])
    p70 = P.split(3, P.PUBLISH, 0, HDR, pl(70), 20, True)
    n4 = pair("A", reliable=0, frag_window=4)
    s = Slot(n4, p70, ends_of(p70, HDR, 70), 4, True, ch=3, payload=pl(70))
    v.case("frag_gap_progress_ack", "6.2: window 4, progress ACKs in use: a gap repeats next_offset and resets the counter", n4,
           [v.run(n4, "open"), s.feed(0), s.feed(2), s.feed(1), s.feed(2), s.feed(3), s.feed(4), count(GAP=1)])
    s = Slot(n4, p70, ends_of(p70, HDR, 70), 4, True, ch=3, payload=pl(70))
    v.case("frag_duplicate_progress_ack", "6.2: a duplicate repeats next_offset (progress ACK) and resets the counter", n4,
           [v.run(n4, "open"), s.feed(0), s.feed(0), s.feed(1), s.feed(2), s.feed(3), s.feed(4), count(STALE_SEQ=1)])
    be = P.split(3, P.PUBLISH, 7, HDR, pl(40), 20, False)
    v.case("frag_be_duplicate_first", "5.2, 6.2: best effort, a repeat of the first fragment is STALE_SEQ; the slot stays", a,
           [v.run(a, "open"), a.rx(be[0]), a.rx(be[0]), count(STALE_SEQ=1), a.rx(be[1]), a.rx(be[2]),
            got_msg(3, 32, 0, pl(40)), "tx -"])
    v.case("frag_be_duplicate_middle", "6.2: best effort, a duplicate continuation is STALE_SEQ; the slot stays", a,
           [v.run(a, "open"), a.rx(be[0]), a.rx(be[1]), a.rx(be[1]), count(STALE_SEQ=1), a.rx(be[2]),
            got_msg(3, 32, 0, pl(40)), "tx -"])
    v.case("frag_be_gap", "6.2: best effort, a gap frees the slot (GAP); later fragments find none (NO_SLOT)", a,
           [v.run(a, "open"), a.rx(be[0]), a.rx(be[2]), a.rx(be[1]), a.rx(be[2]), count(GAP=1, NO_SLOT=2), "tx -"])


def bad_fragment(v):
    """BAD_FRAGMENT: nothing is sent and no sequence state is touched."""
    a, pk = pair("A"), P.split(3, P.PUBLISH, 0, HDR, pl(40), 20, True)
    s = Slot(a, pk, ends_of(pk, HDR, 40), 8, False, ch=3, payload=pl(40))
    first = P.frag(1, P.PUBLISH, 0, 0, pl(10), True, total=5, header=HDR)
    v.case("frag_bad_first_longer_than_total", "3.2 rule 3, 5.4 step 6: a first fragment longer than total_len; seq untouched", a,
           [v.run(a, "open"), a.rx(first), count(BAD_FRAGMENT=1), "tx -", L.delivered(a, 0)])
    over = P.frag(3, P.PUBLISH, 0, 14, pl(30, 14), True)
    v.case("frag_bad_continuation_past_total", "6.2: offset + length above total_len at the slot; the slot stays", a,
           [v.run(a, "open"), s.feed(0), a.rx(over), count(BAD_FRAGMENT=1), "tx -", s.feed(1), s.feed(2)])
    s = Slot(a, pk, ends_of(pk, HDR, 40), 8, False, ch=3, payload=pl(40))
    v.case("frag_bad_continuation_empty", "3.2 rule 3: a continuation with no payload byte is BAD_FRAGMENT", a,
           [v.run(a, "open"), s.feed(0), a.rx(P.frag(3, P.PUBLISH, 0, 14, b"", True)), count(BAD_FRAGMENT=1), "tx -",
            s.feed(1), s.feed(2)])


def build():
    """Return the text of fragments.linkvec."""
    v = NVec("fragments.linkvec: the sender cuts messages, the receiver reassembles (spec 6.1, 6.2).")
    v.head.append("Generated by gen_rel_fragments.py and gen_rel_frag_rx.py from the spec text.")
    for f in (sender, receiver_in_order, gap_and_duplicates, bad_fragment, gen_rel_frag_rx.slots, gen_rel_frag_rx.timeouts,
              gen_rel_frag_rx.timer_and_fragment, gen_rel_frag_more.continuation, gen_rel_frag_more.no_restart, gen_rel_frag_more.complete_over_open_slot, gen_rel_frag_more.refused_whole_frees_slot,
              gen_rel_frag_more.unreadable_header_over_slot,
              gen_rel_frag_rule.repeats, gen_rel_frag_rule.restart, gen_rel_frag_rule.callee_entry,
              gen_dflt_rel.fragments):
        f(v)
    return v.text() + "\n"


if __name__ == "__main__":
    sys.exit(L.main(build, "fragments.linkvec", sys.argv[1:]))
