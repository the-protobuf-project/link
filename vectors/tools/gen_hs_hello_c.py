"""Handshake vectors, part c: stale HELLOs, peer restart by echo, the nonce queue, versions (8.2, 8.4, 15)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import P, count  # noqa: E402


def stale(v):
    """Step 2(b): a HELLO of another nonce that does not echo mine keeps the session and records nothing."""
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    h1 = p.hello_me(1, nb)
    for st, name in (("open", "OPEN"), ("estab", "ESTABLISHED")):
        v.case("hs_old_hello_keeps_session_" + st, "8.2 step 2(b), 15 Repeated old HELLO: one HELLO(1, b), the real "
               "peer nonce is still b", p,
               [v.run(p, st), "now 100", p.rx(L.hp(p, L.B0, 0, 0)), p.tx(h1), "tx -", "state " + name, "now 200",
                p.rx(p.hello_pr(0, na)), p.tx(h1), "tx -", "state " + name])
    v.case("hs_old_hello_echoing_other_nonce", "8.2 step 2(b): E = 1 with the echo of an older nonce of mine", p,
           [v.run(p, "open"), "now 100", p.rx(L.hp(p, L.B0, 1, L.A0)), p.tx(h1), "tx -", "state OPEN"])
    k = L.pa("k", mtu=244)
    pl = bytes(range(100))
    v.case("hs_old_hello_records_nothing", "8.2 step 2(b): the sizes of the stale HELLO are not recorded", k,
           [v.run(k, "open"), "now 100", k.rx(L.hp(k, L.B0, 0, 0, max_packet=30)), k.tx(k.hello_me(1, nb)), "tx -",
            L.publish(1, 32, 1, pl), k.tx(P.data(1, P.PUBLISH, 0, L.PUB + pl, True)), "tx -"])


def restart(v):
    """Step 2(a): a restarted peer is proven by the echo of my nonce; a stale HELLO can establish wrongly."""
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    q = L.renew(L.peer(p, L.B2), L.NEW[0])
    v.case("hs_peer_restart_by_echo", "8.2 step 2 (b) then (a), 15 Peer restart: one more round trip proves it", p,
           [v.run(p, "open"), "now 1000", p.rx(L.hp(p, L.B2, 0, 0)), p.tx(p.hello_me(1, nb)), "tx -", "state OPEN",
            L.nonce(L.NEW[0]), p.rx(L.hp(p, L.B2, 0, na)), L.lost("PEER_RESTART"), "state HELLO",
            q.tx(q.hello_me(0, L.B2)), "deadline 1500", "tx -", L.reopen(q),
            count(SESSIONS_OPENED=2, SESSIONS_LOST=1)])
    n = L.NEW
    r = [L.renew(p, n[0]), L.renew(p, n[1])]
    close = P.data(0, P.CLOSE, 0, b"\x00")
    v.case("hs_restart_takes_nonces_in_order", "8.1, 8.2: every restart at HELLO asks the nonce source once; the "
           "values are used in order", p,
           [L.nonce(n[0]), L.nonce(n[1]), v.run(p, "open"), "now 1000", p.rx(close), L.lost("CLOSE_RECEIVED"),
            r[0].tx(r[0].hello_me(0, 0)), L.reopen(r[0]), "now 3000", r[0].rx(close), L.lost("CLOSE_RECEIVED"),
            r[1].tx(r[1].hello_me(0, 0)), "tx -", "state HELLO"])
    b0 = L.hp(p, L.B0, 0, na)   # a late copy of an old HELLO of B that echoes my nonce
    q0 = L.renew(L.peer(p, L.B0), na)
    q1 = L.renew(L.peer(p, L.C0), L.NEW[0])
    v.case("hs_stale_hello_establishes_wrongly", "15: a late old HELLO that echoes my nonce establishes (step 3); the "
           "real peer's HELLO corrects it (step 2a)", p,
           [L.up(na), p.tx(p.hello_me(0, 0)), p.rx(b0), "state ESTABLISHED", q0.tx(q0.hello_me(1, L.B0)),
            L.setup_tx(q0), p.rx(L.ACK), "now 150", L.nonce(L.NEW[0]), p.rx(L.hp(p, L.C0, 0, na)),
            L.lost("PEER_RESTART"), "state HELLO", q1.tx(q1.hello_me(0, L.C0)), "tx -", L.reopen(q1)])
    d = L.pb("b")
    nd, q2 = d.nonce, L.renew(L.peer(d, L.A0), L.NEW[0])
    v.case("hs_reordered_old_hello_resets", "15: a late HELLO of an earlier attempt that echoes my nonce cannot be told "
           "from a restart", d,
           [v.run(d, "open"), "now 1000", L.nonce(L.NEW[0]), d.rx(L.hp(d, L.A0, 1, nd)), L.lost("PEER_RESTART"),
            "state HELLO", q2.tx(q2.hello_me(0, L.A0)), "tx -"])


def versions(v):
    """8.2 step 3, 8.4: incompatible versions are answered once per nonce; a newer range that overlaps is fine."""
    p = L.pa("a")
    na, nb = p.nonce, p.pr["nonce"]
    h0 = p.hello_me(0, 0)
    inc, inc0 = p.hello_pr(0, 0, ver=0x22), L.hp(p, L.B0, 0, 0, ver=0x22)
    v.case("hs_incompatible_answered_once_per_nonce", "8.2 step 3: one event and one reply per nonce, echo 0, "
           "schedule untouched", p,
           [L.up(na), p.tx(h0), "now 100", p.rx(inc), L.ev("INCOMPATIBLE_VERSION"), p.tx(h0), "tx -", p.rx(inc),
            "tx -", "deadline 500", "now 200", p.rx(inc0), L.ev("INCOMPATIBLE_VERSION"), p.tx(h0), p.rx(inc0), "tx -",
            "state HELLO"])
    for ver in (0x22, 0xFF, 0x32):
        v.case("hs_incompatible_range_%02x_never_establishes" % ver, "8.2 step 3: no ESTABLISHED with it, even when "
               "E = 1 and my nonce is echoed", p,
               [L.up(na), p.tx(h0), p.rx(p.hello_pr(1, na, ver=ver)), L.ev("INCOMPATIBLE_VERSION"), p.tx(h0), "tx -",
                "state HELLO"])
    v.case("hs_incompatible_reply_outside_limits", "6.5: the reply to an incompatible HELLO is not counted by the "
           "stray limit, and does not use it up", p,
           [L.up(na), p.tx(h0), p.rx(P.data(1, P.PUBLISH, 0, L.PUB + b"\x01", True)), count(NOT_ESTABLISHED=1),
            p.tx(h0), "now 20", p.rx(inc), L.ev("INCOMPATIBLE_VERSION"), p.tx(h0), "now 40",
            p.rx(P.ack_final(1, 0, 0)), "tx -", "now 110", p.rx(P.ack_final(1, 0, 0)), p.tx(h0), "tx -"])
    for ver in (0x21, 0xF1, 0x31):
        v.case("hs_newer_range_%02x_overlaps" % ver, "8.2 step 3, 8.4: agreed = min of the highest; 1 >= max of the "
               "lowest: compatible", p,
               [L.up(na), p.tx(h0), p.rx(p.hello_pr(0, na, ver=ver)), "state ESTABLISHED", p.tx(p.hello_me(1, nb)),
                L.setup_tx(p), "tx -"])
    v.case("hs_session_ignores_version_of_later_hello", "8.2 step 4: later HELLOs of the same nonce change nothing", p,
           [v.run(p, "open"), "now 500", p.rx(p.hello_pr(1, na, ver=0x22)), "tx -", "state OPEN"])
