"""Description of the link under test and its peer (Pair), from the keys of a 'link' line."""

import lk_pkt as P
from lk_wire import hx

DEFAULTS = [("max_packet", 244), ("mtu", 20), ("channels", 4), ("max_message", 1024),
            ("rx_slots", 2), ("tx_slots", 2), ("max_calls", 4), ("frag_window", 8),
            ("ack_timeout", 0), ("retries", 0), ("reassembly_timeout", 3000),
            ("setup_timeout", 10000), ("boundaries", 1), ("integrity", 1), ("ordered", 1),
            ("reliable", 1), ("names", 0), ("digests", "-"), ("schema", "00000000"),
            ("codecs", "1")]
# d(0)..d(3): generator.md section 5.3 (X3). d(4) is invented: the spec gives none, and it is opaque.
D3 = [0, 0x09E263A3, 0x38EFEE64, 0x14BBBE7F]
TABLES = {0: [0], 3: D3, 4: D3 + [0xCAFE0004]}
SCHEMA = 0xBCA9AFE5
ROLES = {"A": (0x11223344, 1024, 8), "B": (0xA1B2C3D4, 256, 4)}


class Pair:
    """The link under test (role A or B) and its peer, from the keys of a 'link' line."""

    def __init__(self, key, role="A", peer=None, **kw):
        """key names the macros; kw are link keys; peer overrides keys of the peer.

        zero=("rx_slots", ...) writes those keys as 0 on the link line (the value the core replaces by its default,
        api.md 2); cfg keeps the default value that the 0 selects.
        """
        self.zero = tuple(kw.pop("zero", ()))
        self.key, self.role = key, role
        nonce, mm, fw = ROLES[role]
        other = ROLES["B" if role == "A" else "A"]
        self.cfg = dict(DEFAULTS, max_message=mm, frag_window=fw)
        self.cfg.update(kw)
        n = self.cfg["names"]
        if n and self.cfg["digests"] == "-":
            self.cfg["digests"] = ",".join("%08X" % d for d in TABLES[n])
        if n and self.cfg["schema"] == "00000000":
            self.cfg["schema"] = "%08X" % SCHEMA
        self.nonce = nonce if "nonce" not in kw else kw["nonce"]
        self.cfg.pop("nonce", None)
        c = self.cfg
        self.pr = dict(nonce=other[0], max_packet=244, max_message=other[1], frag_window=other[2],
                       reliable=c["reliable"] & c["ordered"], names=n, digests=c["digests"],
                       schema=c["schema"], codecs=c["codecs"])
        self.pr.update(peer or {})

    def link(self):
        """The 'link' lines (at most 110 columns each): only the keys that differ from the defaults, and the zero keys."""
        lines, cur = [], "link"
        for k, d in DEFAULTS:
            if self.cfg[k] != d or k in self.zero:
                part = " %s=%s" % (k, 0 if k in self.zero else self.cfg[k])
                if len(cur) + len(part) > 108:
                    lines, cur = lines + [cur], "link"
                cur += part
        return lines + [cur] if cur != "link" else lines

    @property
    def crc(self):
        """True when Link adds the CRC trailer (integrity or ordered false)."""
        return self.cfg["integrity"] == 0 or self.cfg["ordered"] == 0

    @property
    def stream(self):
        """True when boundaries is 0 and Link frames with COBS."""
        return self.cfg["boundaries"] == 0

    def size(self):
        """Packet size for sending (spec 4.2): min(local usable size, peer max_packet)."""
        usable = self.cfg["mtu"] - (4 if self.crc and not self.stream else 0)
        return min(usable, self.pr["max_packet"])

    def wire(self, pkt, mine):
        """The unit on the wire for pkt, sent by the link (mine) or by the peer."""
        snd, rcv = (self.nonce, self.pr["nonce"]) if mine else (self.pr["nonce"], self.nonce)
        out = pkt + P.trailer(snd, rcv, pkt) if self.crc else pkt
        return P.frame(out) if self.stream else out

    def tx(self, pkt, lead=False):
        """Step: the link under test returns pkt (framed, with CRC when the binding has it).

        lead=True puts the extra 00 of spec 4.4 in front of the frame (stream binding only).
        """
        return "tx " + hx((b"\x00" if lead else b"") + self.wire(pkt, True))

    def rx(self, pkt, lead=False):
        """Step: the peer's pkt arrives at the link under test (lead as for tx)."""
        return "rx " + hx((b"\x00" if lead else b"") + self.wire(pkt, False))

    def hello_me(self, e=0, echo=0, **kw):
        """A HELLO as the link under test sends it (capabilities bit 0 = reliable and ordered, spec 3.4)."""
        c = self.cfg
        return P.hello(self.nonce, echo, e, max_packet=c["max_packet"], max_message=c["max_message"],
                       frag_window=c["frag_window"], caps=c["reliable"] & c["ordered"],
                       names=c["names"], **kw)

    def hello_pr(self, e=0, echo=0, **kw):
        """A HELLO as the peer sends it (kw overrides fields of the HELLO)."""
        p = self.pr
        args = dict(max_packet=p["max_packet"], max_message=p["max_message"],
                    frag_window=p["frag_window"], caps=p["reliable"], names=p["names"])
        args.update(kw)
        return P.hello(p["nonce"], echo, e, **args)

    def m(self):
        """The agreed id count: min of both tables when the digests of the prefix agree, else 0."""
        return min(self.cfg["names"], self.pr["names"])

    def setup_payload(self, side, **kw):
        """SETUP payload of side 'me' or 'pr' (NAMES k = min(n, peer n), digest of that prefix)."""
        c = self.cfg if side == "me" else self.pr
        k = min(self.cfg["names"], self.pr["names"])
        digs = [int(x, 16) for x in c["digests"].split(",")] if c["names"] else [0]
        codecs = [int(x) for x in str(c["codecs"]).split(",")]
        return P.setup_payload(k, digs[k] if k else 0, int(c["schema"], 16), codecs)

    def setup_packets(self, side):
        """The DATA packets of a SETUP (channel 0, seq 0) cut for the packet size."""
        return P.split(0, P.SETUP, 0, b"", self.setup_payload(side), self.size(), True)

    def hs(self, upto, second=False):
        """Steps from 'up' to state hello, estab (SETUP taken), ready (peer SETUP acked) or open."""
        nonce, pr = self.nonce, self.pr["nonce"]
        if second:
            s = ["up %08X" % nonce, self.rx(self.hello_pr(0, 0)), self.tx(self.hello_me(0, pr)),
                 "state HELLO", self.rx(self.hello_pr(1, nonce))]
        else:
            s = ["up %08X" % nonce, self.tx(self.hello_me(0, 0)), "state HELLO",
                 self.rx(self.hello_pr(0, nonce))]
        s += ["state ESTABLISHED", self.tx(self.hello_me(1, pr))]
        if not second:
            s.append(self.rx(self.hello_pr(1, nonce)))
        steps = {"hello": s[:4 if second else 3]}
        s += [self.tx(p) for p in self.setup_packets("me")]
        s.append("state ESTABLISHED")
        steps["estab"] = list(s)
        s += [self.rx(p) for p in self.setup_packets("pr")] + [self.tx(P.ack_final(0, 0, 0))]
        steps["ready"] = list(s)
        s += [self.rx(P.ack_final(0, 0, 0)), "got event OPEN arg=%d" % self.m(), "state OPEN"]
        steps["open"] = s
        return steps[upto]
