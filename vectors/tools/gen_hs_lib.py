"""Shared helpers of the gen_hs_* generators (handshake, setup and session vectors): pairs, steps, main."""

import copy
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
OUT = os.path.dirname(HERE)

import lk_pkt as P  # noqa: E402,F401
from lk_out import Vec as _Vec, call, clock, count, got_msg, got_res, publish  # noqa: E402,F401
from lk_pair import Pair  # noqa: E402

ACK = P.ack_final(0, 0, 0)
NEW = [0x5566AA01, 0x5566AA02, 0x5566AA03]   # nonces the harness queues for later handshake restarts
B0, B2, A0, C0 = 0x0B0B0B0B, 0x0BADF00D, 0x0A0A0A0A, 0x0C0C0C0C   # other nonces of a peer
PUB = P.h_publish(32)
CLOSE = P.data(0, P.CLOSE, 0, b"\x00")   # a CLOSE with reason 0 (best effort, channel 0, seq 0)


def Vec(title):  # noqa: N802
    """A file writer that records every event: no case of these files ignores one."""
    return _Vec(title, strict=True)


def pa(key="a", **kw):
    """The link under test as A (phone) with the default table of 3 entries."""
    kw.setdefault("names", 3)
    return Pair(key, **kw)


def pb(key="b", **kw):
    """The link under test as B (device) with the default table of 3 entries."""
    kw.setdefault("names", 3)
    return Pair(key, role="B", **kw)


def up(n):
    """Step: transport up with nonce n."""
    return "up %08X" % n


def nonce(n):
    """Step: one more nonce for the queue of later handshake restarts."""
    return "nonce %08X" % n


def ev(name, arg=None):
    """Step: the oldest callback is this event."""
    return "got event " + name + ("" if arg is None else " arg=" + str(arg))


def lost(cause):
    """Step: the oldest callback is SESSION_LOST with this cause."""
    return ev("SESSION_LOST", cause)


def peer(p, n):
    """A copy of pair p whose peer uses nonce n."""
    q = copy.copy(p)
    q.pr = dict(p.pr, nonce=n)
    return q


def renew(p, n):
    """A copy of pair p whose link under test uses nonce n (after a restart)."""
    q = copy.copy(p)
    q.nonce = n
    return q


def hp(p, n, e, echo, **kw):
    """A HELLO of the peer of p sent with another nonce n."""
    return peer(p, n).hello_pr(e, echo, **kw)


def setup_tx(p):
    """Steps: the link under test takes its own SETUP (one packet, or its fragments)."""
    return [p.tx(x) for x in p.setup_packets("me")]


def setup_rx(p):
    """Steps: the peer's SETUP arrives (one packet, or its fragments)."""
    return [p.rx(x) for x in p.setup_packets("pr")]


def tail_open(p):
    """Steps after the HELLO exchange: both SETUPs, both final ACKs, the event OPEN and state OPEN."""
    return [setup_tx(p), "state ESTABLISHED", setup_rx(p), p.tx(ACK), p.rx(ACK),
            ev("OPEN", p.m()), "state OPEN"]


def reopen(q, e=1):
    """After a loss and the link's own HELLO(0, peer): the peer echoes q.nonce, then both SETUPs, OPEN."""
    return [q.rx(q.hello_pr(e, q.nonce)), "state ESTABLISHED", q.tx(q.hello_me(1, q.pr["nonce"])),
            tail_open(q)]


def main(build, name, argv):
    """Write vectors/NAME, or with --check compare it with the file and return 1 when it differs."""
    text, path = build(), os.path.join(OUT, name)
    if "--check" in argv:
        try:
            with open(path, newline="") as f:
                same = f.read() == text
        except OSError:
            same = False
        if not same:
            print("DIFFERS: " + path)
        return 0 if same else 1
    with open(path, "w", newline="\n") as f:
        f.write(text)
    print("wrote %s (%d lines)" % (path, text.count("\n")))
    return 0
