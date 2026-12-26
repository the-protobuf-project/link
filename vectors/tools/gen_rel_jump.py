"""The retransmission timer after a silence of 2^31 ms or more (spec 13, 1, 6.4): the first step after the jump repeats the message."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_rel_lib import P, count, got_res, pair, pl, pub, sent  # noqa: E402
from lk_jumps import JUMPS  # noqa: E402
from lk_out import publish  # noqa: E402


def whole(v):
    """An acknowledged whole message in flight: at the first step after the jump it is retransmitted (RELIABLE: next timeout
    4000 ms; progress ACKs in use: 400 ms, then 800 ms), once, and the timer counts from that moment."""
    for mode, p, first, second in (("reliable", pair("A"), 2000, 4000), ("progress_acks", pair("A", reliable=0), 400, 800)):
        for tag, j, text in JUMPS:
            v.case("timer_jump_%s_%s_retransmit" % (tag, mode), "13, 6.4: after %s the message in flight is repeated, %s" % (
                   text, mode.replace("_", " ")), p,
                   [v.run(p, "open"), sent(p, 0), "deadline %d" % first, "now %d" % j, p.tx(pub(0)), "tx -",
                    "deadline %d" % (j + second), "now %d" % (j + second - 1), "tx -", "now %d" % (j + second), p.tx(pub(0)),
                    p.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "deadline -", "tx -", count(RETRANSMITS=2, SESSIONS_LOST=0),
                    "state OPEN"])


def fragments(v):
    """A fragmented acknowledged message in flight, both sides RELIABLE: the whole message is repeated from offset 0 at the
    first step after the jump."""
    p = pair("A")
    pk = P.split(1, P.PUBLISH, 0, P.h_publish(32), pl(40), 20, True)
    for tag, j, text in JUMPS[1:]:
        v.case("timer_jump_%s_reliable_fragments_repeated" % tag, "13, 6.4: after %s a message of 3 fragments is repeated" % text, p,
               [v.run(p, "open"), publish(1, 32, 1, pl(40)), [p.tx(x) for x in pk], "now %d" % j, [p.tx(x) for x in pk], "tx -",
                "deadline %d" % (j + 4000), p.rx(P.ack_final(1, 0, 0)), got_res(0, 0), "deadline -", "state OPEN"])
