"""SPair, the link under test of the security vectors (a Pair with the keys of 10.2 and the SECURE bit of 3.4).

For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).
"""

import lk_pkt as P
from lk_pair import Pair
from lk_seal import E1, E2, E3, E4, PSK, Run


class SPair(Pair):
    """A Pair whose link line carries security, key_id and keys; sess 2 uses the ephemeral keys of the next session."""

    def __init__(self, key, role="A", peer=None, security="required", key_id=1, keys=None, sess=1, **kw):
        """security is required or off; keys maps key_id to a 32-byte key (default {1: PSK}); peer={secure: 0} clears
        the SECURE bit of the peer's HELLO; the other arguments are those of Pair (mtu defaults to 244, names to 3)."""
        kw.setdefault("mtu", 244)
        kw.setdefault("names", 3)
        super().__init__(key, role=role, peer=peer, **kw)
        self.mode, self.kid, self.sess = security, key_id, sess
        self.keys = {1: PSK} if keys is None else keys
        self.pr.setdefault("secure", 1)

    @property
    def init(self):
        """True when this link is the Noise initiator: its nonce is the larger one (10.3)."""
        return self.nonce > self.pr["nonce"]

    @property
    def progress(self):
        """True when progress ACKs are in use: not both sides RELIABLE (4.2)."""
        return not (self.cfg["reliable"] & self.cfg["ordered"] and self.pr["reliable"])

    @property
    def second(self):
        """True when the peer's first HELLO comes first (B in X3)."""
        return self.role == "B"

    def link(self):
        """The link lines of Pair, then the security keys of a required side (docs/vectors.md, Protected sessions)."""
        out = super().link()
        if self.mode == "required":
            keys = ",".join("%d:%s" % (i, k.hex().upper()) for i, k in sorted(self.keys.items()))
            out.append("link security=required key_id=%d%s" % (self.kid, " keys=" + keys if keys else ""))
        return out

    def hello_me(self, e=0, echo=0, **kw):
        """A HELLO of the link under test: capabilities bit 0 reliable AND ordered, bit 1 SECURE when required."""
        c = self.cfg
        args = dict(max_packet=c["max_packet"], max_message=c["max_message"], frag_window=c["frag_window"],
                    names=c["names"], caps=(c["reliable"] & c["ordered"]) | (2 if self.mode == "required" else 0))
        args.update(kw)
        return P.hello(self.nonce, echo, e, **args)

    def hello_pr(self, e=0, echo=0, **kw):
        """A HELLO of the peer: bit 1 SECURE unless peer={secure: 0}."""
        kw.setdefault("caps", self.pr["reliable"] | (2 if self.pr["secure"] else 0))
        return super().hello_pr(e, echo, **kw)

    @property
    def e_lut(self):
        """The ephemeral private key the link under test is given for this session."""
        e = (E1, E2) if self.sess == 1 else (E3, E4)
        return e[0] if self.init else e[1]

    def run(self, ini=None, res=None, **mods):
        """The handshake run (keys and messages) of this pair; ini and res replace the HELLO packets of the initiator and
        the responder, mods the other Run arguments (psk, key_id, suite)."""
        d_ini, d_res = (self.hello_me(), self.hello_pr()) if self.init else (self.hello_pr(), self.hello_me())
        kw = dict(key_id=self.kid, e=(E1, E2) if self.sess == 1 else (E3, E4))
        kw.update(mods)
        return Run(ini or d_ini, res or d_res, **kw)

    def hs(self, upto, second=False):
        """Steps from 'up' to hello, estab, keyed, ready or open of the handshake of 10.3 (lk_seal_flow)."""
        import lk_seal_flow
        from lk_out import flat
        if self.mode == "off":
            return super().hs(upto, second)
        return list(flat(lk_seal_flow.stages(self, second)[upto]))
