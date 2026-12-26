"""Security vectors: sending sealed packets: counters, a packet sent again, send_counter and the loss SECURITY, a new session."""

import lk_pkt as P
from gen_sec_lib import ack, flow, go, got_pub, la, lb, noprot, pub
from lk_out import count, publish
from lk_seal import secure
from lk_seal_flow import stages
from lk_seal_pair import SPair

OK = P.ack_final(0, 0, 0)


def own(seq, payload, ack_=False):
    """The inner packet the link under test sends for a publish on channel 1, id 32."""
    return P.data(1, P.PUBLISH, seq, P.h_publish(32) + payload, ack_)


def later_session(q):
    """The steps of a whole handshake of the next session of q (new nonce, new keys), from the HELLO the link sends first."""
    return [s for s in stages(q, False)["open"] if not str(s).startswith("up ")]


def counters(v):
    """Each direction counts for itself, from 0 after the handshake (3.7): the link sends 2, 3; the peer's go on 2, 3, 4."""
    for make in (la, lb):
        p = make("tc")
        f = flow(p)
        v.case("counters_per_direction_%s" % p.role.lower(), "3.7: two directions, two counters: 2, 3 sent; 2, 3, 4 received", p,
               [go(v, p, "open"), publish(1, 32, 0, b"\x0A"), f.tx(own(0, b"\x0A")), f.rx(pub(0, b"\x41"), 2), got_pub(b"\x41"),
                publish(1, 32, 0, b"\x0B"), f.tx(own(1, b"\x0B")), f.rx(pub(1, b"\x42"), 3), got_pub(b"\x42"),
                f.rx(pub(2, b"\x43"), 4), got_pub(b"\x43"), "tx -", noprot(), "state OPEN"])


def again(v):
    """A packet taken again is sealed again with a new counter: a retransmission, a repeated final ACK (3.7, 6.4)."""
    p = la("tc")
    f = flow(p)
    pk = own(0, b"\x0A", True)
    v.case("retransmission_sealed_again_new_counter", "3.7, 6.4: the acknowledged publish at 2000 and 6000 ms: counters 3 and 4", p,
           [go(v, p, "open"), publish(1, 32, 1, b"\x0A"), f.tx(pk), "now 1999", "tx -", "now 2000", f.tx(pk), "now 6000", f.tx(pk),
            f.rx(ack(0, 0, 1), 2), "got result call=0 status=0 payload=-", "tx -", "state OPEN"], RETRANSMITS=2)
    inner = pub(0, b"\x41")[:1].replace(b"\x10", b"\x12") + pub(0, b"\x41")[1:]
    v.case("repeated_final_ack_sealed_again_new_counter", "3.7, 5.2: the publish arrives again (d = 255): the final ACK again", p,
           [go(v, p, "open"), f.rx(inner, 2), got_pub_ack(b"\x41"), f.tx(ack(0, 0, 1)), f.rx(inner, 3), f.tx(ack(0, 0, 1)), "tx -",
            count(STALE_SEQ=1), noprot(), "state OPEN"])
    for make in (la, lb):
        q = make("tk")
        g = flow(q, "keyed")
        setup = g.setup("me")[0]
        v.case("setup_sealed_again_new_counter_%s" % q.role.lower(), "3.7, 6.4: the SETUP in flight, never acknowledged: 2000 and 6000 ms", q,
               [go(v, q, "keyed"), "now 2000", g.tx(setup), "now 6000", g.tx(setup), "now 9999", "tx -", "state ESTABLISHED"],
               RETRANSMITS=2)


def got_pub_ack(payload):
    """The step that matches the delivery of an acknowledged PUBLISH on channel 1, id 32."""
    return "got message ch=1 id=32 ack=1 payload=%s" % payload.hex().upper()


def exhausted(v):
    """send_counter FFFFFFFE: that packet goes out, the next one would need FFFFFFFF: the session is lost, cause SECURITY."""
    p = la("tc")
    f = flow(p)
    q = SPair("tc2", role="A", nonce=0x5566AA01, sess=2)
    first = [go(v, p, "open"), "send_counter FFFFFFFE", publish(1, 32, 0, b"\x0A"), f.tx(own(0, b"\x0A"), 0xFFFFFFFE)]
    v.case("send_counter_fffffffe_then_loss_security", "3.7, 8.7: FFFFFFFF is never used; a best-effort publish gets no completion", p,
           first + [publish(1, 32, 0, b"\x0B"), "nonce 5566AA01", "tx -", "got event SESSION_LOST arg=SECURITY", "state HELLO",
                    q.tx(q.hello_me(0, 0)), "tx -", noprot()])
    v.case("send_counter_fffffffe_acked_publish_unavailable", "3.7, 8.7: an acknowledged publish in flight: UNAVAILABLE, then the cause", p,
           first + [publish(1, 32, 1, b"\x0B"), "nonce 5566AA01", "tx -", "got result call=0 status=14 payload=-",
                    "got event SESSION_LOST arg=SECURITY", "state HELLO", q.tx(q.hello_me(0, 0)), "tx -", noprot()])
    pk = f.raw(pub(0, b"\x41"), 2)
    v.case("next_session_runs_a_new_handshake_old_packet_is_auth", "3.7, 8.7: the next session has new keys and counters from 0; "
           "a packet of the old session fails the tag", p,
           first + [publish(1, 32, 0, b"\x0B"), "nonce 5566AA01", "tx -", "got event SESSION_LOST arg=SECURITY", "state HELLO"]
           + later_session(q) + [q.rx(pk), "tx -", count(AUTH=1), "state OPEN"])
    r = SPair("tc3", role="B", nonce=0xE1B2C3D4, sess=2)
    g = flow(lb("tc"))
    v.case("close_received_then_a_new_handshake_with_new_keys", "8.5, 8.7: a sealed CLOSE; the next session has new keys, counters "
           "from 0", lb("tc"), [go(v, lb("tc"), "open"), "nonce E1B2C3D4", g.rx(P.data(0, P.CLOSE, 0, b"\x00"), 2),
                                "got event SESSION_LOST arg=CLOSE_RECEIVED", "state HELLO"] + later_session(r) + ["state OPEN", noprot()])
