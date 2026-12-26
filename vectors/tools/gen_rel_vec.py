"""NVec, the Vec of the gen_rel*, gen_call* and gen_stream* generators: no event is ignored unless a case says so, and every
case ends with the counters of spec 3.6 that follow from its steps (packets, retransmissions, sessions, WOULD_BLOCK, expiries)."""

import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lk_out import Vec, count, flat  # noqa: E402
from lk_units import rx_count  # noqa: E402

DROPS = ("BAD_FORMAT BAD_TYPE RESERVED_FLAG TRUNCATED BAD_VARINT BAD_FRAGMENT BAD_HELLO CRC COBS FRAME_TOO_LONG "
         "EMPTY_FRAME OVERSIZE NOT_ESTABLISHED STALE_SEQ GAP NO_SLOT NO_CHANNEL UNSOLICITED_ACK BAD_ACK PROTOCOL").split()
REFUSED = ["REFUSED_" + s for s in "NOT_OPEN UNKNOWN_ID UNSUPPORTED NO_HANDLER MALFORMED TOO_LARGE BUSY".split()]


def zeros(names):
    """Count steps (each under 100 columns) that say these counters are 0."""
    out, cur = [], []
    for n in names:
        if sum(len(x) + 3 for x in cur + [n]) > 90:
            out.append(count(**dict.fromkeys(cur, 0)))
            cur = []
        cur.append(n)
    return out + [count(**dict.fromkeys(cur, 0))]


def refused(**kw):
    """Count steps for the seven REFUSED counters: those given (REFUSED_ prefix left out) and 0 for the others."""
    vals = dict.fromkeys(REFUSED, 0)
    vals.update({"REFUSED_" + k: v for k, v in kw.items()})
    return [count(**{k: vals[k] for k in REFUSED[:4]}), count(**{k: vals[k] for k in REFUSED[4:]})]


class NVec(Vec):
    """A Vec whose cases ignore no event (CAN_SEND included) and end with the counters their steps imply."""

    def expand(self, steps):
        """The steps with every 'run NAME' replaced by the steps of the macro."""
        for s in flat(steps):
            if s.startswith("run "):
                yield from self.macros[s[4:]]
            else:
                yield s

    def tally(self, steps, pair):
        """Counters that follow from the steps: units given (a stream: frames handed to 3.5, 4.4) and asked, a DATA packet
        taken again after a timer (a 'now' step between), entries into OPEN, session losses (SESSION_LOST events and a close()
        in ESTABLISHED or OPEN, 3.6), local sends that returned WOULD_BLOCK, call expiries."""
        stream, state = pair.stream, ""
        t, seen, epoch = dict.fromkeys(("PACKETS_IN", "PACKETS_OUT", "RETRANSMITS", "SESSIONS_OPENED", "SESSIONS_LOST",
                                        "WOULD_BLOCK", "CALLS_EXPIRED"), 0), {}, 0
        for s in self.expand(steps):
            w = s.split(" ")
            if w[0] in ("now", "clock"):
                epoch += 1
            elif w[0] == "state":
                state = w[1]
            elif w[0] == "close" and state in ("ESTABLISHED", "OPEN"):
                t["SESSIONS_LOST"] += 1
                state = "CLOSED"
            elif w[0] == "tx" and w[1] != "-":
                t["PACKETS_OUT"] += 1
                if not stream and int(w[1][:2], 16) >> 4 == 1:
                    t["RETRANSMITS"] += w[1] in seen and seen[w[1]] < epoch
                    seen[w[1]] = epoch
            elif w[0] in ("publish", "call", "ping", "reply") and s.endswith("-> WOULD_BLOCK"):
                t["WOULD_BLOCK"] += 1
            elif s.startswith("got event OPEN"):
                t["SESSIONS_OPENED"] += 1
            elif s.startswith("got event SESSION_LOST"):
                t["SESSIONS_LOST"] += 1
            elif s.startswith("got event CALL_EXPIRED") or (s.startswith("got result call=") and " status=4 " in s + " "
                                                            and not s.startswith("got result call=0")):
                t["CALLS_EXPIRED"] += 1
        t["PACKETS_IN"] = rx_count(list(self.expand(steps)), pair)
        return t

    def case(self, name, ref, pair, steps, ignore=(), **counts):
        """Add a link case; counts override the counters computed from the steps (a LOCAL_CLOSE counts as a loss)."""
        steps = list(flat(steps))
        if pair is not None:
            t = self.tally(steps, pair)
            t.update(counts)
            keys = list(t)
            steps += [count(**{k: t[k] for k in keys[:3]}), count(**{k: t[k] for k in keys[3:]})]
        super().case(name, ref, pair, steps, ignore)
