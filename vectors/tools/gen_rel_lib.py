"""Shared helpers of the gen_rel*.py generators: pairs, packets, a model of the receiver slot and of the window."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
OUT = os.path.dirname(HERE)

import lk_pkt as P  # noqa: E402
import lk_selfcheck  # noqa: E402
from lk_out import clock, count, flat, got_msg, got_res  # noqa: E402,F401
from lk_pair import Pair  # noqa: E402
from lk_wire import varint  # noqa: E402


def pair(role="A", peer=None, **kw):
    """A Pair whose macro key is made from its configuration (names 3 unless given)."""
    kw.setdefault("names", 3)
    text = role.lower() + "".join("_%s%s" % kv for kv in sorted(kw.items()))
    text += "".join("_p%s%s" % kv for kv in sorted((peer or {}).items()))
    key = "".join(c if c.isalnum() else "_" for c in text.lower())
    return Pair(key, role=role, peer=peer, **kw)


def pl(n, start=0):
    """n payload bytes, (start + i) mod 256."""
    return bytes((start + i) % 256 for i in range(n))


def pub(seq, ack=True, ch=1, ident=32, payload=b"\x01"):
    """A whole PUBLISH packet of the peer."""
    return P.data(ch, P.PUBLISH, seq, P.h_publish(ident) + payload, ack)


def delivered(p, seq, ch=1, ident=32, payload=b"\x01", status=0):
    """Steps: an acknowledged PUBLISH arrives, is delivered (status 0) and answered, nothing else is sent."""
    steps = [p.rx(pub(seq, True, ch, ident, payload))]
    if status == 0:
        steps.append(got_msg(ch, ident, 1, payload))
    return steps + [p.tx(P.ack_final(ch, status, seq)), "tx -"]


def sent(p, seq, ch=1, ident=32, payload=b"\x01", ack=True):
    """Steps: publish and take the whole packet of seq (OK from the call, final ACK not given yet)."""
    return ["publish ch=%d id=%d ack=%d payload=%s -> OK" % (ch, ident, ack, payload.hex().upper() or "-"),
            p.tx(pub(seq, ack, ch, ident, payload))]


def macro(v, name, steps):
    """Register a macro of steps in v; returns the 'run' step."""
    v._name(name)
    v.macros[name] = list(flat(steps))
    return "run " + name


def ends_of(pkts, header, total):
    """End offset of the payload in every packet of P.split (3 fixed bytes, offset, then total_len and header)."""
    out, off = [], 0
    for pk in pkts:
        fixed = 3 + len(varint(off)) + (len(varint(total)) + len(header) if off == 0 else 0)
        off += len(pk) - fixed
        out.append(off)
    return out


class Slot:
    """Writes the steps of the receiver of section 6.2 for the fragments of one acknowledged message."""

    def __init__(self, p, pkts, ends, fw, progress, ch=1, seq=0, payload=b""):
        """p is the link, pkts/ends the fragments, fw its own frag_window, progress True when ACKs are in use."""
        self.p, self.pkts, self.ends, self.progress = p, pkts, ends, progress
        self.every, self.ch, self.seq, self.payload = (fw + 1) // 2, ch, seq, payload
        self.nxt, self.n, self.cnt = 0, 0, {}

    def _bump(self, name):
        """Count one more drop of this reason."""
        self.cnt[name] = self.cnt.get(name, 0) + 1

    def feed(self, i):
        """Steps for the arrival of fragment i: accepted, duplicate or gap; the progress ACK rule of 6.2."""
        p, start = self.p, self.ends[i - 1] if i else 0
        out = [p.rx(self.pkts[i])]
        if start == self.nxt:
            self.nxt, self.n = self.ends[i], self.n + 1
            if self.nxt == self.ends[-1]:
                return out + [got_msg(self.ch, 32, 1, self.payload), p.tx(P.ack_final(self.ch, 0, self.seq)), "tx -"]
            if self.progress and self.n >= self.every:
                self.n = 0
                return out + [p.tx(P.ack_progress(self.ch, self.seq, self.nxt)), "tx -"]
            return out + ["tx -"]
        self._bump("STALE_SEQ" if start < self.nxt else "GAP")
        if self.progress:
            self.n = 0
            return out + [p.tx(P.ack_progress(self.ch, self.seq, self.nxt)), "tx -"]
        return out + ["tx -"]


def window(p, pkts, ends, w, ch, seq, every, t0=0):
    """Steps of a sender whose peer window is w: w fragments out, then a progress ACK after every 'every' of them."""
    steps, sent_n, acked, t = [], 0, 0, t0
    while True:
        take = min(w - (sent_n - acked), len(pkts) - sent_n)
        steps += [p.tx(x) for x in pkts[sent_n:sent_n + take]] + ["tx -"]
        sent_n += take
        if sent_n == len(pkts):
            return steps + ["now %d" % (t + 10), p.rx(P.ack_final(ch, 0, seq)), got_res(0, 0), "tx -"]
        t += 10
        acked += every
        steps += ["now %d" % t, p.rx(P.ack_progress(ch, seq, ends[acked - 1]))]


def main(build, name, argv):
    """Write vectors/NAME, or with --check compare the file and return 1 when it differs."""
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
