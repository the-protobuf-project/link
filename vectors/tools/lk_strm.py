"""Helpers of the streaming vectors, written from spec sections 3.4, 7.1 and 7.7: packets, credit rules, the link pair."""

import zlib

import lk_pkt as P
from lk_pair import Pair
from lk_wire import u16

ITEM, END, RITEM, GRANT, RGRANT = 4, 5, 6, 7, 8
CALLER_KINDS = (P.REQUEST, P.CANCEL, ITEM, END, RGRANT)   # sent by the caller; the others by the callee (7.1)
ROLE_W = {"A": 2, "B": 1}                                  # stream_window of A and of B in X8


def h_item(call):
    """Message header of ITEM, END and RITEM: the call_id u16 (7.1)."""
    return u16(call)


def h_grant(call, limit):
    """Message header of GRANT and RGRANT: call_id u16, limit u8 (7.1)."""
    return u16(call) + bytes([limit])


def caps(reliable, window):
    """HELLO byte 15 (3.4): bit 0 RELIABLE, bits 7-4 stream_window."""
    return (reliable & 1) | window << 4


class Sender:
    """The sender end of a stream (7.7): sent and limit, both u8; the limit starts at the receiver's W."""

    def __init__(self, w):
        """The peer's stream_window w is the first limit."""
        self.sent, self.limit = 0, w

    def credit(self):
        """True when an item may be sent: sent != limit (rule 1)."""
        return self.sent != self.limit

    def send(self):
        """An item is accepted by a send call: sent + 1."""
        assert self.credit()
        self.sent = (self.sent + 1) % 256

    def grant(self, v):
        """Rule 5: v is taken when (v - sent) mod 256 <= 15. Returns (applied, raised); raised as defined in 7.7."""
        if (v - self.sent) % 256 > 15:
            return False, False
        raised = (v - self.sent) % 256 > (self.limit - self.sent) % 256
        self.limit = v
        return True, raised


class Receiver:
    """The receiver end of a stream (7.7): received, consumed, granted, a pending grant; w is its own stream_window."""

    def __init__(self, w):
        """granted starts at w, received and consumed at 0."""
        self.w, self.received, self.consumed, self.granted, self.pending = w, 0, 0, w, False

    def inside(self):
        """True when an item may be admitted: received != granted (rule 6)."""
        return self.received != self.granted

    def deliver(self):
        """An item was delivered and answered OK: received + 1."""
        assert self.inside()
        self.received = (self.received + 1) % 256

    def limit(self):
        """The current limit: (consumed + W) mod 256 (rule 2)."""
        return (self.consumed + self.w) % 256

    def consume(self, n):
        """The application took n items; rule 3: a grant is pending when (limit - granted) mod 256 >= ceil(W / 2)."""
        assert 0 < n <= (self.received - self.consumed) % 256, "consume: more than delivered and not yet taken"
        self.consumed = (self.consumed + n) % 256
        self.pending = self.pending or (self.limit() - self.granted) % 256 >= -(-self.w // 2)
        return self.pending

    def take(self):
        """Rule 4: the grant is built when taken, with the current limit; granted becomes that value."""
        assert self.pending
        self.granted, self.pending = self.limit(), False
        return self.granted


class SPair(Pair):
    """A Pair with the link key stream_window (own W) and the peer's W; the macro key follows the whole configuration."""

    def __init__(self, role="A", sw=None, psw=None, peer=None, **kw):
        """sw: own stream_window (default that of X8: A 2, B 1); psw: the peer's (default the other role's); kw: link keys."""
        sw = ROLE_W[role] if sw is None else sw
        peer = dict(peer or {}, stream_window=ROLE_W["B" if role == "A" else "A"] if psw is None else psw)
        kw.setdefault("names", 3)
        super().__init__("k", role=role, peer=peer, **kw)
        self.cfg["stream_window"] = sw
        text = repr((role, self.link(), sorted(self.pr.items())))
        self.key = "s%s%08x" % (role.lower(), zlib.crc32(text.encode()))

    def link(self):
        """The 'link' lines of Pair, with stream_window=W added when it is not 0 (the default of the vectors)."""
        lines = super().link()
        w = self.cfg.get("stream_window", 0)
        if w:
            part = " stream_window=%d" % w
            if lines and len(lines[-1]) + len(part) <= 108:
                lines[-1] += part
            else:
                lines.append("link" + part)
        return lines

    def hello_me(self, e=0, echo=0, **kw):
        """A HELLO as the link under test sends it: Pair's, with the stream_window in byte 15."""
        c = self.cfg
        return P.hello(self.nonce, echo, e, max_packet=c["max_packet"], max_message=c["max_message"],
                       frag_window=c["frag_window"], caps=caps(c["reliable"] & c["ordered"], c["stream_window"]),
                       names=c["names"], **kw)

    def hello_pr(self, e=0, echo=0, **kw):
        """A HELLO as the peer sends it, with its stream_window in byte 15."""
        kw.setdefault("caps", caps(self.pr["reliable"], self.pr["stream_window"]))
        return super().hello_pr(e, echo, **kw)
