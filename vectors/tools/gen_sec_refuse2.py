"""Security vectors, refusals at the initiator (message 2) and the refusal statuses of the own SECURE message (10.3, 8.6)."""

import lk_pkt as P
from gen_sec_lib import ST, flow, got_ref, go, la, lb, lost, noprot, refcount, renew
from lk_out import count
from lk_seal import PSK, WRONG, flip, secure, zero_m2

OK = P.ack_final(0, 0, 0)


def settle(p, status):
    """After a refused message 2: the event at once, the plain final ACK, then nothing, no SETUP; the session is lost at
    setup_timeout (10000 ms) and the side starts again at HELLO (8.6)."""
    return [got_ref(status), p.tx(P.ack_final(0, status, 0)), "tx -", "state ESTABLISHED"] + lost(p)


def refusals(v):
    """Message 2 refused by every check of 10.3 step 3 (the same as step 2, suite and key_id as in message 1)."""
    p = lb("rb")
    run = p.run()
    alt = lb("rb_alt", peer=dict(max_message=2048))  # the peer's HELLO was altered on the way
    rows = [("short_empty", 7, p, b"", "fewer than 2 bytes: MALFORMED"),
            ("short_one_byte", 7, p, b"\x01", "one byte: MALFORMED"),
            ("other_suite", 4, p, run.payload(2, suite=2), "suite 2 against suite 1 of message 1: UNSUPPORTED"),
            ("other_key_id", 3, p, run.payload(2, key_id=2), "key_id 2 against key_id 1 of message 1: UNKNOWN_ID"),
            ("length_49", 7, p, run.payload(2)[:-1], "49 bytes: MALFORMED"),
            ("length_51", 7, p, run.payload(2) + b"\x00", "51 bytes: MALFORMED"),
            ("wrong_key", 8, p, p.run(psk=WRONG).payload(2), "the responder used another pre-shared key: AUTH"),
            ("altered_peer_hello", 8, alt, run.payload(2), "the peer's HELLO was altered on the way: AUTH"),
            ("altered_own_hello", 8, p, p.run(ini=p.hello_me(0, 0, max_packet=200)).payload(2),
             "the link's HELLO was altered on the way (the responder's prologue has other bytes): AUTH"),
            ("altered_e", 8, p, flip(run.payload(2), 2), "a bit of e changed: AUTH"),
            ("altered_tag", 8, p, flip(run.payload(2), 49), "a bit of the tag changed: AUTH"),
            ("all_zero_x25519", 8, p, bytes([1, 1]) + zero_m2(run.pro, PSK, run.m1), "e of zero bytes, good tag: AUTH"),
            ("above_64_bytes", 2, p, bytes(65), "65 bytes: TOO_LARGE")]
    for name, status, link, payload, text in rows:
        v.case("initiator_refuses_%s" % name, "10.3, 8.6: message 2, " + text, link,
               [go(v, link, "estab"), link.rx(OK), link.rx(secure(0, payload)), settle(link, status), refcount(status)])


def own_message_refused(v):
    """The final ACK of the own SECURE message carries one of the five statuses: SECURITY_REFUSED, nothing follows."""
    for role, make in (("initiator", lb), ("responder", la)):
        p = make("rs_" + role[:4])
        run = p.run()
        for status in (4, 3, 7, 8, 2):
            pre = [go(v, p, "estab")]
            if not p.init:
                pre += [p.rx(secure(0, run.payload(1))), p.tx(OK), p.tx(secure(0, run.payload(2)))]
            v.case("%s_own_secure_answered_%s" % (role, [k for k, x in ST.items() if x == status][0].lower()),
                   "8.6, 10.3: the final ACK of the own SECURE message says %d: SECURITY_REFUSED, no resend, then "
                   "SETUP_TIMEOUT" % status, p,
                   pre + [p.rx(P.ack_final(0, status, 0)), got_ref(status), "tx -", "now 2000", "tx -", lost(p), noprot()])


def unexpected(v):
    """A SECURE message that reaches the initiator before it took message 1: UNSUPPORTED, no refusal, the handshake goes on."""
    p = lb("ru")
    run, f = p.run(), flow(p, "estab")
    first = [go(v, p, "hello"), p.rx(p.hello_pr(1, p.nonce)), "state ESTABLISHED", p.tx(p.hello_me(1, p.pr["nonce"]))]
    v.case("initiator_secure_before_message_1_unsupported", "10.3: message 1 not taken yet: UNSUPPORTED, no event, no refusal", p,
           first + [p.rx(secure(0, run.payload(2))), p.tx(P.ack_final(0, 4, 0)), p.tx(secure(0, run.payload(1))),
                    p.rx(P.ack_final(0, 0, 0)), p.rx(secure(1, run.payload(2))), p.tx(P.ack_final(0, 0, 1))]
           + [f.tx(x) for x in f.setup("me")] + ["state ESTABLISHED", count(REFUSED_UNSUPPORTED=1)])
    v.case("initiator_secure_before_message_1_keeps_setup_timeout", "10.3, 8.6: that answer does not stop setup_timeout", p,
           first + [p.rx(secure(0, run.payload(2))), p.tx(P.ack_final(0, 4, 0)), p.tx(secure(0, run.payload(1))),
                    renew(p)[0], "now 10000", "got event SESSION_LOST arg=SETUP_TIMEOUT", "state HELLO"])
