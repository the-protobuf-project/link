"""Shared helpers of the bad_input generators."""

import lk_pkt as P
from lk_out import count, got_msg
from lk_pair import Pair
from lk_wire import hx

A = Pair("a", names=3)
STATES = {None: "CLOSED", "hello": "HELLO", "estab": "ESTABLISHED", "ready": "ESTABLISHED", "open": "OPEN"}


class Raw(bytes):
    """A unit that is sent to the link as it is (no CRC, no framing added)."""


def pub(seq, ack=False, ch=1, ident=32, payload=b"\x01"):
    """A whole PUBLISH packet of the peer."""
    return P.data(ch, P.PUBLISH, seq, P.h_publish(ident) + payload, ack)


def rxs(pair, item):
    """The rx step of a peer packet, or of a Raw unit as it is."""
    return "rx " + hx(item) if isinstance(item, Raw) else pair.rx(item)


def probe_ack(pair, seq=0, ch=1):
    """A valid acknowledged publish at the expected seq: it is delivered and acknowledged."""
    return [pair.rx(pub(seq, True, ch)), got_msg(ch, 32, 1, b"\x01"), pair.tx(P.ack_final(ch, 0, seq)), "tx -"]


def probe_ping(pair, seq):
    """A valid PING at the expected seq of channel 0: answered OK."""
    return [pair.rx(P.data(0, P.PING, seq, b"", True)), pair.tx(P.ack_final(0, 0, seq)), "tx -"]


def probe_be(pair, seq=0):
    """A valid best-effort publish: it is delivered."""
    return [pair.rx(pub(seq)), got_msg(1, 32, 0, b"\x01"), "tx -"]


def drop(v, name, ref, pair, upto, pkts, counts, probe=None):
    """A case: bring the link to state upto (None is CLOSED), send pkts, then check.

    The checks are the counters, that nothing is sent, the unchanged state and an optional probe.
    """
    steps = [v.run(pair, upto)] if upto else []
    steps += [rxs(pair, x) for x in pkts]
    steps += [count(**counts), "tx -", "state " + STATES[upto]]
    if probe:
        steps += probe(pair)
    v.case(name, ref, pair, steps)
