"""Security vectors: retransmission and BUSY of a SECURE message, setup_timeout inside the handshake (6.4, 6.6, 8.5, 8.6, 10.3)."""

import lk_pkt as P
from gen_sec_lib import flow, go, la, lb, renew
from lk_out import count
from lk_seal import secure

OK = P.ack_final(0, 0, 0)


def retransmit(v):
    """A SECURE message that is not acknowledged is sent again as the same bytes (6.4, 10.3), at 2000 and then 4000 ms later."""
    p = lb("tb_long", setup_timeout=30000)  # 14000 ms is past the default setup_timeout (8.6)
    m1 = secure(0, p.run().payload(1))
    v.case("secure_retransmit_initiator_message_1", "6.4, 10.3: message 1 again as the same bytes at 2000 and 6000 ms", p,
           [go(v, p, "estab"), "now 1999", "tx -", "now 2000", p.tx(m1), "now 5999", "tx -", "now 6000", p.tx(m1), "tx -",
            p.rx(OK), "now 14000", "tx -", "state ESTABLISHED"])
    q = la("ta")
    m = [secure(0, q.run().payload(1)), secure(0, q.run().payload(2))]
    f = flow(q, "estab")
    setup = f.setup("me")[0]  # taken when the final ACK of message 2 arrives (6.1, 10.3 step 2): counter 0, and again at 6000 ms: 1
    v.case("secure_retransmit_responder_message_2", "6.4, 10.3: message 2 again at 2000 ms, not at 6000; the SETUP that its ACK frees goes out at 2000 and 6000", q,
           [go(v, q, "estab"), q.rx(m[0]), q.tx(OK), q.tx(m[1]), "now 2000", q.tx(m[1]), "tx -", q.rx(OK), f.tx(setup), "now 6000",
            f.tx(setup), "tx -"], RETRANSMITS=2)
    v.case("secure_repeat_of_message_1_gets_the_plain_ack_again", "3.7, 5.2: message 1 again (d = 255): the plain ACK again, "
           "message 2 is not built again", q,
           [go(v, q, "estab"), q.rx(m[0]), q.tx(OK), q.tx(m[1]), q.rx(m[0]), q.tx(OK), "tx -", count(STALE_SEQ=1),
            "state ESTABLISHED"])


def busy(v):
    """BUSY is no refusal (6.6, 8.6): the message is sent again as a new message with the same payload bytes."""
    p = lb("tb")
    run, f = p.run(), flow(p, "estab")
    m1 = lambda seq: secure(seq, run.payload(1))  # noqa: E731
    steps = [go(v, p, "estab"), p.rx(P.ack_final(0, 1, 0)), "now 99", "tx -", "now 100", p.tx(m1(1)), "tx -", p.rx(P.ack_final(0, 0, 1)),
             p.rx(secure(0, run.payload(2))), p.tx(OK)]
    steps += [f.tx(x) for x in f.setup("me", 2)] + ["state ESTABLISHED", f.rx(f.setup("pr")[0]), f.tx(P.ack_final(0, 0, 1)),
                                                    f.rx(P.ack_final(0, 0, 2)), "got event OPEN arg=3", "state OPEN"]
    v.case("secure_busy_resend_new_seq_same_payload", "6.6, 10.3: BUSY for message 1: sent again at 100 ms as seq 1, same payload; "
           "the SETUP has seq 2", p, steps)
    q = lb("tb_long", setup_timeout=30000)
    c, t = [go(v, q, "estab")], 0
    for i in range(9):
        c.append(q.rx(P.ack_final(0, 1, i)))
        if i < 8:
            t += min(100 << i, 3200)
            c += ["now %d" % t, q.tx(m1(i + 1))]
    c += ["tx -", "now 29999", "tx -", "state ESTABLISHED", renew(q)[0], "now 30000", "got event SESSION_LOST arg=SETUP_TIMEOUT", "state HELLO"]
    v.case("secure_ninth_busy_nothing_reported", "6.6, 8.5: the 9th send of message 1 answered BUSY: nothing reported; setup_timeout "
           "ends it", q, c)


def setup_timeout(v):
    """setup_timeout covers the handshake: it fires at 10000 ms with the message in flight or before message 1 (8.6)."""
    for p, text in ((la("ta"), "the responder waits for message 1"), (lb("tb"), "message 1 of the initiator is not acked")):
        m1 = secure(0, p.run().payload(1))
        mid = [] if not p.init else ["now 2000", p.tx(m1), "now 6000", p.tx(m1)]
        nonce, hello = renew(p)
        v.case("setup_timeout_%s_before_keys" % ("initiator" if p.init else "responder"),
               "8.6, 8.7: " + text + "; SETUP_TIMEOUT at 10000", p,
               [go(v, p, "estab")] + mid + ["now 9999", "tx -", "state ESTABLISHED", nonce, "now 10000",
                                              "got event SESSION_LOST arg=SETUP_TIMEOUT", "state HELLO", hello])
