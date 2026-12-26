"""Session vectors, part i: a stray packet in the very step that enters state HELLO (spec 6.5, 8.2: the one HELLO is also the last
stray-caused HELLO) and a local close followed by transport up before the CLOSE is taken (8.5: the new attempt sends no CLOSE)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
import gen_hs_session_h as H  # noqa: E402
from gen_hs_lib import P, count, publish  # noqa: E402


def stray_at_entry(v):
    """6.4, 8.3, 6.5: the last retry's timer is due at the time a DATA packet (or a CLOSE of the peer, which is a DATA packet in
    state HELLO) arrives: RETRIES first, then the packet is a stray in the new state HELLO and asks for the pending HELLO. That HELLO is
    taken 20 ms later; the limit of 100 ms counts from that take (50 ms: none, 99: none, 100: one)."""
    pkt = P.data(1, P.PUBLISH, 0, L.PUB + b"\x01", True)
    for mode, times in H.TIMES.items():
        p = L.pa("a") if mode == "reliable" else L.pa("nr", reliable=0)
        q, end = L.renew(p, L.NEW[0]), times[-1]
        h0 = q.hello_me(0, 0)
        for name, rx, text in (("data", P.data(1, P.PUBLISH, 0, L.PUB + b"\x02", True), "a DATA packet"),
                               ("peer_close", L.CLOSE, "a CLOSE of the peer")):
            at = lambda d: "now %d" % (end + d)  # noqa: E731
            v.case("session_lost_retries_stray_%s_limit_from_take_%s" % (name, mode),
                   "6.5, 8.2, 1: last retry due at %d, %s then: RETRIES, one HELLO; stray limit from its take" % (end, text), p,
                   [L.nonce(L.NEW[0]), v.run(p, "open"), publish(1, 32, 1, b"\x01"), H.until_last([p.tx(pkt)], times), q.rx(rx),
                    H.done("publish"), L.lost("RETRIES"), "state HELLO", count(NOT_ESTABLISHED=1), "deadline -", at(20), q.tx(h0),
                    "tx -", "deadline %d" % (end + 520), at(70), q.rx(rx), "tx -", at(119), q.rx(rx), "tx -", at(120), q.rx(rx),
                    q.tx(h0), "tx -", "deadline %d" % (end + 520), count(SESSIONS_LOST=1, NOT_ESTABLISHED=4,
                                                                   RETRANSMITS=len(times) - 1), "state HELLO"], io=True)


def close_then_up(v):
    """8.5, 8.2 (decision): close in ESTABLISHED or OPEN, then up with a new nonce before any tx: the CLOSE is discarded, the next
    packet is the HELLO of the new attempt (new nonce, echo 0), and nothing else is sent; the new attempt goes on to OPEN."""
    p = L.pa("a")
    q = L.renew(p, L.NEW[0])
    for st, name, opened in (("open", "OPEN", 1), ("estab", "ESTABLISHED", 0)):
        pre = [v.run(p, st)] + ([p.rx(L.ACK)] if st == "estab" else [])
        tail = [L.reopen(q), "tx -", count(SESSIONS_OPENED=2)] if st == "open" else []
        v.case("local_close_then_up_in_" + st, "8.5: close() in %s, then up with a new nonce before any tx: the next tx is the "
               "HELLO, not the CLOSE" % name, p,
               [pre, "now 100", "close reason=1 -> OK", "state CLOSED", L.up(q.nonce), "state HELLO", q.tx(q.hello_me(0, 0)), "tx -",
                "deadline 600", count(SESSIONS_LOST=1, SESSIONS_OPENED=opened), tail], io=True)


def extra(v):
    """All cases of this part."""
    for f in (stray_at_entry, close_then_up):
        f(v)
