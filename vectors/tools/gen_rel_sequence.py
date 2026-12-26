"""Generator of vectors/sequence.linkvec: the two sequence spaces, the stale window, wrap, ACK flags (spec 5.1 to 5.3)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L
from gen_rel_lib import P, count, delivered, got_msg, macro, pair, pub
import gen_rel_refused
from gen_rel_vec import NVec


def recv_ack(v):
    """The acknowledged receiver: d = 0, 255 (repeat), ahead and old."""
    a = pair("A")
    ref = "5.2 acknowledged receiver"
    v.case("seq_ack_d0_current", ref + ": d = 0, the current message is delivered, expected moves on", a,
           [v.run(a, "open"), delivered(a, 0), delivered(a, 1, payload=b"\x02"), count(STALE_SEQ=0), "state OPEN"])
    v.case("seq_ack_d255_repeats_final_ack", ref + ": d = 255, a copy of the finished message repeats the ACK; STALE_SEQ counts it", a,
           [v.run(a, "open"), delivered(a, 0), count(STALE_SEQ=0), a.rx(pub(0)), a.tx(P.ack_final(1, 0, 0)), "tx -",
            count(STALE_SEQ=1)])
    v.case("seq_ack_d255_repeats_status", ref + ": d = 255 repeats last_status, not OK; the copy is counted STALE_SEQ", a,
           [v.run(a, "open"), a.rx(pub(0, ident=99)), a.tx(P.ack_final(1, 3, 0)), "tx -", count(STALE_SEQ=0),
            a.rx(pub(0, ident=99)), a.tx(P.ack_final(1, 3, 0)), "tx -", count(STALE_SEQ=1)])
    v.case("seq_ack_d255_each_copy_counted", ref + ": every copy is counted STALE_SEQ and every one is answered when the ACK was taken", a,
           [v.run(a, "open"), delivered(a, 0), [[a.rx(pub(0)), a.tx(P.ack_final(1, 0, 0)), "tx -"] for _ in range(3)],
            count(STALE_SEQ=3)])
    pk = P.split(3, P.PUBLISH, 0, L.P.h_publish(32), L.pl(40), 20, True)
    s = L.Slot(a, pk, L.ends_of(pk, L.P.h_publish(32), 40), 8, False, ch=3, payload=L.pl(40))
    v.case("seq_ack_d255_any_fragment", ref + ": d = 255 for a fragment of the finished message: ACK repeated",
           a, [v.run(a, "open"), [s.feed(i) for i in range(3)], a.rx(pk[1]), a.tx(P.ack_final(3, 0, 0)), "tx -", a.rx(pk[0]),
               a.tx(P.ack_final(3, 0, 0)), "tx -", count(STALE_SEQ=2, GAP=0)])
    v.case("seq_ack_d255_nothing_finished", ref + ": d = 255 and nothing finished: dropped (STALE_SEQ)", a,
           [v.run(a, "open"), a.rx(pub(255)), count(STALE_SEQ=1), "tx -", delivered(a, 0)])
    for seq, name, what in ((1, "ahead_1", "d = 1"), (127, "ahead_127", "d = 127"),
                            (128, "old_128", "d = 128"), (254, "old_254", "d = 254")):
        v.case("seq_ack_" + name, ref + ": %s is not expected: dropped (STALE_SEQ)" % what, a,
               [v.run(a, "open"), a.rx(pub(seq)), count(STALE_SEQ=1), "tx -", delivered(a, 0)])


def wrap(v):
    """256 acknowledged messages in a row, as receiver and as sender; the copies after the wrap."""
    a = pair("A")
    rx = [[a.rx(pub(i, payload=bytes([i]))), got_msg(1, 32, 1, bytes([i])), a.tx(P.ack_final(1, 0, i)), "tx -"]
          for i in range(256)]
    tx = [["publish ch=1 id=32 ack=1 payload=%02X -> OK" % i, a.tx(pub(i, payload=bytes([i]))),
           a.rx(P.ack_final(1, 0, i)), L.got_res(0, 0), "tx -"] for i in range(256)]
    r256, s256 = macro(v, "recv256_" + a.key, rx), macro(v, "send256_" + a.key, tx)
    ref = "5.2, 15 'Seq wrap': 256 acknowledged messages, seq 0 to 255, then seq 0 again"
    v.case("seq_wrap_receive_256", ref, a,
           [v.run(a, "open"), r256, a.rx(pub(0, payload=b"\x77")), got_msg(1, 32, 1, b"\x77"),
            a.tx(P.ack_final(1, 0, 0)), "tx -", count(STALE_SEQ=0)])
    v.case("seq_wrap_receive_copy_255", "5.2: after the wrap expected is 0, so a copy of seq 255 has d = 255", a,
           [v.run(a, "open"), r256, a.rx(pub(255, payload=b"\xFF")), a.tx(P.ack_final(1, 0, 255)), "tx -", count(STALE_SEQ=1)])
    v.case("seq_wrap_receive_old_copy_254", "15 'Seq wrap': after seq 0 was delivered, a copy of seq 255 has d = 254", a,
           [v.run(a, "open"), r256, delivered(a, 0, payload=b"\x77"), a.rx(pub(255)), count(STALE_SEQ=1), "tx -",
            a.rx(pub(0)), a.tx(P.ack_final(1, 0, 0)), "tx -", count(STALE_SEQ=2)])
    v.case("seq_wrap_send_256", ref, a,
           [v.run(a, "open"), s256, "publish ch=1 id=32 ack=1 payload=77 -> OK", a.tx(pub(0, payload=b"\x77")),
            a.rx(P.ack_final(1, 0, 0)), L.got_res(0, 0), "tx -"])


def two_spaces(v):
    """Both spaces of one channel are independent, as receiver and as sender."""
    a = pair("A")
    ref = "5.2: per channel and direction two sequence spaces, selected by ACKREQ"
    v.case("seq_two_spaces_receive", ref, a,
           [v.run(a, "open"), delivered(a, 0, payload=b"\x01"), a.rx(pub(0, False, payload=b"\x02")),
            got_msg(1, 32, 0, b"\x02"), "tx -", delivered(a, 1, payload=b"\x03"),
            a.rx(pub(1, False, payload=b"\x04")), got_msg(1, 32, 0, b"\x04"), "tx -", count(STALE_SEQ=0)])
    steps = [v.run(a, "open")]
    for ack, seq, byte in ((1, 0, 1), (0, 0, 2), (0, 1, 3), (1, 1, 4), (0, 2, 5)):
        steps += ["publish ch=1 id=32 ack=%d payload=%02X -> OK" % (ack, byte),
                  a.tx(pub(seq, bool(ack), payload=bytes([byte])))]
        if ack:
            steps += [a.rx(P.ack_final(1, 0, seq)), L.got_res(0, 0)]
        steps.append("tx -")
    v.case("seq_two_spaces_send", ref + "; each space counts alone", a, steps)
    v.case("seq_be_send_wraps", "5.2: best-effort seq goes 255 then 0", a,
           [v.run(a, "open"), [["publish ch=1 id=32 ack=0 payload=%02X -> OK" % (i % 256),
                                a.tx(pub(i % 256, False, payload=bytes([i % 256])))] for i in range(257)], "tx -"])


def best_effort(v):
    """The best-effort receiver: stale when (last_be - seq) mod 256 < 16."""
    a = pair("A")
    ref = "5.2 best-effort receiver"

    def be(seq):
        """Steps: a best-effort publish with seq is delivered and nothing is sent."""
        return [a.rx(pub(seq, False, payload=bytes([seq]))), got_msg(1, 32, 0, bytes([seq])), "tx -"]

    def stale(seq):
        """Steps: a best-effort publish with seq is dropped and nothing is sent."""
        return [a.rx(pub(seq, False, payload=bytes([seq]))), "tx -"]

    def case(name, text, steps, **cnt):
        """Add a case that opens the link, runs steps and checks the stale counter."""
        v.case("seq_be_" + name, ref + ": " + text, a, [v.run(a, "open"), steps, count(STALE_SEQ=cnt.get("n", 0))])

    case("first_any_seq", "the first message is accepted whatever its seq, then the same seq is stale",
         [be(200), stale(200), stale(199), be(201)], n=2)
    case("same_seq_stale", "the same seq is stale", [be(5), stale(5)], n=1)
    case("distance_15_stale", "the 15th before last_be is stale", [be(20), stale(5)], n=1)
    case("distance_16_accepted", "16 behind is accepted again", [be(20), be(4)])
    case("moves_last_be_back", "16 behind moves last_be back: seq 20 is accepted again, 19 is then stale",
         [be(20), be(4), be(20), stale(19)], n=1)
    case("ahead_accepted", "ahead of last_be is accepted, also a jump", [be(5), be(6), be(100)])
    case("wrap_255_to_0", "seq 0 after 255 has distance 255: accepted; a late 255 has distance 1: stale",
         [be(255), be(0), stale(255), be(1)], n=1)
    case("burst_100_lost", "after a burst of 100 lost messages the next has distance 155: accepted", [be(0), be(101)])
    case("burst_240_lost", "worst case: 240 lost, the next 16 are stale (distance 15 to 0), the 17th is accepted",
         [be(0), [stale(s % 256) for s in range(241, 257)], be(1)], n=16)


def flags(v):
    """ACKs are flags: a burst of copies gives one ACK."""
    a = pair("A")
    ref = "5.2, 5.3: a burst of copies gives one pending ACK per kind and channel"
    v.case("seq_ack_flag_burst_after_ack", ref, a,
           [v.run(a, "open"), delivered(a, 0), [a.rx(pub(0)) for _ in range(3)], a.tx(P.ack_final(1, 0, 0)), "tx -",
            count(STALE_SEQ=3)])
    v.case("seq_ack_flag_burst_before_ack", ref + " (not yet taken)", a,
           [v.run(a, "open"), a.rx(pub(0)), got_msg(1, 32, 1, b"\x01"), [a.rx(pub(0)) for _ in range(3)],
            a.tx(P.ack_final(1, 0, 0)), "tx -", count(STALE_SEQ=3)])


def build():
    """Return the text of sequence.linkvec."""
    v = NVec("sequence.linkvec: sequence spaces, d = 0/255/ahead/old, wrap, best-effort window, ACK flags (spec 5.1 to 5.3).")
    v.head.append("Generated by gen_rel_sequence.py from the spec text; every case names its section in 'ref'.")
    for f in (two_spaces, recv_ack, wrap, best_effort, flags, gen_rel_refused.refusals, gen_rel_refused.copies):
        f(v)
    return v.text() + "\n"


if __name__ == "__main__":
    sys.exit(L.main(build, "sequence.linkvec", sys.argv[1:]))
