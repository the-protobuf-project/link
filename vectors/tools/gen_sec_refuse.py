"""Security vectors, refusals at the responder (spec 10.3 step 2, 8.6): every check in its order, each with an event."""

import lk_pkt as P
from gen_sec_lib import NAME, ST, got_ref, go, la, lost, noprot, refcount
from lk_out import count
from lk_seal import PSK, WRONG, flip, secure, zero_m1

ESTAB_ACK = lambda status, seq=0: P.ack_final(0, status, seq)  # noqa: E731


def settle(p, status, seq=0):
    """The steps after a refused message 1: the event at once, the plain final ACK, nothing more; setup_timeout is not
    stopped: the session is lost at 10000 ms and the side starts again at HELLO (8.6)."""
    return [got_ref(status), p.tx(P.ack_final(0, status, seq)), "tx -", "state ESTABLISHED"] + lost(p)


def refusals(v):
    """Message 1 refused by each check of 10.3 step 2 and by the size check of 5.4 step 7."""
    p = la("ra")
    run = p.run()
    big = bytes(65)
    alt = la("ra_alt", peer=dict(max_message=300))  # the HELLO the link got was altered on the way
    rows = [("short_empty", 7, p, secure(0, b""), "fewer than 2 bytes: MALFORMED"),
            ("short_one_byte", 7, p, secure(0, b"\x01"), "one byte is fewer than 2: MALFORMED"),
            ("unknown_suite", 4, p, secure(0, run.payload(1, suite=2)), "suite 2 is unknown: UNSUPPORTED"),
            ("suite_0", 4, p, secure(0, run.payload(1, suite=0)), "suite 0 is unknown: UNSUPPORTED"),
            ("no_key_for_key_id", 3, p, secure(0, p.run(key_id=2).payload(1)), "no key for key_id 2: UNKNOWN_ID"),
            ("length_49", 7, p, secure(0, run.payload(1)[:-1]), "49 bytes, not 50: MALFORMED"),
            ("length_51", 7, p, secure(0, run.payload(1) + b"\x00"), "51 bytes, not 50: MALFORMED"),
            ("length_2", 7, p, secure(0, run.payload(1)[:2]), "2 bytes, not 50: MALFORMED"),
            ("wrong_key", 8, p, secure(0, p.run(psk=WRONG).payload(1)), "a wrong pre-shared key: AUTH"),
            ("altered_peer_hello", 8, alt, secure(0, run.payload(1)), "the peer's HELLO was altered on the way: AUTH"),
            ("altered_own_hello", 8, p, secure(0, p.run(res=p.hello_me(0, 0, max_packet=200)).payload(1)),
             "the link's HELLO was altered on the way (the initiator's prologue has other bytes): AUTH"),
            ("altered_e", 8, p, secure(0, flip(run.payload(1), 2)), "a bit of e changed: AUTH"),
            ("altered_tag", 8, p, secure(0, flip(run.payload(1), 49)), "a bit of the tag changed: AUTH"),
            ("all_zero_x25519", 8, p, secure(0, bytes([1, 1]) + zero_m1(run.pro, PSK)),
             "e of 32 zero bytes with a good tag: the all-zero X25519 result: AUTH"),
            ("above_64_bytes", 2, p, secure(0, big), "65 bytes: TOO_LARGE at admission (5.4 step 7)")]
    for name, status, link, pkt, text in rows:
        v.case("responder_refuses_%s" % name, "10.3, 8.6: message 1, " + text, link,
               [go(v, link, "estab"), link.rx(pkt), settle(link, status), refcount(status),
                count(STALE_SEQ=0, PROTOCOL=0)])


def order(v):
    """The checks run in the order of 10.3 step 2: the first failure decides; the size check comes at admission."""
    p, run = la("ra"), la("ra").run()
    rows = [("size_before_suite", 2, secure(0, bytes([2, 2]) + bytes(63)), "65 bytes with suite 2 and key_id 2: TOO_LARGE"),
            ("length_before_suite", 7, secure(0, bytes([2])), "fewer than 2 bytes before the suite: MALFORMED"),
            ("suite_before_key", 4, secure(0, bytes([2, 2]) + run.m1), "suite 2 and key_id 2: UNSUPPORTED first"),
            ("key_before_length", 3, secure(0, bytes([1, 2]) + run.m1[:-1]), "key_id 2 and 49 bytes: UNKNOWN_ID first"),
            ("length_before_noise", 7, secure(0, bytes([1, 1]) + flip(run.m1, 5)[:-1]), "49 bytes and a bad e: MALFORMED first")]
    for name, status, pkt, text in rows:
        v.case("responder_order_%s" % name, "10.3 step 2, 5.4 step 7: " + text, p,
               [go(v, p, "estab"), p.rx(pkt), settle(p, status), refcount(status)])


def after_refusal(v):
    """What follows a refused message 1: the repeat gets the same plain ACK again; another SECURE message is unexpected."""
    p = la("ra")
    bad = secure(0, b"\x01")
    v.case("responder_refusal_repeated_ack_d255", "3.7, 5.2: the refused message 1 sent again (d = 255): the plain ACK again", p,
           [go(v, p, "estab"), p.rx(bad), got_ref(7), p.tx(P.ack_final(0, 7, 0)), p.rx(bad), p.tx(P.ack_final(0, 7, 0)),
            "tx -", count(STALE_SEQ=1, REFUSED_MALFORMED=1), "state ESTABLISHED"])
    again = secure(1, p.run().payload(1))
    v.case("responder_second_secure_after_refusal_unsupported", "10.3: a SECURE message after the refusal is not expected: "
           "UNSUPPORTED, no second event, no refusal", p,
           [go(v, p, "estab"), p.rx(bad), got_ref(7), p.tx(P.ack_final(0, 7, 0)), p.rx(again),
            p.tx(P.ack_final(0, 4, 1)), "tx -", count(REFUSED_UNSUPPORTED=1, REFUSED_MALFORMED=1), lost(p)])
    v.case("responder_refusal_then_plain_ack_unsolicited", "3.7, 6.3: the refusal ACK is plain; a plain ACK then matches nothing", p,
           [go(v, p, "estab"), p.rx(secure(0, p.run(psk=WRONG).payload(1))), got_ref(8), p.tx(P.ack_final(0, 8, 0)),
            p.rx(P.ack_final(0, 0, 0)), "tx -", count(AUTH=1, UNSOLICITED_ACK=1), "state ESTABLISHED"])
