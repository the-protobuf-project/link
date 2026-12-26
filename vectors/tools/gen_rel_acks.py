"""Progress ACKs and the rows of the table of spec 6.3, for reliability.linkvec."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, Slot, count, ends_of, got_res, pair, pl, sent, window  # noqa: E402
from gen_rel_vec import DROPS, REFUSED, zeros  # noqa: E402
from lk_out import publish  # noqa: E402

HDR = P.h_publish(32)
MAP = {2: 3, 3: 12, 4: 12, 5: 9, 6: 12, 7: 3, 8: 13, 15: 13}  # final ACK status to google.rpc.Code (7.5)


def frags(n=40, ch=3):
    """The 20-byte fragments of an n-byte acknowledged PUBLISH on channel ch, seq 0."""
    return P.split(ch, P.PUBLISH, 0, HDR, pl(n), 20, True)


def progress_windows(v):
    """Progress ACKs for frag_window 1, 4 and 8: when the receiver sends them, what they let the sender send."""
    for fw, n in ((1, 40), (4, 100), (8, 200)):
        pk = frags(n)
        ends = ends_of(pk, HDR, n)
        r = pair("A", reliable=0, frag_window=fw)
        s = Slot(r, pk, ends, fw, True, ch=3, payload=pl(n))
        v.case("ack_progress_receive_fw%d" % fw, "6.2: window %d: a progress ACK after every %d accepted fragment(s), none for the last"
               % (fw, (fw + 1) // 2), r, [v.run(r, "open"), [s.feed(i) for i in range(len(pk))]])
        w = pair("A", reliable=0, peer=dict(frag_window=fw))
        v.case("ack_progress_send_fw%d" % fw, "6.1, 6.3: peer window %d: %d fragments out, each progress ACK lets as many follow" % (fw, fw),
               w, [v.run(w, "open"), publish(3, 32, 1, pl(n)), window(w, pk, ends, fw, 3, 0, (fw + 1) // 2)])


def final_rows(v):
    """Rows 1 and 2 of 6.3: a final ACK that matches, and one that does not."""
    n = pair("A", reliable=0)
    v.case("ack63_final_ok", "6.3: final ACK OK completes the message and frees the slot; the next message has seq 1", n,
           [v.run(n, "open"), sent(n, 0), n.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "tx -", "deadline -", sent(n, 1)])
    for st, code in sorted(MAP.items()):
        v.case("ack63_final_status_%d" % st, "6.3, 7.5: final ACK status %d completes at once with code %d, no resend" % (st, code), n,
               [v.run(n, "open"), sent(n, 0), n.rx(P.ack_final(1, st, 0)), got_res(0, code), "tx -", "deadline -", sent(n, 1)])
    v.case("ack63_final_nothing_in_flight", "6.3: a final ACK that matches nothing: UNSOLICITED_ACK", n,
           [v.run(n, "open"), n.rx(P.ack_final(1, 0, 0)), count(UNSOLICITED_ACK=1), "tx -"])
    v.case("ack63_final_other_seq", "6.3: ACKs are matched by channel and seq: seq 5 does not match; the timer goes on", n,
           [v.run(n, "open"), sent(n, 0), n.rx(P.ack_final(1, 0, 5)), count(UNSOLICITED_ACK=1), "deadline 400",
            n.rx(P.ack_final(1, 0, 0)), got_res(0, 0)])
    v.case("ack63_final_other_channel", "6.3: the same seq on another channel does not match", n,
           [v.run(n, "open"), sent(n, 0), n.rx(P.ack_final(2, 0, 0)), count(UNSOLICITED_ACK=1), "deadline 400",
            n.rx(P.ack_final(1, 0, 0)), got_res(0, 0)])


def progress_rows(v):
    """Rows 3 to 7 of 6.3: a progress ACK is refused, counted BAD_ACK, advances, or is ignored."""
    n, pk, r = pair("A", reliable=0), frags(), pair("A")
    take = [n.tx(x) for x in pk]
    pub3 = publish(3, 32, 1, pl(40))
    done = [n.rx(P.ack_final(3, 0, 0)), got_res(0, 0), "tx -"]
    v.case("ack63_progress_both_reliable", "6.3: a progress ACK when both sides are RELIABLE: UNSOLICITED_ACK; timer unchanged", r,
           [v.run(r, "open"), pub3, [r.tx(x) for x in pk], "deadline 2000", r.rx(P.ack_progress(3, 0, 14)),
            count(UNSOLICITED_ACK=1), "tx -", "deadline 2000", r.rx(P.ack_final(3, 0, 0)), got_res(0, 0)])
    v.case("ack63_progress_whole_message", "6.3: a progress ACK for a message that is not fragmented: UNSOLICITED_ACK", n,
           [v.run(n, "open"), sent(n, 0), n.rx(P.ack_progress(1, 0, 14)), count(UNSOLICITED_ACK=1), "tx -", "deadline 400"])
    v.case("ack63_progress_nothing_in_flight", "6.3: a progress ACK when nothing is in flight: UNSOLICITED_ACK", n,
           [v.run(n, "open"), n.rx(P.ack_progress(3, 0, 14)), count(UNSOLICITED_ACK=1), "tx -"])
    v.case("ack63_progress_other_seq", "6.3: a progress ACK with another seq: UNSOLICITED_ACK", n,
           [v.run(n, "open"), pub3, take, n.rx(P.ack_progress(3, 1, 14)), count(UNSOLICITED_ACK=1), "tx -", "deadline 400"])
    w1, one = pair("A", reliable=0, peer=dict(frag_window=1)), n
    v.case("ack63_progress_above_sent_end", "6.3: window 1, 14 bytes sent: offset 20 is above sent_end: BAD_ACK", w1,
           [v.run(w1, "open"), pub3, w1.tx(pk[0]), w1.rx(P.ack_progress(3, 0, 20)), count(BAD_ACK=1), "tx -", "deadline 400"])
    v.case("ack63_progress_at_total_len", "6.3: offset 40 = total_len: BAD_ACK (the final ACK is the end)", n,
           [v.run(n, "open"), pub3, take, n.rx(P.ack_progress(3, 0, 40)), count(BAD_ACK=1), "tx -", done])
    v.case("ack63_progress_above_total_len", "6.3: offset 41 above total_len: BAD_ACK", one,
           [v.run(n, "open"), pub3, take, n.rx(P.ack_progress(3, 0, 41)), count(BAD_ACK=1), "tx -", done])
    v.case("ack63_progress_offset_0", "6.3, 3.3: a progress ACK with offset 0 is malformed: BAD_VARINT", n,
           [v.run(n, "open"), pub3, take, n.rx(bytes([0x21, 0x30, 0, 0])), count(BAD_VARINT=1, BAD_ACK=0), "tx -", done])
    v.case("ack63_progress_advance", "6.3: a progress ACK in range advances acked_offset and arms the timer again", n,
           [v.run(n, "open"), pub3, take, "deadline 400", "now 100", n.rx(P.ack_progress(3, 0, 14)),
            count(BAD_ACK=0, UNSOLICITED_ACK=0), "tx -", "deadline 500", "now 120", n.rx(P.ack_progress(3, 0, 30)),
            "deadline 520", done])
    v.case("ack63_progress_ignored", "6.3: an offset at or below acked_offset is ignored: nothing is counted, the timer is not armed", n,
           [v.run(n, "open"), pub3, take, "now 100", n.rx(P.ack_progress(3, 0, 30)), "deadline 500", "now 200",
            n.rx(P.ack_progress(3, 0, 14)), "now 250", n.rx(P.ack_progress(3, 0, 30)),
            zeros(DROPS + REFUSED), "tx -", "deadline 500", done])
    v.case("ack63_progress_raises_next_offset", "6.3: after a timeout next_offset is 0; a progress ACK raises it to 30", n,
           [v.run(n, "open"), pub3, take, "now 400", n.rx(P.ack_progress(3, 0, 30)), n.tx(pk[2]), "tx -",
            count(RETRANSMITS=1), "deadline 800", done])
