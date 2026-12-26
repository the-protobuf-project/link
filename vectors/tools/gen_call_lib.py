"""Shared helpers of the gen_call*.py and gen_stream*.py generators: fixtures, packet shortcuts, main."""

import os
import sys

import lk_pkt as P
from lk_pair import Pair

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
PL = bytes([0x08, 0xD0, 0x0F])  # X2 payload: protobuf field 1, uint32 2000


def caller(key="a", **kw):
    """Link A (nonce 11223344) with the table of three names; kw are more link keys."""
    return Pair(key, names=3, **kw)


def callee(key="b", **kw):
    """Link B (nonce A1B2C3D4) with the table of three names; the handshake needs second=True."""
    return Pair(key, role="B", names=3, **kw)


def req(seq=0, call=1, dl=5000, pl=PL, ch=2, ident=33, size=20):
    """The packets of a REQUEST of the peer or of the link (acknowledged), cut for packet size `size`."""
    return P.split(ch, P.REQUEST, seq, P.h_request(ident, call, dl), pl, size, True)


def rep(seq=0, call=1, st=0, pl=PL, ch=2):
    """The packets of a REPLY (acknowledged)."""
    return P.split(ch, P.REPLY, seq, P.h_reply(call, st), pl, 20, True)


def cnl(seq=1, call=1, ch=2):
    """A CANCEL packet (acknowledged, no payload)."""
    return P.data(ch, P.CANCEL, seq, P.h_cancel(call), True)


def ack(st=0, seq=0, ch=2):
    """A final ACK: status st for seq on channel ch."""
    return P.ack_final(ch, st, seq)


def handshake(v, p, second=False):
    """The 'run' step that brings pair p to OPEN."""
    return v.run(p, "open", second)


def main(name, build, argv):
    """Write vectors/NAME, or with --check compare it with build(); return the exit code."""
    sys.dont_write_bytecode = True
    import lk_selfcheck
    lk_selfcheck.run()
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
