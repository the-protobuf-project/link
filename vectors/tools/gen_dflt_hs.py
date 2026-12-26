"""Defaults of setup.linkvec and handshake.linkvec: a key written as 0 selects the default (spec 6.5, 8.6, 13; api.md 2)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_hs_lib as L  # noqa: E402
from gen_hs_lib import count  # noqa: E402


def setup_timeout(v):
    """setup_timeout 0 (default 10000): not OPEN at 10000 ms is SETUP_TIMEOUT."""
    z = L.pa("a_z_setup_timeout", zero=("setup_timeout",))
    q = L.renew(z, L.NEW[0])
    v.case("dflt_setup_timeout_0_at_10000", "13, 6.5, 8.6: setup_timeout 0 is the default 10000: SETUP_TIMEOUT at 10000 ms", z,
           [L.nonce(L.NEW[0]), v.run(z, "estab"), z.rx(L.ACK), "now 9999", "tx -", "state ESTABLISHED", "now 10000",
            L.lost("SETUP_TIMEOUT"), "state HELLO", q.tx(q.hello_me(0, 0)), "tx -", "deadline 10500", count(SESSIONS_LOST=1)])


def hello(v):
    """frag_window 0 (default 8): the HELLO of the link carries 8 (3.4)."""
    z = L.pa("a_z_frag_window", zero=("frag_window",))
    v.case("dflt_frag_window_0_in_hello", "13, 3.4: frag_window 0 is the default 8: the HELLO carries frag_window 8", z,
           [L.up(z.nonce), z.tx(z.hello_me(0, 0)), "state HELLO", "tx -", "deadline 500"])
