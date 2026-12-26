"""Helpers of the stream generators (spec 4.4): the link, its frames, the handshake with the extra 00."""

import lk_pkt as P
from lk_pair import Pair
from lk_wire import hx, unhx

READING = unhx("08 CC 21 10 90 1C")


def link(key, role="A", **kw):
    """A serial link: boundaries=0 integrity=0 ordered=1 reliable=0, the table of three names."""
    return Pair(key, role=role, **dict(dict(boundaries=0, integrity=0, ordered=1, reliable=0, names=3), **kw))


def pub(seq, payload=READING, ch=1):
    """A best-effort PUBLISH of id 32 from the peer."""
    return P.data(ch, P.PUBLISH, seq, P.h_publish(32) + payload)


def rxb(data):
    """The rx step of a chunk of the stream."""
    return "rx " + hx(data)


def txf(p, pkt, lead=False):
    """The tx step of a frame of the link, with the extra 00 in front when lead is true."""
    return "tx " + ("00" if lead else "") + hx(p.wire(pkt, True))


def lead_steps(steps, rx_too=False):
    """The steps of a handshake with the 00 of 4.4 in front of the first tx (and the first rx when rx_too)."""
    out, seen = [], set()
    for s in steps:
        k = s.split(" ")[0]
        if k in ("tx", "rx") and k not in seen and (k == "tx" or rx_too):
            seen.add(k)
            s = k + " 00" + s[3:]
        out.append(s)
    return out


def macro(v, p, second=False):
    """The 'run' step of the handshake macro of p to OPEN in which the first frame of the link has the extra 00."""
    name = "open_%s%s" % (p.key, "_second" if second else "")
    if name not in v.macros:
        v._name(name)
        v.macros[name] = lead_steps(p.hs("open", second))
    return "run " + name
