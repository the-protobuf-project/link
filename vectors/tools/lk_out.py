"""Writer of linkvec text (Vec) and the step lines that cases use."""

from lk_units import rx_count
from lk_wire import hx


class Vec:
    """One .linkvec file: macros first, then cases; names are unique."""

    def __init__(self, title, strict=False):
        """title goes into the header comment; strict=True records every event (no case ignores one)."""
        self.head, self.macros, self.cases, self.names = [title], {}, [], set()
        self.ignore = () if strict else ("CAN_SEND",)

    def _name(self, name):
        """Register a block name and fail when it was used already."""
        assert name not in self.names, "duplicate name " + name
        self.names.add(name)

    def run(self, pair, upto, second=False):
        """Return the 'run' step for the handshake macro of pair up to state upto."""
        name = "%s_%s%s" % (upto, pair.key, "_second" if second else "")
        body = pair.hs(upto, second)
        if name in self.macros:
            assert self.macros[name] == body, "macro differs: " + name
        else:
            self._name(name)
            self.macros[name] = body
        return "run " + name

    def case(self, name, ref, pair, steps, ignore=None, io=False):
        """Add a link case: ref, the link line of pair, ignored events, then the steps.

        ignore=None takes the default of the file (strict files ignore nothing). io=True ends the case
        with the counters PACKETS_IN and PACKETS_OUT (spec 3.6) computed from its rx and tx steps.
        """
        self._name(name)
        assert len(ref) <= 114, "ref over 120 columns in " + name
        steps = list(flat(steps))
        if io:
            steps.append(self.io_count(steps, pair))
        lines = ["case " + name, "  ref " + ref]
        if pair is not None:
            lines += ["  " + x for x in pair.link()]
        lines += ["  ignore event " + e for e in (self.ignore if ignore is None else ignore)]
        self.cases.append(lines + ["  " + s for s in steps] + ["end"])

    def io_count(self, steps, pair=None):
        """The step 'count PACKETS_IN=n PACKETS_OUT=m': rx units handed to 3.5 (frames of a stream, 4.4) and tx packets."""
        flat_steps = [t for s in steps for t in (self.macros[s[4:]] if s.startswith("run ") else [s])]
        n_out = sum(1 for t in flat_steps if t.startswith("tx ") and t != "tx -")
        return "count PACKETS_IN=%d PACKETS_OUT=%d" % (rx_count(flat_steps, pair), n_out)

    def fn(self, name, ref, line):
        """Add a function case (crc, cobs_encode or cobs_decode) of one line."""
        self._name(name)
        self.cases.append(["case " + name, "  ref " + ref, "  " + line, "end"])

    def text(self):
        """The whole file as text, LF line ends, ending with one LF."""
        out = ["linkvec 1"] + ["# " + h for h in self.head] + [""]
        for n, body in self.macros.items():
            out += ["macro " + n] + ["  " + s for s in body] + ["end", ""]
        for c in self.cases:
            out += c + [""]
        return "\n".join(out)


def flat(steps):
    """Flatten nested lists of step strings."""
    for s in steps:
        if isinstance(s, (list, tuple)):
            yield from flat(s)
        else:
            yield s


def count(**kw):
    """Step: counters must have exactly these values."""
    return "count " + " ".join("%s=%d" % kv for kv in kw.items())


def clock(ms):
    """Step: the time of the case becomes ms without entering the core (no timer runs); the next entering step runs the due timers."""
    return "clock %d" % ms


def got_msg(ch, ident, ack, payload):
    """Step: the oldest callback is a delivered message."""
    return "got message ch=%d id=%d ack=%d payload=%s" % (ch, ident, ack, hx(payload))


def got_res(call, status, payload=b""):
    """Step: the oldest callback is a call completion or an acknowledged publish or ping."""
    return "got result call=%d status=%d payload=%s" % (call, status, hx(payload))


def publish(ch, ident, ack, payload, res="OK"):
    """Step: publish and the local result."""
    return "publish ch=%d id=%d ack=%d payload=%s -> %s" % (ch, ident, ack, hx(payload), res)


def call(ch, ident, deadline, payload, res="OK call=1"):
    """Step: issue a call and its local result."""
    return "call ch=%d id=%d deadline=%d payload=%s -> %s" % (ch, ident, deadline, hx(payload), res)
