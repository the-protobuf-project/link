"""Refusals of the receiver, acknowledged and best effort, counted as REFUSED_* (spec 3.6, 5.4, 7.3), for sequence.linkvec."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, count, got_msg, pair, pl, pub  # noqa: E402
from gen_rel_vec import refused  # noqa: E402

# (name, final status, counter, packet of the peer given ACKREQ, handler result, delivered to the handler first, link keys)
ROWS = [("unknown_id", 3, "UNKNOWN_ID", lambda a: pub(0, a, ident=99), None, False, {}),
        ("no_handler", 6, "NO_HANDLER", lambda a: pub(0, a), "NO_HANDLER", True, {}),
        ("busy", 1, "BUSY", lambda a: pub(0, a), "BUSY", True, {}),
        ("unsupported", 4, "UNSUPPORTED", lambda a: P.data(1, 4, 0, b"\x01\x02", a), None, False, {}),
        ("malformed", 7, "MALFORMED", lambda a: P.data(1, P.PUBLISH, 0, b"\x00\x01", a), None, False, {}),
        ("too_large", 2, "TOO_LARGE", lambda a: pub(0, a, payload=pl(11)), None, False, dict(max_message=10))]


def copies(v):
    """A d = 255 copy of a refused acknowledged message repeats its final ACK and counts STALE_SEQ only (5.2, 3.6)."""
    rows = [(n, st, c, pk, res, got, kw) for n, st, c, pk, res, got, kw in ROWS]
    for name, st, ctr, pkt, res, got, kw in rows + [("not_open", 5, "NOT_OPEN", lambda a: pub(0, a), None, False, {})]:
        p = pair("A", **kw)
        first = [p.rx(pkt(True))] + ([got_msg(1, 32, 1, b"\x01")] if got else [])
        again = [p.rx(pkt(True)), p.tx(P.ack_final(1, st, 0)), "tx -"]
        v.case("refused_%s_copy_counts_stale_only" % name, "5.2, 3.6: d = 255 copy of a %s refusal: ACK %d repeated, STALE_SEQ only, REFUSED_%s stays 1" % (
                   name.upper(), st, ctr), p,
               [v.run(p, "estab" if name == "not_open" else "open")] + (["on_message -> " + res] if res else []) + first +
               [p.tx(P.ack_final(1, st, 0)), "tx -", count(STALE_SEQ=0), refused(**{ctr: 1}), again, count(STALE_SEQ=1),
                refused(**{ctr: 1}), again, count(STALE_SEQ=2), refused(**{ctr: 1}), "state " + ("ESTABLISHED" if name == "not_open" else "OPEN")])


def refusals(v):
    """Every refused status counted under its own name, acknowledged (answered, seq consumed) or best effort (no answer)."""
    for name, st, ctr, pkt, res, got, kw in ROWS:
        p = pair("A", **kw)
        for ack in (True, False):
            steps = [v.run(p, "open")] + (["on_message -> " + res] if res else []) + [p.rx(pkt(ack))]
            steps += [got_msg(1, 32, int(ack), b"\x01")] if got else []
            steps += [p.tx(P.ack_final(1, st, 0))] if ack else []
            steps += ["tx -"]
            if ack:
                steps += ["on_message -> OK", L.delivered(p, 1)]
            v.case("refused_%s_%s" % (name, "acknowledged" if ack else "best_effort"),
                   "3.6, 5.4: %s: %s, counted REFUSED_%s%s" % (name.upper(), "final ACK %d, seq consumed" % st if ack else
                                                              "nothing is sent", ctr, "; the handler refused" if res else ""),
                   p, steps + [refused(**{ctr: 1})])
    p = pair("A")
    v.case("refused_not_open_acknowledged", "3.6, 5.4 step 3: before the peer's SETUP is processed: final ACK NOT_OPEN, counted", p,
           [v.run(p, "estab"), p.rx(pub(0, True)), p.tx(P.ack_final(1, 5, 0)), "tx -", "state ESTABLISHED", refused(NOT_OPEN=1)])
    v.case("refused_not_open_best_effort", "3.6, 8.3: the same best effort: dropped, counted REFUSED_NOT_OPEN", p,
           [v.run(p, "estab"), p.rx(pub(0, False)), "tx -", "state ESTABLISHED", refused(NOT_OPEN=1)])
