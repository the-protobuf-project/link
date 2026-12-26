"""Session lost during a stream (spec 7.7, 7.4, 8.7): the call fails (caller: UNAVAILABLE), the new session starts all counters again."""

import copy

import lk_pkt as P
from gen_hs_lib import NEW, nonce, peer, reopen
from gen_call_loss import hello_after
from gen_strm_lib import callee, caller, pay
from gen_strm_sc2 import Sx

CLOSE = P.data(0, P.CLOSE, 0, b"\x00")
PUB = "publish ch=3 id=32 ack=1 payload=01 -> WOULD_BLOCK"
CAUSES = ("transport_down", "close_received", "retries", "peer_restart")
NAME = {"transport_down": "TRANSPORT_DOWN", "close_received": "CLOSE_RECEIVED", "retries": "RETRIES", "peer_restart": "PEER_RESTART"}
PEER_NONCE = 0x0BADF00D


def midstream(v, mk, cause):
    """A stream with 3 items each way (W 1 for this side, 2 for the peer): an item in flight, a grant pending, the flag set."""
    s = Sx(v, mk(1, 2), dl=100000 if cause == "retries" else 5000)
    if cause != "transport_down":
        s.o(nonce(NEW[0]))
    s.open()
    s.acked(s.put(pay(1)))
    for k in range(2):
        s.get(pay(0x50 + k))
        s.consume(1)
        s.grant_out()
    s.grant_in(5)
    m = s.put(pay(2))
    s.get(pay(0x52))
    s.consume(1)
    s.blocked(PUB)
    return s, m


def lose(s, m, cause):
    """Steps of the loss with the cause and the new HELLO; returns the pair of the new session (the steps: reopened)."""
    p, v = s.p, s.v
    done = ["got result call=1 status=14 payload=-"] if s.caller else []
    event = "got event SESSION_LOST arg=" + NAME[cause]
    q = copy.copy(p)
    q.nonce = NEW[0]
    if cause == "transport_down":
        q.key = "n" + p.key
        s.o("down", done, event, "state CLOSED")
        return q
    if cause == "close_received":
        s.o("now 100", p.rx(CLOSE), done, event, "state HELLO", hello_after(p, NEW[0]), "tx -", reopen(q))
    elif cause == "retries":
        s.o("now 2000", [p.tx(k) for k in m.pkts], "now 6000", [p.tx(k) for k in m.pkts], "now 14000", done, event, "state HELLO",
            hello_after(p, NEW[0]), "tx -", reopen(q))
    else:
        q.pr = dict(p.pr, nonce=PEER_NONCE)
        s.o(peer(p, PEER_NONCE).rx(peer(p, PEER_NONCE).hello_pr(0, p.nonce)), done, event, "state HELLO",
            hello_after(p, NEW[0], PEER_NONCE), "tx -", reopen(q))
    return q


def session_lost(v):
    """The stream is cut by each cause: call failed (caller UNAVAILABLE, callee no event of its own), nothing continues, flag cleared."""
    for who, mk in (("caller", caller), ("callee", callee)):
        for cause in CAUSES:
            s, m = midstream(v, mk, cause)
            q = lose(s, m, cause)
            kind = "item" if s.caller else "ritem"
            gone = ["%s call=1 payload=01 -> NOT_FOUND" % kind] + (["end call=1 -> NOT_FOUND", "cancel call=1 -> NOT_FOUND"] if s.caller
                                                                  else ["reply call=1 status=0 payload=- -> NOT_FOUND"])
            if cause == "transport_down":
                s.o(gone, "tx -")
                s.o(v.run(q, "open", not s.caller))
            else:
                s.o("tx -", gone, "tx -")
            t = Sx(v, q, 1, s.dl, s.size)
            t.steps, t.g = s.steps, s.g
            t.flag = False
            t.start()
            t.acked(t.put(pay(1)))
            t.acked(t.put(pay(2)))
            t.put(pay(3), "WOULD_BLOCK")
            t.get(pay(0x60))
            t.consume(1)
            t.grant_out()
            t.o("tx -", "state OPEN")
            s.case("lost_%s_%s" % (cause, who), "7.7, 8.7: %s, %s: the call and its stream end; the new session counts again from 0" % (who, NAME[cause]))
