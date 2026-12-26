"""Readings beside a 1024-byte acknowledged transfer (spec 5.5, X6), for scheduler.linkvec."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gen_rel_lib as L  # noqa: E402
from gen_rel_lib import P, got_res, pair, pl  # noqa: E402
from lk_out import publish  # noqa: E402

READING = bytes.fromhex("08CC21109 01C".replace(" ", ""))


def readings(v):
    """A best-effort reading during the 1024-byte transfer of channel 3: on channel 1, and on channel 3 itself."""
    a = pair("A", peer=dict(max_message=1024))
    pk = P.split(3, P.PUBLISH, 0, P.h_publish(32), pl(1024), a.size(), True)
    for ch, name, ref in ((1, "other_channel", "X6, 5.5 rule 4: channel 1 outranks channel 3, so the reading is next"),
                          (3, "same_channel", "X6, 5.5 rule 4 (b): best effort goes before the next first-pass packet")):
        rd = P.data(ch, P.PUBLISH, 0, P.h_publish(32) + READING)
        v.case("sched_reading_1024_" + name, ref, a,
               [v.run(a, "open"), publish(3, 32, 1, pl(1024)), a.tx(pk[0]), publish(ch, 32, 0, READING), a.tx(rd),
                [a.tx(x) for x in pk[1:]], "tx -", a.rx(P.ack_final(3, 0, 0)), got_res(0, 0), "tx -"])
