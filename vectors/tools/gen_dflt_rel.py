"""Defaults of fragments.linkvec and reliability.linkvec: keys written as 0 select the default (spec 6.5, 13; api.md 2).

Every case writes the key as 0 on its link line (Pair option zero) and shows the default in a deadline or in a refusal.
"""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_rel_frag_rx import HDR, frags  # noqa: E402
from gen_rel_lib import P, Slot, count, ends_of, got_res, pair, pl, pub  # noqa: E402
from gen_rel_timers import exhaust  # noqa: E402
from lk_out import publish  # noqa: E402


def fragments(v):
    """rx_slots 0 (default 2): the third fragmented message is BUSY; reassembly_timeout 0 (default 3000): the slot goes at 3000."""
    z = pair("A", zero=("rx_slots",))
    hold = [z.rx(frags(1)[0]), "tx -", z.rx(frags(2)[0]), "tx -"]
    v.case("dflt_rx_slots_0_pool_of_two", "13, 6.2: rx_slots 0 is the default 2: two slots held, a third message is BUSY", z,
           [v.run(z, "open"), hold, z.rx(frags(3)[0]), z.tx(P.ack_final(3, 1, 0)), count(REFUSED_BUSY=1), "tx -"])
    t, pk = pair("A", zero=("reassembly_timeout",)), frags(3)
    s = Slot(t, pk, ends_of(pk, HDR, 40), 8, False, ch=3, payload=pl(40))
    v.case("dflt_reassembly_timeout_0_3000", "13, 6.2, 6.5: reassembly_timeout 0 is the default 3000: slot freed at 3000; BUSY", t,
           [v.run(t, "open"), s.feed(0), "deadline 3000", "now 2999", "tx -", "deadline 3000", "now 3000", "tx -",
            "deadline -", t.rx(pk[1]), t.tx(P.ack_final(3, 1, 0)), count(REFUSED_BUSY=1), "tx -"])


def reliability(v):
    """tx_slots 0 (default 2): the third acknowledged send is WOULD_BLOCK; ack_timeout 0 and retries 0: the schedule of the mode."""
    z = pair("A", zero=("tx_slots",))
    v.case("dflt_tx_slots_0_pool_of_two", "13, 6.7: tx_slots 0 is the default 2: two acknowledged sends hold both, a third is "
           "WOULD_BLOCK", z,
           [v.run(z, "open"), publish(1, 32, 1, b"\x01"), publish(2, 32, 1, b"\x01"),
            publish(3, 32, 1, b"\x01", "WOULD_BLOCK"), count(WOULD_BLOCK=1), z.tx(pub(0, True, ch=1)),
            z.tx(pub(0, True, ch=2)), "tx -", z.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "got event CAN_SEND",
            publish(3, 32, 1, b"\x01"), z.tx(pub(0, True, ch=3)), "tx -"])
    r, n = pair("A", zero=("ack_timeout", "retries")), pair("A", reliable=0, zero=("ack_timeout", "retries"))
    exhaust(v, "dflt_ack_timeout_retries_0_reliable", "6.4, 6.5: ack_timeout 0 and retries 0, both RELIABLE: 2000, 4000, 8000 ms, "
            "2 retransmissions", r, [2000, 4000, 8000])
    exhaust(v, "dflt_ack_timeout_retries_0_progress_acks", "6.4, 6.5: ack_timeout 0 and retries 0, progress ACKs: 400, 800, 1600, "
            "3200, 3200, 3200 ms, 5 retransmissions", n, [400, 800, 1600, 3200, 3200, 3200])
