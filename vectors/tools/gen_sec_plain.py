"""Security vectors: the PLAIN rule of spec 3.7 at a required side that is not keyed, keyed, or OPEN; the d = 255 copy."""

import lk_pkt as P
from gen_sec_lib import ack, flow, go, la, lb, noprot, pub
from lk_out import count, publish
from lk_seal import secure

OK = P.ack_final(0, 0, 0)


def plain_packets(p, seq):
    """The plain packets a required side never processes, as (name, packet); seq would be the current one on channel 0."""
    h = P.h_publish(32) + b"\x01"
    return [("setup", P.data(0, P.SETUP, seq, p.setup_payload("pr"), True)), ("publish_acked", P.data(1, P.PUBLISH, 0, h, True)),
            ("publish_best_effort", P.data(1, P.PUBLISH, 0, h)), ("ping", P.data(0, P.PING, seq, b"", True)),
            ("ping_without_ackreq", P.data(0, P.PING, seq, b"")), ("close", P.data(0, P.CLOSE, 0, b"\x00")),
            ("ack_channel_1", ack(0, 0, 1)), ("data_for_absent_channel", P.data(9, 0, 0, h, True))]


def not_keyed(v):
    """Not keyed (ESTABLISHED, nothing received yet): only a SECURE message and an ACK of channel 0 are processed (3.7)."""
    p = la("pa")
    for name, pkt in plain_packets(p, 0):
        v.case("plain_not_keyed_%s" % name, "3.7: a plain %s at a required side that is not keyed: PLAIN, nothing sent" % name.replace("_", " "), p,
               [go(v, p, "estab"), p.rx(pkt), "tx -", "state ESTABLISHED", noprot(PLAIN=1), count(NO_CHANNEL=0, PROTOCOL=0)])
    v.case("plain_not_keyed_ack_channel_0_is_processed", "3.7, 6.3: an ACK of channel 0 is processed: it matches nothing", p,
           [go(v, p, "estab"), p.rx(OK), "tx -", noprot(), count(UNSOLICITED_ACK=1)])
    v.case("plain_not_keyed_secure_without_ackreq", "3.7, 5.4 step 2: a SECURE message is processed: ACKREQ missing, PROTOCOL", p,
           [go(v, p, "estab"), p.rx(P.data(0, 3, 0, p.run().payload(1))), "tx -", noprot(), count(PROTOCOL=1)])
    q = la("pa_h")
    v.case("plain_in_state_hello_is_a_stray_packet", "3.5 step 6: the PLAIN rule is for ESTABLISHED and OPEN; HELLO: stray", q,
           [go(v, q, "hello"), q.rx(plain_packets(q, 0)[0][1]), q.tx(q.hello_me(0, 0)), "tx -", noprot(),
            count(NOT_ESTABLISHED=1)])
    r = lb("pb")
    v.case("plain_initiator_waiting_for_message_2", "3.7: the initiator after message 1 is not keyed: a plain SETUP is PLAIN", r,
           [go(v, r, "estab"), r.rx(plain_packets(r, 0)[0][1]), "tx -", noprot(PLAIN=1)])


def keyed(v):
    """Keyed, not OPEN: a plain packet is processed only for the handshake (3.7 table, second row)."""
    p = la("pa")
    m = [secure(0, p.run().payload(i)) for i in (1, 2)]
    pk = plain_packets(p, 1)
    for name, pkt in pk[:6] + pk[7:]:
        v.case("plain_keyed_%s" % name, "3.7: a plain %s at a keyed side: PLAIN, nothing sent" % name.replace("_", " "), p,
               [go(v, p, "keyed"), p.rx(pkt), "tx -", "state ESTABLISHED", noprot(PLAIN=1)])
    pre = [go(v, p, "estab"), p.rx(m[0]), p.tx(OK), p.tx(m[1])]
    for name, pkt, text in (("seq_1", ack(0, 1), "seq 1 is not the SECURE message in flight (seq 0)"),
                            ("channel_1", ack(0, 0, 1), "channel 1 is not channel 0")):
        v.case("plain_keyed_ack_%s_while_message_2_is_in_flight" % name, "3.7: an ACK is processed only for the own SECURE message: "
               + text, p, pre + [p.rx(pkt), "tx -", noprot(PLAIN=1), "state ESTABLISHED"])
    for name, seq, ackreq, text in (("d_0", 1, True, "d = 0, a second SECURE message"), ("d_1", 2, True, "d = 1"),
                                    ("d_255_without_ackreq", 0, False, "d = 255 without ACKREQ")):
        v.case("plain_keyed_secure_%s" % name, "3.7, 10.3: a plain SECURE message with %s: PLAIN, nothing sent" % text, p,
               [go(v, p, "keyed"), p.rx(P.data(0, 3, seq, m[0][3:], ackreq)), "tx -", noprot(PLAIN=1), count(STALE_SEQ=0)])


def repeats(v):
    """The d = 255 copy of a SECURE message at a keyed side gets the plain final ACK again, at both roles (3.7, 5.2)."""
    p = la("pa")
    m = [secure(0, p.run().payload(i)) for i in (1, 2)]
    f = flow(p, "estab")
    v.case("plain_keyed_responder_message_1_again_gets_ack_again", "3.7, 5.2: d = 255 copy of message 1: the plain ACK again", p,
           [go(v, p, "estab"), p.rx(m[0]), p.tx(OK), p.tx(m[1]), p.rx(m[0]), p.tx(OK), "tx -", p.rx(OK),
            [f.tx(x) for x in f.setup("me")], noprot(), count(STALE_SEQ=1)])
    q = lb("pb")
    g = flow(q, "estab")
    v.case("plain_keyed_initiator_message_2_again_gets_ack_again", "3.7, 5.2: d = 255 copy of message 2: the plain ACK again", q,
           [go(v, q, "estab"), q.rx(OK), q.rx(m[1]), q.tx(OK), [g.tx(x) for x in g.setup("me")], q.rx(m[1]), q.tx(OK), "tx -",
            noprot(), count(STALE_SEQ=1)])


def open_session(v):
    """OPEN: plain application packets are PLAIN too; a plain ACK does not complete a message in flight."""
    p = la("pa")
    pk = plain_packets(p, 2)
    for name, pkt in (pk[1], pk[3], pk[5]):
        v.case("plain_open_%s" % name, "3.7: a plain %s in OPEN: PLAIN, nothing sent, the session stays OPEN" % name.replace("_", " "), p,
               [go(v, p, "open"), p.rx(pkt), "tx -", "state OPEN", noprot(PLAIN=1)])
    f = flow(p)
    pub1 = P.data(1, P.PUBLISH, 0, P.h_publish(32) + b"\x01", True)
    v.case("plain_open_forged_ack_leaves_the_message_in_flight", "3.7, 6.4: a plain ACK is PLAIN; the message is sent again", p,
           [go(v, p, "open"), publish(1, 32, 1, b"\x01"), f.tx(pub1), p.rx(ack(0, 0, 1)), "tx -", noprot(PLAIN=1), "now 2000",
            f.tx(pub1), f.rx(ack(0, 0, 1)), "got result call=0 status=0 payload=-", "tx -", "state OPEN"], RETRANSMITS=1)
