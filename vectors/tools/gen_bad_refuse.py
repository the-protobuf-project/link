"""bad_input cases: PROTOCOL, NO_CHANNEL and the refused statuses of spec 5.4 (answered or counted)."""

import lk_pkt as P
from gen_bad_lib import A, drop, probe_ack, probe_ping, pub
from gen_rel_vec import refused
from lk_out import count, got_msg
from lk_pair import Pair
from lk_wire import unhx

B = unhx
ST = dict(BUSY=1, TOO_LARGE=2, UNKNOWN_ID=3, UNSUPPORTED=4, NOT_OPEN=5, NO_HANDLER=6, MALFORMED=7)


def answered(v, name, ref, pkt, status, probe_seq=True, pair=A, upto="open"):
    """An acknowledged packet that is refused: the final ACK is sent, the seq is consumed, REFUSED_x counts."""
    ch = pkt[1] >> 4
    seq = pkt[2]
    steps = [v.run(pair, upto), pair.rx(pkt), count(**{"REFUSED_" + status: 1}), pair.tx(P.ack_final(ch, ST[status], seq)),
             "tx -", "state OPEN"]
    if probe_seq is not None:
        steps += probe_ping(pair, seq + 1) if ch == 0 else probe_ack(pair, seq + 1, ch)
    v.case(name, ref, pair, steps)


def be_counted(v, name, ref, pkt, status):
    """The same refusal for a best-effort message: counted, nothing sent."""
    drop(v, name, ref, A, "open", [pkt], {"REFUSED_" + status: 1}, probe_ack)


def protocol(v):
    """PROTOCOL: ACKREQ missing or wrong, a best-effort fragment on channel 0; it precedes state and seq rules."""
    sp = A.setup_payload("pr")
    rows = [("request_be", P.data(2, P.REQUEST, 0, P.h_request(33, 1, 5))),
            ("reply_be", P.data(2, P.REPLY, 0, P.h_reply(1, 0))), ("cancel_be", P.data(2, P.CANCEL, 0, P.h_cancel(1))),
            ("setup_be", P.data(0, P.SETUP, 0, sp)), ("ping_be", P.data(0, P.PING, 0, b"")),
            ("close_with_ackreq", P.data(0, P.CLOSE, 0, b"\x00", True)),
            ("ch0_first_fragment_be", P.frag(0, P.PING, 0, 0, b"\x01", False, total=2)),
            ("ch0_continuation_be", P.frag(0, P.PING, 0, 1, b"\x01", False))]
    for name, pkt in rows:
        drop(v, "protocol_" + name, "5.4 step 2, 8.5: the ACKREQ rule is broken", A, "open", [pkt], dict(PROTOCOL=1),
             probe_ack)
    drop(v, "protocol_before_state", "5.4 steps 2 and 3: PROTOCOL comes before NOT_OPEN", A, "estab", [rows[0][1]],
         dict(PROTOCOL=1, REFUSED_NOT_OPEN=0))


def no_channel(v):
    """NO_CHANNEL: DATA and ACK for a channel this side does not have; it is the only counter that moves (5.1, 3.6)."""
    none = refused()  # the seven REFUSED counters stay 0: NO_CHANNEL only
    for name, ref, pkt in (("be", "5.1: best-effort DATA on channel 9 (4 channels)", pub(0, False, ch=9)),
                           ("ack_packet", "5.1, 3.3: an ACK for channel 9 is dropped", P.ack_final(9, 0, 0))):
        v.case("no_channel_" + name, ref + "; no REFUSED counter", A,
               [v.run(A, "open"), A.rx(pkt), count(NO_CHANNEL=1), none, "tx -", "state OPEN", probe_ack(A)])
    v.case("no_channel_ackreq_answer", "5.1: acknowledged DATA on channel 9: UNSUPPORTED sent, NO_CHANNEL only, no seq used", A,
           [v.run(A, "open"), A.rx(pub(5, True, ch=9)), count(NO_CHANNEL=1), none, A.tx(P.ack_final(9, 4, 5)), "tx -",
            A.rx(pub(5, True, ch=9)), count(NO_CHANNEL=2), none, A.tx(P.ack_final(9, 4, 5)), "tx -", "state OPEN"])
    v.case("no_channel_checked_before_state", "5.1: in ESTABLISHED the channel is checked before the state", A,
           [v.run(A, "estab"), A.rx(pub(5, True, ch=9)), count(NO_CHANNEL=1), none,
            A.tx(P.ack_final(9, 4, 5)), "tx -", "state ESTABLISHED"])
    v.case("no_channel_one_global_answer", "5.1: one global pending place; a newer answer replaces the older", A,
           [v.run(A, "open"), A.rx(pub(5, True, ch=9)), A.rx(pub(6, True, ch=8)), count(NO_CHANNEL=2), none,
            A.tx(P.ack_final(8, 4, 6)), "tx -"])
    v.case("no_channel_copy_is_no_stale_seq", "5.1: no seq state for an absent channel: a repeat is not STALE_SEQ", A,
           [v.run(A, "open"), A.rx(pub(5, True, ch=9)), A.tx(P.ack_final(9, 4, 5)), A.rx(pub(5, True, ch=9)),
            A.tx(P.ack_final(9, 4, 5)), count(NO_CHANNEL=2, STALE_SEQ=0), none, "tx -", "state OPEN"])


