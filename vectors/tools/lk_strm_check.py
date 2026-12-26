"""Checks of the streaming helpers against the bytes and numbers that spec section 7.7, 15 and X8 print.

A failure here is a finding about the spec or the helpers; it is never adjusted away.
"""

import lk_pkt as P
import lk_strm as S
from lk_wire import hx, unhx

X3 = ["00 11 44 33 22 11 00 00 00 00 F4 00 00 04 08 01 03 00", "00 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 01 03 00",
      "01 11 44 33 22 11 D4 C3 B2 A1 F4 00 00 04 08 01 03 00", "01 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 01 03 00"]


def eq(got, want, what):
    """Assert that bytes got equal the spec text want."""
    want = unhx(want) if isinstance(want, str) else want
    assert got == want, "%s: got %s, spec says %s" % (what, hx(got), hx(want))


def msg(kind, seq, header, payload=b""):
    """A whole acknowledged DATA packet of channel 3 (a message of X8 has no more than 20 bytes)."""
    pk = P.split(3, kind, seq, header, payload, 20, True)
    assert len(pk) == 1
    return pk[0]


def check_hello():
    """3.4, X8: byte 15 is 21 for A (W = 2) and 11 for B (W = 1); the other bytes of the four HELLOs of X3 do not change."""
    a, b = S.SPair("A"), S.SPair("B")
    got = [a.hello_me(0, 0), b.hello_me(0, a.nonce), a.hello_me(1, b.nonce), b.hello_me(1, a.nonce)]
    for g, w, who in zip(got, X3, "ABAB"):
        eq(g[:15] + g[16:], unhx(w)[:15] + unhx(w)[16:], "X8 HELLO without byte 15")
        assert g[15] == (0x21 if who == "A" else 0x11), "X8 byte 15"
    assert S.caps(1, 0) == 1 and S.caps(0, 0) == 0 and S.caps(1, 15) == 0xF1  # 17: a side without streaming sends 00 or 01
    assert a.hello_pr()[15] == 0x11 and b.hello_pr()[15] == 0x21


def check_sizes():
    """7.1: an ITEM or RITEM has 5 header bytes (15 payload bytes fill 20), an END 5, a GRANT or RGRANT 6."""
    for kind in (S.ITEM, S.RITEM):
        assert len(msg(kind, 0, S.h_item(1), bytes(15))) == 20 and len(P.data(3, kind, 0, S.h_item(1), True)) == 5
    assert len(msg(S.END, 0, S.h_item(1))) == 5
    assert len(msg(S.GRANT, 0, S.h_grant(1, 3))) == 6 and len(msg(S.RGRANT, 0, S.h_grant(1, 3))) == 6


def check_x8():
    """X8: every packet, the counters after each step, 12 packets and 57 bytes (27 and 30)."""
    req = msg(P.REQUEST, 0, P.h_request(34, 1, 5000), b"\x01")
    ack = lambda seq: P.ack_final(3, 0, seq)
    pkts = [("A", req, "12 31 00 22 01 00 88 27 01"), ("B", ack(0), "20 30 00"),
            ("B", msg(S.RITEM, 0, S.h_item(1), b"\xA1"), "12 36 00 01 00 A1"), ("A", ack(0), "20 30 00"),
            ("B", msg(S.RITEM, 1, S.h_item(1), b"\xA2"), "12 36 01 01 00 A2"), ("A", ack(1), "20 30 01"),
            ("A", msg(S.RGRANT, 1, S.h_grant(1, 3)), "12 38 01 01 00 03"), ("B", ack(1), "20 30 01"),
            ("B", msg(S.RITEM, 2, S.h_item(1), b"\xA3"), "12 36 02 01 00 A3"), ("A", ack(2), "20 30 02"),
            ("B", msg(P.REPLY, 3, P.h_reply(1, 0)), "12 32 03 01 00 00"), ("A", ack(3), "20 30 03")]
    for _, got, want in pkts:
        eq(got, want, "X8 packet")
    sizes = {w: sum(len(g) for who, g, _ in pkts if who == w) for w in "AB"}
    assert len(pkts) == 12 and sizes == {"A": 27, "B": 30}, sizes
    b, a = S.Sender(2), S.Receiver(2)          # reply stream: B sends (limit 2 = A's W), A receives
    row = lambda: (b.sent, b.limit, a.received, a.consumed, a.granted)
    rows = [row()]
    b.send()
    a.deliver()                                  # step 3
    rows.append(row())
    b.send()
    a.deliver()                                  # step 5
    rows.append(row())
    assert a.consume(1)                          # step 6: item 1 taken, a grant is pending
    rows.append(row())
    assert a.take() == 3                         # step 7: the RGRANT carries 3
    rows.append(row())
    assert b.grant(3) == (True, True)            # step 8
    rows.append(row())
    b.send()
    a.deliver()                                  # step 9
    rows.append(row())
    assert rows == [(0, 2, 0, 0, 2), (1, 2, 1, 0, 2), (2, 2, 2, 0, 2), (2, 2, 2, 1, 2), (2, 2, 2, 1, 3),
                    (2, 3, 2, 1, 3), (3, 3, 3, 1, 3)], rows


def check_walkthroughs():
    """Section 15: the server stream with W = 2 and the CANCEL while an ITEM is in flight."""
    b, a = S.Sender(2), S.Receiver(2)
    for _ in range(2):
        b.send()
        a.deliver()
    assert not b.credit()                                   # step 2: item 3 is WOULD_BLOCK
    assert not a.consume(0) and a.limit() == 2              # step 3: below the threshold, nothing is sent
    assert a.consume(1) and a.limit() == 3 and a.take() == 3
    assert b.grant(3) == (True, True) and b.credit()        # step 4
    b.send()
    a.deliver()
    assert a.consume(2) and a.limit() == 5 and a.take() == 5  # step 5: consumed 3, granted 3, the grant carries 5
    assert b.grant(5) == (True, True)
    for _ in range(2):
        b.send()
        a.deliver()
    assert not a.inside() and not b.credit()                # step 6: item 6 meets received 5 = granted 5
    eq(msg(P.CANCEL, 3, P.h_cancel(1)), "12 33 03 01 00", "section 15 CANCEL")
    c = S.Sender(2)                                         # the call with a stream each way: B's W is 2, limit 2
    c.send()
    c.send()
    assert not c.credit()                                   # ITEM 2 has sent 2 = limit (step 2)


def run():
    """Run every check of this module; raises AssertionError at the first difference."""
    check_hello()
    check_sizes()
    check_x8()
    check_walkthroughs()
