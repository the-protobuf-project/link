"""Security vectors: off against required, each as the link under test (spec 10.2, 8.2 step 3, 8.6, 3.5 step 2)."""

import lk_pkt as P
from gen_sec_lib import go, noprot, renew
from lk_out import count
from lk_seal import PSK, seal, secure
from lk_seal_pair import SPair

SEALED = seal(PSK, 0, P.ack_final(0, 0, 0))  # any SEALED packet: an off side never opens it


def off_vs_required(v):
    """An off side with a required peer: no event, SECURE answered UNSUPPORTED, its plain SETUP never acknowledged."""
    for role in ("A", "B"):
        p = SPair("o" + role.lower(), role=role, security="off")
        setup = p.setup_packets("me")[0]
        steps = [go(v, p, "estab")]
        if p.second:
            text = "the peer (A, required) is the responder and sends nothing"
        else:
            steps += [p.rx(secure(0, p.run().payload(1))), p.tx(P.ack_final(0, 4, 0))]
            text = "the peer (B, required) sends message 1: UNSUPPORTED"
        v.case("off_%s_peer_required" % role.lower(), "10.2, 8.6: off, %s; no event; the SETUP is not acknowledged" % text, p,
               steps + ["tx -", "now 2000", p.tx(setup), "now 10000", "got event SESSION_LOST arg=SETUP_TIMEOUT", "state HELLO",
                        noprot(), count(REFUSED_UNSUPPORTED=0 if p.second else 1)])


def required_vs_off(v):
    """A required side with an off peer: SECURITY_DIFFERS once at ESTABLISHED, then what its role gives."""
    p = SPair("qb", role="B", peer=dict(secure=0))
    run = p.run()
    v.case("required_b_peer_off_initiator", "8.2 step 3, 8.6: SECURITY_DIFFERS; message 1 answered UNSUPPORTED: refused", p,
           [go(v, p, "estab"), p.rx(P.ack_final(0, 4, 0)), "got event SECURITY_REFUSED arg=UNSUPPORTED",
            p.rx(P.data(0, P.SETUP, 0, p.setup_payload("pr"), True)), "tx -", "now 10000", "tx -", "state ESTABLISHED",
            noprot(PLAIN=1)])
    q = SPair("qa", role="A", peer=dict(secure=0))
    v.case("required_a_peer_off_responder", "8.2 step 3, 8.6: SECURITY_DIFFERS once; the plain SETUP is PLAIN; SETUP_TIMEOUT", q,
           [go(v, q, "estab"), q.rx(q.hello_pr(1, q.nonce)), "tx -", q.rx(P.data(0, P.SETUP, 0, q.setup_payload("pr"), True)),
            "tx -", "now 2000", "tx -", "now 10000", "got event SESSION_LOST arg=SETUP_TIMEOUT", "state HELLO", noprot(PLAIN=1)])


def off_everywhere(v):
    """An off side is a build without security: the handshake of X3, SEALED is BAD_TYPE in every state, SECURE is UNSUPPORTED."""
    p = SPair("oo", role="A", security="off", peer=dict(secure=0))
    v.case("off_both_x3_to_open", "10.2, X3: two off sides open as in X3: HELLO byte 15 is 01, SETUP seq 0", p,
           [go(v, p, "open"), "tx -", noprot(), "state OPEN"])
    for name, pre, state, extra in (("closed", [], "CLOSED", []), ("hello", [go(v, p, "hello")], "HELLO", []),
                                    ("open", [go(v, p, "open")], "OPEN", [])):
        v.case("off_sealed_in_state_%s_is_bad_type" % name, "3.5 step 2, 10.2: SEALED at an off side: BAD_TYPE, no stray HELLO", p,
               pre + [p.rx(SEALED), "tx -", "state " + state, noprot(), count(BAD_TYPE=1, NOT_ESTABLISHED=0)])
    q = SPair("oq", role="A", security="off")
    v.case("off_sealed_in_established_is_bad_type", "3.5 step 2, 10.2: SEALED in ESTABLISHED: BAD_TYPE, not NO_KEYS", q,
           [go(v, q, "estab"), q.rx(SEALED), "tx -", noprot(), count(BAD_TYPE=1, NOT_ESTABLISHED=0)])
    v.case("off_secure_message_in_open_unsupported", "8.5, 10.2: a SECURE message at an off side: UNSUPPORTED, no event", p,
           [go(v, p, "open"), p.rx(secure(1, bytes(50))), p.tx(P.ack_final(0, 4, 1)), "tx -", noprot(),
            count(REFUSED_UNSUPPORTED=1), "state OPEN"])