def ch0_empty_first_fragment(v):
    """5.4 step 5, 3.2 rule 3: a first fragment on channel 0 with no payload byte after total_len (channel 0 has no message
    header) is answered MALFORMED and consumes the seq; a copy (d = 255) repeats that final ACK and sends no progress ACK."""
    ref = "5.4 step 5, 3.2, 5.2: ch0 first fragment with no payload: MALFORMED; the copy repeats the final ACK only"
    nr = Pair("a_nr", names=3, reliable=0)
    for name, pair, total, extra in (("total_4", A, 4, {}), ("total_1", A, 1, {}),
                                     ("total_200_not_too_large", A, 200, dict(REFUSED_TOO_LARGE=0)),
                                     ("progress_acks_in_use", nr, 4, {})):
        pkt = P.frag(0, P.PING, 1, 0, b"", True, total=total)
        v.case("malformed_ch0_first_fragment_empty_" + name, ref, pair,
               [v.run(pair, "open"), pair.rx(pkt), count(REFUSED_MALFORMED=1, BAD_FRAGMENT=0, TRUNCATED=0, **extra),
                pair.tx(P.ack_final(0, ST["MALFORMED"], 1)), "tx -", pair.rx(pkt),
                count(REFUSED_MALFORMED=1, STALE_SEQ=1, BAD_FRAGMENT=0, UNSOLICITED_ACK=0, **extra),
                pair.tx(P.ack_final(0, ST["MALFORMED"], 1)), "tx -", "state OPEN", probe_ping(pair, 2)])


def malformed_calls(v):
    """MALFORMED: call_id 0 in REPLY and CANCEL (7.1), a first fragment of a CANCEL (7.1), a header error beside a payload
    longer than total_len (5.4 step 5 comes before step 6: MALFORMED, never BAD_FRAGMENT)."""
    ref = "5.4 step 5, 7.1: call_id 0 is a header error in REPLY and CANCEL as in REQUEST: MALFORMED, seq consumed"
    answered(v, "malformed_reply_call_0", ref, P.data(2, P.REPLY, 0, P.h_reply(0, 0), True), "MALFORMED")
    answered(v, "malformed_cancel_call_0", ref, P.data(2, P.CANCEL, 0, P.h_cancel(0), True), "MALFORMED")
    ref = "7.1, 3.2 rule 3, 5.4 step 5: a first fragment whose header is a CANCEL is MALFORMED, never a CANCEL"
    for name, chunk, total in (("no_payload", b"", 4), ("payload_total_1", b"\xAA", 1), ("payload_total_4", b"\xAA", 4)):
        pkt = P.frag(2, P.CANCEL, 0, 0, chunk, True, total=total, header=P.h_cancel(1))
        v.case("malformed_cancel_first_fragment_" + name, ref, A,
               [v.run(A, "open"), A.rx(pkt), count(REFUSED_MALFORMED=1, BAD_FRAGMENT=0, TRUNCATED=0),
                A.tx(P.ack_final(2, ST["MALFORMED"], 0)), "tx -", "state OPEN", probe_ack(A, 1, 2)])
    ref = "5.4 steps 5 and 6: a header error beside a payload longer than total_len is MALFORMED, not BAD_FRAGMENT"
    over = b"\xAA\xBB\xCC"
    rows = [("id_0", 1, P.PUBLISH, P.h_publish(0)), ("request_call_0", 2, P.REQUEST, P.h_request(33, 0, 5)),
            ("reply_call_0", 2, P.REPLY, P.h_reply(0, 0)), ("request_deadline_0", 2, P.REQUEST, P.h_request(33, 1, 0))]
    for name, ch, kind, header in rows:
        pkt = P.frag(ch, kind, 0, 0, over, True, total=2, header=header)
        v.case("malformed_first_over_total_" + name, ref, A,
               [v.run(A, "open"), A.rx(pkt), count(REFUSED_MALFORMED=1, BAD_FRAGMENT=0), A.tx(P.ack_final(ch, ST["MALFORMED"], 0)),
                "tx -", "state OPEN", probe_ack(A, 1, ch)])
    pkt = P.frag(1, P.PUBLISH, 5, 0, over, False, total=2, header=P.h_publish(0))
    drop(v, "malformed_first_over_total_id_0_be", "5.4 steps 5 and 6, 3.6: best effort: counted REFUSED_MALFORMED, not BAD_FRAGMENT", A, "open", [pkt],
         dict(REFUSED_MALFORMED=1, BAD_FRAGMENT=0), probe_ack)


