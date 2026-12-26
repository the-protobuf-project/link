"""Setup vectors, part c: a table with no digest (spec 8.5, 9.3) and the SETUP answers that are no refusal (8.5, 8.6)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
import gen_hs_setup_b as B  # noqa: E402
from gen_hs_lib import P, count  # noqa: E402
from lk_pair import Pair  # noqa: E402


class Bare(Pair):
    """A link with names=n and no digests (the file gives no 'digests'): the digest of its table is 0, no prefix digest exists."""

    def __init__(self, key, **kw):
        """As Pair (names 3 unless given), but the link under test keeps no digests."""
        kw.setdefault("names", 3)
        super().__init__(key, **kw)
        self.cfg["digests"] = "-"

    def setup_payload(self, side, **kw):
        """My SETUP: k = 0 when the smaller table is empty, else k = own n (no prefix digest), digest 0 (8.5, 9.3)."""
        if side != "me":
            return super().setup_payload(side)
        n = self.cfg["names"]
        codecs = [int(x) for x in str(self.cfg["codecs"]).split(",")]
        return P.setup_payload(n if min(n, self.pr["names"]) else 0, 0, int(self.cfg["schema"], 16), codecs)


def no_digest(v):
    """A table with no digests: k = own n when the prefix digest is missing, k = 0 and digest 0 when the smaller table is empty."""
    import gen_hs_setup as S   # imported here: gen_hs_setup imports this module
    agree, rejected = S.agree, S.rejected
    p = Bare("nb2", peer=dict(names=2, digests=S.D3[:26]))
    agree(v, "setup_names_no_digest_peer_shorter", "8.5, 9.3: no digest for k = 2: my SETUP has k = own n = 3, digest 0; "
          "NAMES_DIFFER", p, [("NAMES_DIFFER",)], 0, [rejected(32)])
    p = Bare("nb0", peer=dict(names=0))
    agree(v, "setup_names_no_digest_peer_empty", "9.3: m = 0 and no digest at all: k = 0, digest 0 (not k = own n); no event",
          p, [], 0, [rejected(32)])


def not_a_refusal(v):
    """A second SETUP answered UNSUPPORTED is no refusal; the 9th BUSY of my SETUP reports nothing (8.5, 8.6, 6.6)."""
    p = L.pa("a")
    q = L.renew(p, L.NEW[0])
    again = P.data(0, P.SETUP, 1, p.setup_payload("pr"), True)
    steps = [L.nonce(L.NEW[0]), v.run(p, "estab"), L.setup_rx(p), p.tx(L.ACK), "tx -", p.rx(again),
             p.tx(P.ack_final(0, 4, 1)), count(REFUSED_UNSUPPORTED=1), "tx -", "state ESTABLISHED"]
    for t in (2000, 6000):
        steps += ["now %d" % (t - 1), "tx -", "now %d" % t, L.setup_tx(p)]
    v.case("setup_second_setup_in_established_no_refusal", "8.5, 8.6: a second SETUP answered UNSUPPORTED: no event, "
           "setup_timeout goes on (SETUP_TIMEOUT at 10000)", p,
           steps + ["now 9999", "tx -", "state ESTABLISHED", "now 10000", L.lost("SETUP_TIMEOUT"), "state HELLO",
                    q.tx(q.hello_me(0, 0)), "deadline 10500", count(SESSIONS_LOST=1, RETRANSMITS=2, SESSIONS_OPENED=0)])
    s = L.pa("sb", setup_timeout=20000)
    r = L.renew(s, L.NEW[0])
    steps, t, delay = [L.nonce(L.NEW[0]), v.run(s, "estab")], 0, 100
    for seq in range(8):   # BUSY for send 1 to 8, each followed by the resend with the next seq after 100, 200, ... 3200 ms
        pk = P.split(0, P.SETUP, seq + 1, b"", s.setup_payload("me"), s.size(), True)
        steps += [s.rx(P.ack_final(0, 1, seq)), "tx -", "now %d" % (t + delay - 1), "tx -", "now %d" % (t + delay),
                  [s.tx(x) for x in pk]]
        t, delay = t + delay, min(2 * delay, 3200)
    v.case("setup_ninth_busy_reports_nothing", "6.6, 8.5, 8.6: BUSY for the 9th send of my SETUP (12700): nothing reported; "
           "SETUP_TIMEOUT at 20000", s,
           steps + [s.rx(P.ack_final(0, 1, 8)), "tx -", "now 19999", "tx -", "state ESTABLISHED", "now 20000",
                    L.lost("SETUP_TIMEOUT"), "state HELLO", r.tx(r.hello_me(0, 0)), "deadline 20500",
                    count(SESSIONS_LOST=1, RETRANSMITS=0, SESSIONS_OPENED=0)])


def after_refusal(v):
    """The peer's SETUP was refused: a later SETUP is answered UNSUPPORTED and not processed (8.5, 8.6)."""
    p = L.pa("a")
    again = P.data(0, P.SETUP, 1, p.setup_payload("pr"), True)
    for status, payload in B.BAD:
        n = {"REFUSED_" + status: 1}
        n["REFUSED_UNSUPPORTED"] = n.get("REFUSED_UNSUPPORTED", 0) + 1
        v.case("setup_after_refused_%s_next_setup_unsupported" % status.lower(), "8.5, 8.6: SETUP refused (%s), then "
               "another: UNSUPPORTED, not processed, no OPEN, no timeout" % status, p,
               [v.run(p, "estab"), p.rx(P.data(0, P.SETUP, 0, payload, True)), L.ev("ESTABLISHED_NOT_OPEN", status),
                p.tx(P.ack_final(0, B.CODE[status], 0)), p.rx(L.ACK), "state ESTABLISHED", p.rx(again),
                p.tx(P.ack_final(0, 4, 1)), "tx -", count(**n), B.quiet(p)])


def after_busy(v):
    """The peer's SETUP answered BUSY was not processed: the next SETUP is processed normally (8.5, 6.2, 6.6)."""
    f = L.pa("f2", codecs="1,4")
    old, new = f.setup_packets("pr"), P.split(0, P.SETUP, 1, b"", f.setup_payload("pr"), f.size(), True)
    v.case("setup_peer_setup_busy_then_next_processed", "8.5, 6.2: the peer's SETUP answered BUSY (no slot), then the next: OK",
           f, [v.run(f, "estab"), f.rx(old[1]), f.tx(P.ack_final(0, 1, 0)), count(REFUSED_BUSY=1), "tx -",
               "state ESTABLISHED", f.rx(new[0]), "tx -", f.rx(new[1]), f.tx(P.ack_final(0, 0, 1)), "tx -",
               count(REFUSED_UNSUPPORTED=0), f.rx(L.ACK), L.ev("OPEN", 3), "state OPEN"])
