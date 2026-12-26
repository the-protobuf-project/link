"""Writer of linkvec text (Vec) and the step lines that cases use."""

from lk_wire import hx


class Vec:
    """One .linkvec file: macros first, then cases; names are unique."""

    def __init__(self, title):
        """title goes into the header comment."""
        self.head, self.macros, self.cases, self.names = [title], {}, [], set()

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

    def case(self, name, ref, pair, steps, ignore=("CAN_SEND",)):
        """Add a link case: ref, the link line of pair, ignored events, then the steps."""
        self._name(name)
        lines = ["case " + name, "  ref " + ref]
        if pair is not None:
            lines += ["  " + x for x in pair.link()]
        lines += ["  ignore event " + e for e in ignore]
        self.cases.append(lines + ["  " + s for s in flat(steps)] + ["end"])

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