def refusals(v):
    """NOT_OPEN, UNKNOWN_ID, MALFORMED, UNSUPPORTED and TOO_LARGE answered or counted."""
    sp = A.setup_payload("pr")
    steps = [v.run(A, "estab"), A.rx(pub(0, True)), count(REFUSED_NOT_OPEN=1), A.tx(P.ack_final(1, 5, 0)), "tx -"]
    steps += [A.rx(p) for p in A.setup_packets("pr")] + [A.tx(P.ack_final(0, 0, 0)), A.rx(pub(0, True)),
                                                         A.tx(P.ack_final(1, 5, 0)), count(STALE_SEQ=1, REFUSED_NOT_OPEN=1), A.rx(pub(1, True)),
                                                         got_msg(1, 32, 1, b"\x01"), A.tx(P.ack_final(1, 0, 1)), "tx -"]
    v.case("not_open_consumes_seq", "5.4 step 3, 3.3: NOT_OPEN consumes the seq; the copy repeats it (STALE_SEQ)", A, steps)
    drop(v, "not_open_be_counted", "8.3: best effort before receive-ready is dropped and counted", A, "estab",
         [pub(0)], dict(REFUSED_NOT_OPEN=1))
    for i in (31, 35, 99, 12288, 16383):
        answered(v, "unknown_id_%d" % i, "5.4 step 8: id outside 32..34", pub(0, True, ident=i), "UNKNOWN_ID")
    be_counted(v, "unknown_id_be", "3.6: a refused best-effort message is counted, not answered", pub(0, ident=99),
               "UNKNOWN_ID")
    mal = [("id_0", B("12 10 00 00")), ("no_header", B("12 10 00")), ("id_nonminimal", B("12 10 00 A0 00")),
           ("id_3_bytes", B("12 10 00 80 80 01")), ("request_call_0", P.data(2, P.REQUEST, 0, P.h_request(33, 0, 5), True)),
           ("request_deadline_0", P.data(2, P.REQUEST, 0, P.h_request(33, 1, 0), True)),
           ("request_cut", B("12 21 00 21 01")), ("request_deadline_nonminimal", B("12 21 00 21 01 00 80 00")),
           ("request_deadline_4_bytes", B("12 21 00 21 01 00 80 80 80 01")), ("reply_cut", B("12 22 00 01")),
           ("cancel_cut", B("12 23 00 01")), ("cancel_with_payload", P.data(2, P.CANCEL, 0, P.h_cancel(1) + b"\xAA", True)),
           ("first_fragment_no_payload", B("13 10 00 00 05 20")), ("ping_9_bytes", P.data(0, P.PING, 1, bytes(9), True))]
    for name, pkt in mal:
        answered(v, "malformed_" + name, "5.4 step 5: a message header error is MALFORMED, answered, seq consumed", pkt, "MALFORMED")
    be_counted(v, "malformed_be", "3.6: counted under MALFORMED, nothing sent", B("10 10 00 00"), "MALFORMED")
    ks = [("kind_6", B("12 16 00")), ("kind_4_item", B("12 14 00 01 00")), ("kind_15", B("12 1F 00")),
          ("ch0_opcode_3", B("12 03 01")), ("ch0_opcode_15", B("12 0F 01"))]
    for name, pkt in ks:
        answered(v, "unsupported_" + name, "5.4 step 4: unknown or reserved kind or opcode", pkt, "UNSUPPORTED")
    be_counted(v, "unsupported_be", "3.6: counted under UNSUPPORTED", B("10 17 00"), "UNSUPPORTED")
    answered(v, "unsupported_second_setup", "5.4 step 4, 8.5: a second SETUP after one was processed OK",
             P.data(0, P.SETUP, 1, sp, True), "UNSUPPORTED")
    big = [("total_len_1025", B("13 10 00 00 81 08 20 AA")), ("ping_65", P.data(0, P.PING, 1, bytes(65), True)),
           ("ping_fragment_total_65", P.frag(0, P.PING, 1, 0, bytes(14), True, total=65))]
    for name, pkt in big:
        answered(v, "too_large_" + name, "5.4 step 7: above max_message, or above 64 on channel 0", pkt, "TOO_LARGE")
    be_counted(v, "too_large_close_65", "8.5: a CLOSE above 64 bytes is dropped, counted REFUSED_TOO_LARGE",
               P.data(0, P.CLOSE, 0, bytes(65)), "TOO_LARGE")
    s = Pair("s4", names=3, max_message=4)
    answered(v, "too_large_whole", "5.4 step 7: 5 payload bytes with max_message 4", pub(0, True, payload=bytes(5)),
             "TOO_LARGE", pair=s)
    v.case("channel0_not_limited_by_max_message", "5.4 step 7, 8.5: channel 0 is limited by 64 only", s,
           [v.run(s, "open"), s.rx(P.data(0, P.PING, 1, bytes(8), True)), s.tx(P.ack_final(0, 0, 1)), "tx -"])
