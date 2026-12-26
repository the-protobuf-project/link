"""Reliability vectors, extra part: a configured ack_timeout against the cap of the mode (spec 6.4, 6.5) and a final ACK for
a message of which no packet was taken (6.3)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_rel_lib import P, count, got_res, pair, pub  # noqa: E402
from gen_rel_timers import exhaust  # noqa: E402
from lk_out import publish  # noqa: E402


def configured(v):
    """A configured ack_timeout: the cap is the one of the mode, never below the initial timeout (6.4)."""
    n = pair("A", reliable=0, ack_timeout=5000, retries=3)
    exhaust(v, "timer_configured_above_cap_progress", "6.4, 6.5: ack_timeout 5000 is above the cap 3200: it does not shrink; "
            "3 retransmissions", n, [5000, 5000, 5000, 5000])
    r = pair("A", ack_timeout=1500, retries=4)
    exhaust(v, "timer_configured_reliable_cap_8000", "6.4, 6.5: both RELIABLE, ack_timeout 1500: 1500, 3000, 6000, then the cap "
            "8000 (not 3200)", r, [1500, 3000, 6000, 8000, 8000])


def not_taken(v):
    """A final ACK that carries the seq of an accepted message, before any packet of it was taken, matches nothing (6.3)."""
    a = pair("A")
    v.case("ack63_final_before_first_packet_taken", "6.3: a final ACK for a message with no packet taken yet: UNSOLICITED_ACK; the "
           "real ACK completes it", a,
           [v.run(a, "open"), publish(1, 32, 1, b"\x01"), a.rx(P.ack_final(1, 0, 0)), count(UNSOLICITED_ACK=1), a.tx(pub(0)),
            "deadline 2000", "tx -", a.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "deadline -", "state OPEN"])
