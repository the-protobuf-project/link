"""Shared fixtures of the gen_sec*.py generators (protected sessions): the links, step shortcuts and the file writer."""

import lk_pkt as P
from gen_rel_vec import refused
from lk_out import count
from lk_seal import secure
from lk_seal_flow import Flow
from lk_seal_pair import SPair
from lk_wire import u32

ST = {"OK": 0, "BUSY": 1, "TOO_LARGE": 2, "UNKNOWN_ID": 3, "UNSUPPORTED": 4, "MALFORMED": 7, "AUTH": 8}
NAME = {v: k for k, v in ST.items()}
NO_PROTECTION = dict.fromkeys(("PLAIN", "NO_KEYS", "REPLAY", "AUTH"), 0)


def la(key="a", **kw):
    """Link A (nonce 11223344, the Noise responder) under test, required, both sides RELIABLE, unit 244."""
    return SPair(key, role="A", **kw)


def lb(key="b", **kw):
    """Link B (nonce A1B2C3D4, the Noise initiator) under test, required, both sides RELIABLE, unit 244."""
    return SPair(key, role="B", **kw)


def go(v, p, upto):
    """The 'run' step of the macro that brings p to hello, estab, keyed, ready or open (lk_seal_flow.stages)."""
    return v.run(p, upto, p.second)


def flow(p, stage="open"):
    """A Flow whose counters stand where the stage leaves them (ct: link to peer, cr: peer to link)."""
    ct, cr = {"open": (2, 2), "ready": (2, 1), "keyed": (1, 0)}.get(stage, (0, 0))
    return Flow(p, ct, cr)


def ack(status=0, seq=0, ch=0):
    """A final ACK (plain or inner) for seq on channel ch."""
    return P.ack_final(ch, status, seq)


def got_ref(status):
    """The step 'got event SECURITY_REFUSED' with the status name."""
    return "got event SECURITY_REFUSED arg=" + NAME[status]


def refcount(status):
    """The count steps of the counter that a refusal with this status moves: AUTH (3.6), else REFUSED_<status>."""
    return noprot(AUTH=1) if status == 8 else refused(**{NAME[status]: 1})


def pub(seq, payload=b"\x01", ch=1, ident=32):
    """A best-effort PUBLISH of the peer (inner packet) with this seq."""
    return P.data(ch, P.PUBLISH, seq, P.h_publish(ident) + payload)


def got_pub(payload=b"\x01", ch=1, ident=32):
    """The step that matches the delivery of a best-effort PUBLISH."""
    return "got message ch=%d id=%d ack=0 payload=%s" % (ch, ident, payload.hex().upper())


def renew(p, nonce=0x5566AA01, lead=False):
    """The steps (nonce for the source, tx of the HELLO of the new attempt) after a session loss at link p (8.1, 8.2).

    lead puts the extra 00 of 4.4 in front of the HELLO frame (a stream binding, a frame taken 100 ms or more after the last).
    """
    h = p.hello_me(0, 0)
    return "nonce %08X" % nonce, p.tx(h[:2] + u32(nonce) + h[6:], lead)


def lost(p, hello=True, nonce=0x5566AA01, at=10000):
    """The steps of the loss at setup_timeout (8.6, 8.7) after a refused handshake: the session stays ESTABLISHED until the
    time 'at' (10000 ms after ESTABLISHED), then SESSION_LOST arg=SETUP_TIMEOUT, state HELLO and (hello) the HELLO of the
    new attempt with the next nonce."""
    n, h = renew(p, nonce, p.stream)
    return [n, "now %d" % (at - 1), "tx -", "state ESTABLISHED", "now %d" % at, "got event SESSION_LOST arg=SETUP_TIMEOUT",
            "state HELLO"] + ([h] if hello else [])


def noprot(**kw):
    """The step that counts PLAIN, NO_KEYS, REPLAY and AUTH, 0 unless given."""
    return count(**dict(NO_PROTECTION, **kw))


def msg1(p, **kw):
    """The plain SECURE message 1 of the peer (seq 0) of the standard run, or of a changed one (see SPair.run)."""
    return secure(0, p.run(**kw).payload(1))
