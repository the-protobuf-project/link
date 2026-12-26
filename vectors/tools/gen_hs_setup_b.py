"""Setup vectors, part b: refused SETUP, BUSY, setup_timeout, SETUP lost and resent, fragmented SETUP."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, clock, count  # noqa: E402

NAMES = P.tlv(1, bytes([3, 0]) + bytes.fromhex("7FBEBB14"))
SCHEMA = P.tlv(2, bytes.fromhex("E5AFA9BC"))
CODECS = P.tlv(3, b"\x01")
CODE = {"UNSUPPORTED": 4, "MALFORMED": 7, "TOO_LARGE": 2}
BAD = [("MALFORMED", NAMES + SCHEMA), ("UNSUPPORTED", NAMES + SCHEMA + CODECS + bytes([0x86, 0])),
       ("TOO_LARGE", bytes(65))]


def quiet(p):
    """Steps: no timeout, nothing sent, state ESTABLISHED, however long it takes."""
    return ["now 10000", "tx -", "now 100000", "tx -", "state ESTABLISHED"]


def refused(v):
    """SETUP refused each way: the session stays ESTABLISHED, setup_timeout is stopped, the application decides."""
    p = L.pa("a")
    for status, payload in BAD:
        low = status.lower()
        v.case("setup_refused_by_me_" + low, "8.6: I answer the peer's SETUP " + status + ": event, no OPEN, no timeout", p,
               [v.run(p, "estab"), p.rx(P.data(0, P.SETUP, 0, payload, True)), L.ev("ESTABLISHED_NOT_OPEN", status),
                p.tx(P.ack_final(0, CODE[status], 0)), p.rx(L.ACK), quiet(p)])
        v.case("setup_refused_by_peer_" + low, "8.6: the peer answers my SETUP " + status + ": event, no OPEN, no timeout",
               p, [v.run(p, "estab"), p.rx(P.ack_final(0, CODE[status], 0)), L.ev("ESTABLISHED_NOT_OPEN", status),
                   "state ESTABLISHED", L.setup_rx(p), p.tx(L.ACK), quiet(p)])
    v.case("setup_refused_application_closes", "8.6: Link does not close the session; the application can close(2)", p,
           [v.run(p, "estab"), p.rx(P.data(0, P.SETUP, 0, BAD[0][1], True)), L.ev("ESTABLISHED_NOT_OPEN", "MALFORMED"),
            p.tx(P.ack_final(0, 7, 0)), p.rx(L.ACK), "now 20000", "close reason=2 -> OK", "state CLOSED",
            p.tx(P.data(0, P.CLOSE, 0, b"\x02")), "tx -", count(SESSIONS_LOST=1, SESSIONS_OPENED=0)])
    pk = P.split(0, P.SETUP, 1, b"", p.setup_payload("me"), p.size(), True)
    v.case("setup_busy_resent_as_new_message", "8.5, 6.6: BUSY: the same SETUP again after 100 ms with the next seq", p,
           [v.run(p, "estab"), p.rx(P.ack_final(0, 1, 0)), "tx -", "now 99", "tx -", "now 100", [p.tx(x) for x in pk],
            "tx -", p.rx(P.ack_final(0, 0, 1)), "state ESTABLISHED", L.setup_rx(p), L.ev("OPEN", 3), "state OPEN",
            p.tx(L.ACK), "tx -"])


def timing(v):
    """setup_timeout: 10000 ms from ESTABLISHED, a local setting, stopped at OPEN (spec 6.5, 8.6)."""
    p = L.pa("a")
    q = L.renew(p, L.NEW[0])
    tail = ["state ESTABLISHED"]
    after = [L.lost("SETUP_TIMEOUT"), "state HELLO", q.tx(q.hello_me(0, 0)), "tx -"]
    v.case("setup_timeout_at_10000", "6.5, 8.6: not OPEN at 10000 ms: SETUP_TIMEOUT, state HELLO, new nonce", p,
           [L.nonce(L.NEW[0]), v.run(p, "estab"), p.rx(L.ACK), "now 9999", "tx -", tail, "now 10000", after,
            "deadline 10500", count(SESSIONS_LOST=1)])
    v.case("setup_timeout_counts_from_established", "6.5: the 10000 ms start when ESTABLISHED is entered (at 300)", p,
           [L.nonce(L.NEW[0]), L.up(p.nonce), p.tx(p.hello_me(0, 0)), "now 300", p.rx(p.hello_pr(0, p.nonce)),
            "state ESTABLISHED", p.tx(p.hello_me(1, p.pr["nonce"])), L.setup_tx(p), p.rx(L.ACK), "now 10299", "tx -",
            tail, "now 10300", after, "deadline 10800"])
    s = L.pa("s3", setup_timeout=3000)
    v.case("setup_timeout_is_a_local_setting", "6.5: setup_timeout 3000", s,
           [L.nonce(L.NEW[0]), v.run(s, "estab"), s.rx(L.ACK), "now 2999", "tx -", tail, "now 3000",
            L.lost("SETUP_TIMEOUT"), "state HELLO"])
    unacked(v, p, q)
    v.case("setup_timeout_not_running_in_open", "8.3: setup_timeout does not run in OPEN", p,
           [v.run(p, "open"), "now 10000", "now 50000", "tx -", "state OPEN"])


def unacked(v, p, q):
    """setup_timeout with my own SETUP in flight and not acknowledged: it is sent again, and its loss has no completion."""
    stray = P.data(1, P.PUBLISH, 0, L.PUB + b"\x01", True)
    steps = [L.nonce(L.NEW[0]), v.run(p, "estab")]
    for t in (2000, 6000):
        steps += ["now %d" % (t - 1), "tx -", "now %d" % t, L.setup_tx(p)]
    v.case("setup_timeout_own_setup_unacknowledged", "6.4, 8.5, 8.6: SETUP again at 2000, 6000; SETUP_TIMEOUT at 10000, no completion; "
           "HELLOs echo 0", p,
           steps + ["now 9999", "tx -", "state ESTABLISHED", "now 10000", L.lost("SETUP_TIMEOUT"), "state HELLO",
                    q.tx(q.hello_me(0, 0)), "deadline 10500", q.rx(stray), count(NOT_ESTABLISHED=1),
                    q.tx(q.hello_me(0, 0)), "tx -", count(SESSIONS_LOST=1, RETRANSMITS=2, SESSIONS_OPENED=0)])
    n = L.pa("nr", reliable=0)
    qn = L.renew(n, L.NEW[0])
    steps = [L.nonce(L.NEW[0]), v.run(n, "estab")]
    for t in (400, 1200, 2800, 6000, 9200):
        steps += ["now %d" % (t - 1), "tx -", "now %d" % t, L.setup_tx(n)]
    v.case("setup_timeout_before_retries_progress_acks", "6.5, 8.6: progress ACKs: five repeats up to 9200; setup_timeout (10000) is "
           "before the sixth (12400)", n,
           steps + ["now 9999", "tx -", "now 10000", L.lost("SETUP_TIMEOUT"), "state HELLO", qn.tx(qn.hello_me(0, 0)),
                    "tx -", count(SESSIONS_LOST=1, RETRANSMITS=5)])


def at_timeout(v):
    """setup_timeout is due at 10000 and the peer's SETUP arrives at exactly that time (clock 10000, then rx): SETUP_TIMEOUT first
    (a SETUP has no completion), then the SETUP is a DATA packet in state HELLO: NOT_ESTABLISHED, one HELLO (spec 1, 8.3, 8.6)."""
    p = L.pa("a")
    q = L.renew(p, L.NEW[0])
    ref = "1, 8.3, 8.6: setup_timeout due and the peer's SETUP arrives at 10000: SETUP_TIMEOUT first; "
    after = [L.lost("SETUP_TIMEOUT"), "state HELLO", q.tx(q.hello_me(0, 0)), "tx -", "deadline 10500"]
    v.case("setup_timeout_and_peer_setup_same_time", ref + "mine acknowledged", p,
           [L.nonce(L.NEW[0]), v.run(p, "estab"), p.rx(L.ACK), "now 9999", "tx -", clock(10000), L.setup_rx(p), after,
            count(SESSIONS_LOST=1, SESSIONS_OPENED=0, NOT_ESTABLISHED=1, RETRANSMITS=0)])
    steps = [L.nonce(L.NEW[0]), v.run(p, "estab")]
    for t in (2000, 6000):
        steps += ["now %d" % t, L.setup_tx(p)]
    v.case("setup_timeout_and_peer_setup_same_time_unacked", ref + "mine sent at 2000, 6000", p,
           steps + ["now 9999", "tx -", clock(10000), L.setup_rx(p), after,
                    count(SESSIONS_LOST=1, SESSIONS_OPENED=0, NOT_ESTABLISHED=1, RETRANSMITS=2)])


def resend(v):
    """SETUP lost and resent after ack_timeout; a repeated copy of the peer's SETUP only repeats the ACK."""
    p = L.pa("a")
    v.case("setup_lost_resent_reliable", "6.4, 6.5: my SETUP is repeated after 2000 ms, then 4000 ms later, byte for byte",
           p, [v.run(p, "estab"), "now 1999", "tx -", "now 2000", L.setup_tx(p), "tx -", "now 5999", "tx -", "now 6000",
               L.setup_tx(p), "tx -", p.rx(L.ACK), L.setup_rx(p), L.ev("OPEN", 3), "state OPEN", p.tx(L.ACK)])
    n = L.pa("nr", reliable=0)
    v.case("setup_lost_resent_not_reliable", "6.5: with progress ACKs in use the first repeat is after 400 ms, then 800",
           n, [v.run(n, "estab"), "now 399", "tx -", "now 400", L.setup_tx(n), "tx -", "now 1199", "tx -", "now 1200",
               L.setup_tx(n), "tx -", n.rx(L.ACK), "state ESTABLISHED"])
    v.case("setup_peer_copy_repeats_ack", "5.2 d = 255, 8.5: a repeated SETUP is not a second SETUP; the ACK is repeated",
           p, [v.run(p, "estab"), L.setup_rx(p), p.tx(L.ACK), L.setup_rx(p), p.tx(L.ACK), "tx -", count(STALE_SEQ=1, REFUSED_UNSUPPORTED=0),
               p.rx(L.ACK), L.ev("OPEN", 3), "state OPEN"])
    v.case("setup_ack_repeated_is_unsolicited", "6.3: a second final ACK of my SETUP matches nothing", p,
           [v.run(p, "open"), p.rx(L.ACK), count(UNSOLICITED_ACK=1), "tx -", "state OPEN"])
    f = L.pa("f2", codecs="1,4")
    pk = f.setup_packets("pr")
    assert len(pk) == 2 and len(pk[0]) == 20
    v.case("setup_fragmented_at_20", "X7, 6.2: two codecs: two fragments each way; no ACK for the first fragment", f,
           [v.run(f, "estab"), f.rx(pk[0]), "tx -", "state ESTABLISHED", f.rx(pk[1]), f.tx(L.ACK), "state ESTABLISHED",
            f.rx(L.ACK), L.ev("OPEN", 3), "state OPEN"])
    e = L.pa("f8", codecs="1,2,3,4,5,0,6,200")
    v.case("setup_fragmented_eight_codecs", "8.5: eight codecs (24 payload bytes), same codecs both sides: common", e,
           [v.run(e, "open"), "state OPEN"])
