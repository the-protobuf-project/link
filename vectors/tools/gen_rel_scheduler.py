"""Generator of vectors/scheduler.linkvec: which packet is returned next (spec 5.5, X6); see gen_rel_sched_big."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
import gen_rel_sched_big  # noqa: E402
from gen_rel_lib import P, count, got_msg, got_res, pair, pl, pub, sent  # noqa: E402
from gen_rel_vec import NVec, refused  # noqa: E402
from lk_out import call  # noqa: E402

HDR = P.h_publish(32)


def stray_hello(p):
    """A valid HELLO of another nonce that does not echo mine: step 2(b) of 8.2 asks for a HELLO."""
    return p.rx(P.hello(0x99999999, 0, 0, max_packet=244, max_message=256, frag_window=4, caps=1, names=3))


def order(v):
    """HELLO, then ACKs by channel, then DATA by channel; the absent-channel answer; ACKs are flags."""
    a, ref = pair("A"), "5.5 rule "
    v.case("sched_hello_ack_data", ref + "2, 3, 4: a pending HELLO, then the ACK, then DATA", a,
           [v.run(a, "open"), "now 200", stray_hello(a), a.rx(pub(0)), got_msg(1, 32, 1, b"\x01"),
            "publish ch=2 id=32 ack=1 payload=02 -> OK", a.tx(a.hello_me(1, a.pr["nonce"])), a.tx(P.ack_final(1, 0, 0)),
            a.tx(pub(0, True, ch=2, payload=b"\x02")), "tx -"])
    v.case("sched_acks_lowest_channel_first", ref + "3: pending ACKs by channel, lowest first, whatever the arrival order", a,
           [v.run(a, "open"), a.rx(pub(0, ch=3)), got_msg(3, 32, 1, b"\x01"), a.rx(pub(0, ch=1)), got_msg(1, 32, 1, b"\x01"),
            a.tx(P.ack_final(1, 0, 0)), a.tx(P.ack_final(3, 0, 0)), "tx -"])
    v.case("sched_ack_before_lower_channel_data", ref + "3, 4: a pending ACK of channel 3 goes before DATA of channel 1", a,
           [v.run(a, "open"), a.rx(pub(0, ch=3)), got_msg(3, 32, 1, b"\x01"), "publish ch=1 id=32 ack=0 payload=02 -> OK",
            a.tx(P.ack_final(3, 0, 0)), a.tx(pub(0, False, payload=b"\x02")), "tx -"])
    v.case("sched_absent_channel_answer_by_number", "5.1, 5.5: the answer for an absent channel (5) takes its place by number", a,
           [v.run(a, "open"), a.rx(pub(0, ch=5)), a.rx(pub(0, ch=3)), got_msg(3, 32, 1, b"\x01"), a.rx(pub(0, ch=1)),
            got_msg(1, 32, 1, b"\x01"), count(NO_CHANNEL=1), refused(), a.tx(P.ack_final(1, 0, 0)), a.tx(P.ack_final(3, 0, 0)),
            a.tx(P.ack_final(5, 4, 0)), "tx -"])
    v.case("sched_absent_channel_newer_replaces", "5.1: one global place: the newer answer (channel 6, seq 3) replaces channel 5", a,
           [v.run(a, "open"), a.rx(pub(0, ch=5)), a.rx(pub(3, ch=6)), count(NO_CHANNEL=2), refused(), a.tx(P.ack_final(6, 4, 3)),
            "tx -"])
    v.case("sched_close_first", "5.5 rule 1, 8.5: a queued CLOSE goes first and nothing else may follow (state CLOSED)", a,
           [v.run(a, "open"), "now 200", stray_hello(a), a.rx(pub(0)), got_msg(1, 32, 1, b"\x01"), "close reason=0 -> OK",
            "state CLOSED", a.tx(P.data(0, P.CLOSE, 0, b"\x00")), "tx -", "state CLOSED"])
    est = pair("A")
    v.case("sched_established_returns_acks", "5.5 table: in ESTABLISHED (peer SETUP processed) an ACK may be returned", est,
           [v.run(est, "ready"), est.rx(pub(0)), got_msg(1, 32, 1, b"\x01"), est.tx(P.ack_final(1, 0, 0)), "tx -",
            "state ESTABLISHED"])


def hello_limit(v):
    """A HELLO asked for by step 2(b) of 8.2 in a session: sent only if 100 ms or more have passed since the last HELLO was taken."""
    a, hello = pair("A"), lambda p: p.tx(p.hello_me(1, p.pr["nonce"]))
    v.case("sched_session_hello_limit_100ms", "6.5, 8.2: HELLO of step 2(b): not at 99 ms after the last HELLO, sent at 100 ms; "
           "the next not before 200 ms", a,
           [v.run(a, "open"), "now 99", stray_hello(a), "tx -", "now 100", stray_hello(a), hello(a), "tx -", "now 199",
            stray_hello(a), "tx -", "now 200", stray_hello(a), hello(a), "tx -", "state OPEN"])


def progress_flags(v):
    """Pending progress ACKs: final before progress, a later mark overwrites, a final ACK supersedes."""
    n = pair("A", reliable=0, frag_window=2)
    nxt = P.split(3, P.PUBLISH, 1, HDR, pl(40), 20, True)
    pk = P.split(3, P.PUBLISH, 0, HDR, pl(40), 20, True)
    v.case("sched_final_before_progress", "5.5 rule 3: within a channel the final ACK goes before the progress ACK", n,
           [v.run(n, "open"), n.rx(pub(0, ch=3)), got_msg(3, 32, 1, b"\x01"), n.rx(nxt[0]), n.tx(P.ack_final(3, 0, 0)),
            n.tx(P.ack_progress(3, 1, 14)), "tx -"])
    v.case("sched_progress_ack_overwritten", "5.3: a pending progress ACK is a flag: the later offset (30) replaces 14", n,
           [v.run(n, "open"), n.rx(pk[0]), n.rx(pk[1]), n.tx(P.ack_progress(3, 0, 30)), "tx -", n.rx(pk[2]),
            got_msg(3, 32, 1, pl(40)), n.tx(P.ack_final(3, 0, 0)), "tx -"])
    v.case("sched_final_supersedes_progress", "5.3: the final ACK clears the pending progress ACK of the channel", n,
           [v.run(n, "open"), [n.rx(x) for x in pk], got_msg(3, 32, 1, pl(40)), n.tx(P.ack_final(3, 0, 0)), "tx -"])


def tx_priority(v):
    """DATA: lowest channel first; inside a channel retransmission, best effort, then first pass; channel 0 and CANCEL."""
    a, ref = pair("A", tx_slots=3), "5.5 rule 4: "
    v.case("sched_data_channel_priority", ref + "the lowest channel with a ready packet goes first", a,
           [v.run(a, "open"), "publish ch=3 id=32 ack=1 payload=03 -> OK", "publish ch=2 id=32 ack=1 payload=02 -> OK",
            "publish ch=1 id=32 ack=0 payload=01 -> OK", a.tx(pub(0, False, payload=b"\x01")),
            a.tx(pub(0, True, ch=2, payload=b"\x02")), a.tx(pub(0, True, ch=3, payload=b"\x03")), "tx -"])
    b = pair("A")
    v.case("sched_same_channel_best_effort_first", ref + "(b) the best-effort message before (c) the acknowledged one", b,
           [v.run(b, "open"), "publish ch=1 id=32 ack=1 payload=01 -> OK", "publish ch=1 id=32 ack=0 payload=02 -> OK",
            b.tx(pub(0, False, payload=b"\x02")), b.tx(pub(0, True)), "tx -"])
    v.case("sched_same_channel_retransmission_first", ref + "(a) a due retransmission before (b) best effort", b,
           [v.run(b, "open"), sent(b, 0), "now 2000", "publish ch=1 id=32 ack=0 payload=02 -> OK", b.tx(pub(0, True)),
            b.tx(pub(0, False, payload=b"\x02")), count(RETRANSMITS=1), "tx -"])
    v.case("sched_lower_channel_before_retransmission", ref + "channel order first: ch 1 best effort before the ch 3 retransmission", b,
           [v.run(b, "open"), sent(b, 0, ch=3), "now 2000", "publish ch=1 id=32 ack=0 payload=02 -> OK",
            b.tx(pub(0, False, payload=b"\x02")), b.tx(pub(0, True, ch=3)), count(RETRANSMITS=1), "tx -"])
    v.case("sched_channel0_ping_with_full_slots", "5.5, 6.7: a PING of channel 0 goes first, with both transmit slots held", b,
           [v.run(b, "open"), "publish ch=1 id=32 ack=0 payload=%s -> OK" % pl(40).hex().upper(),
            "publish ch=2 id=32 ack=0 payload=%s -> OK" % pl(40).hex().upper(), "ping -> OK",
            b.tx(P.data(0, P.PING, 1, b"", True)), b.tx(P.split(1, 0, 0, HDR, pl(40), 20, False)[0])])
    c = pair("A", tx_slots=1)
    v.case("sched_cancel_needs_no_slot", "5.5 rule 4, 7.4: a CANCEL is returned although the only transmit slot is held", c,
           [v.run(c, "open"), call(2, 33, 5000, bytes.fromhex("08D00F")),
            c.tx(P.data(2, P.REQUEST, 0, P.h_request(33, 1, 5000) + bytes.fromhex("08D00F"), True)), c.rx(P.ack_final(2, 0, 0)),
            "publish ch=3 id=32 ack=1 payload=01 -> OK", c.tx(pub(0, True, ch=3)), "cancel call=1 -> OK", got_res(1, 1),
            c.tx(P.data(2, P.CANCEL, 1, P.h_cancel(1), True)), "tx -"])
    r = pair("A")
    hold = [r.rx(P.split(1, 0, 0, HDR, pl(40), 20, True)[0]), "tx -", r.rx(P.split(2, 0, 0, HDR, pl(40), 20, True)[0]), "tx -"]
    v.case("sched_channel0_ping_with_full_rx_slots", "6.2: channel 0 has its own slot: a PING is answered with both slots held", r,
           [v.run(r, "open"), hold, r.rx(P.data(0, P.PING, 1, b"", True)), r.tx(P.ack_final(0, 0, 1)), "tx -",
            count(REFUSED_BUSY=0)])


def build():
    """Return the text of scheduler.linkvec."""
    v = NVec("scheduler.linkvec: which packet is returned next, priorities, readings beside a transfer (spec 5.5, X6).")
    v.head.append("Generated by gen_rel_scheduler.py and gen_rel_sched_big.py from the spec text.")
    for f in (order, hello_limit, progress_flags, tx_priority, gen_rel_sched_big.readings):
        f(v)
    return v.text() + "\n"


if __name__ == "__main__":
    sys.exit(L.main(build, "scheduler.linkvec", sys.argv[1:]))
