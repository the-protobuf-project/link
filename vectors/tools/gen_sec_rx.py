"""Security vectors: receiving a SEALED packet, each check of spec 3.7 in its order (and 3.5 steps 2 to 4)."""

import lk_pkt as P
from gen_sec_lib import flow, go, got_pub, la, noprot, pub
from gen_sec_off import SEALED
from lk_out import count
from lk_seal import flip

PUB = pub(0, b"\x41")


def state_checks(v):
    """Checks 1 to 3: a flag bit, the state, and a side that is not keyed (RESERVED_FLAG, NOT_ESTABLISHED, NO_KEYS)."""
    p = la("ra")
    f = flow(p)
    flagged = [b"\x31" + SEALED[1:], b"\x38" + SEALED[1:]]
    v.case("sealed_check_1_flag_bit_in_open", "3.7 check 1: a flag bit: RESERVED_FLAG; the counter stays free", p,
           [go(v, p, "open"), p.rx(flagged[0]), p.rx(flagged[1]), "tx -", noprot(), count(RESERVED_FLAG=2),
            f.rx(PUB), got_pub(b"\x41"), "state OPEN"])
    v.case("sealed_check_1_before_check_2_in_hello", "3.5 step 5, 3.7: a flag bit in state HELLO: RESERVED_FLAG, no stray HELLO", p,
           [go(v, p, "hello"), p.rx(flagged[0]), "tx -", noprot(), count(RESERVED_FLAG=1, NOT_ESTABLISHED=0)])
    v.case("sealed_check_2_closed", "3.7 check 2: state CLOSED: NOT_ESTABLISHED, nothing sent", p,
           [p.rx(SEALED), "tx -", "state CLOSED", noprot(), count(NOT_ESTABLISHED=1)])
    v.case("sealed_check_2_hello_stray", "3.7 check 2, 8.2: state HELLO: NOT_ESTABLISHED and a stray HELLO at once", p,
           [go(v, p, "hello"), p.rx(SEALED), p.tx(p.hello_me(0, 0)), "tx -", noprot(), count(NOT_ESTABLISHED=1)])
    v.case("sealed_check_3_not_keyed_established", "3.7 check 3: required, not keyed: NO_KEYS, nothing sent", p,
           [go(v, p, "estab"), p.rx(SEALED), "tx -", "state ESTABLISHED", noprot(NO_KEYS=1)])
    q = la("ra_s", max_packet=100)
    v.case("sealed_oversize_before_the_checks", "3.5 step 4: a SEALED packet above own max_packet: OVERSIZE, before every check", q,
           [go(v, q, "open"), q.rx(b"\x30" + bytes(100)), "tx -", noprot(), count(OVERSIZE=1), "state OPEN"])


def length_and_tag(v):
    """Checks 4 to 7: the length, the replay check before the tag, the tag, and the counter marked only after the tag."""
    p = la("ra")
    f = flow(p)
    short = b"\x30\x02\x00\x00\x00" + bytes(18)
    v.case("sealed_check_4_23_bytes_truncated", "3.7 check 4: 23 bytes: TRUNCATED", p,
           [go(v, p, "open"), p.rx(short), "tx -", noprot(), count(TRUNCATED=1)])
    v.case("sealed_check_4_before_check_5", "3.7 checks 4, 5: 23 bytes with a counter already seen: TRUNCATED, not REPLAY", p,
           [go(v, p, "open"), p.rx(b"\x30\x01\x00\x00\x00" + bytes(18)), "tx -", noprot(), count(TRUNCATED=1)])
    v.case("sealed_check_5_before_check_6", "3.7 checks 5, 6: a seen counter with a bad tag: REPLAY, not AUTH", p,
           [go(v, p, "open"), p.rx(flip(f.raw(PUB, 1), 20)),
            "tx -", noprot(REPLAY=1)])
    v.case("sealed_check_6_bad_tag", "3.7 check 6: a bad tag: AUTH; the counter stays free and the packet is good later", p,
           [go(v, p, "open"), p.rx(flip(f.raw(PUB, 2), -1)), "tx -", noprot(AUTH=1),
            f.rx(PUB, 2), got_pub(b"\x41"), "tx -", noprot(AUTH=1)])
    v.case("sealed_check_7_counter_used_after_the_tag", "3.7 check 7: a packet that passed is marked: the same packet again is REPLAY", p,
           [go(v, p, "open"), f.rx(PUB, 2), got_pub(b"\x41"), f.rx(PUB, 2), "tx -", noprot(REPLAY=1)])


def inner(v):
    """Checks 8 and 9: what the inner packet may be, and that a drop of it has used the counter (3.7)."""
    p = la("ra")
    rows = [("hello", p.hello_pr(0, 0), "an inner HELLO", dict(BAD_TYPE=1)),
            ("sealed", b"\x30" + bytes(23), "an inner SEALED packet", dict(BAD_TYPE=1)),
            ("format_1", bytes([0x50]) + PUB[1:], "an inner packet of format 1", dict(BAD_TYPE=1)),
            ("reserved_flag", bytes([0x18]) + PUB[1:], "an inner DATA with a reserved flag", dict(RESERVED_FLAG=1)),
            ("truncated_frag", bytes([0x11, 0x10, 0x00]), "an inner FRAG without its offset", dict(TRUNCATED=1)),
            ("ack_matching_nothing", P.ack_final(1, 0, 0), "an inner ACK that matches nothing", dict(UNSOLICITED_ACK=1))]
    for name, pkt, text, counts in rows:
        f = flow(p)
        v.case("sealed_check_8_9_%s" % name, "3.7 checks 8, 9: %s; the counter is used: the same packet again is REPLAY" % text, p,
               [go(v, p, "open"), f.rx(pkt, 2), "tx -", noprot(), count(**counts), f.rx(pkt, 2), "tx -", noprot(REPLAY=1),
                f.rx(PUB, 3), got_pub(b"\x41"), "state OPEN"])
