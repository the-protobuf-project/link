"""Packet builders of Link, written from spec sections 3, 6.1, 7.1 and 8.5."""

from lk_wire import u16, u32, varint, crc_with_prefix, cobs_encode

# Final ACK statuses (spec 3.3) and kinds (7.1, 8.5).
OK, BUSY, TOO_LARGE, UNKNOWN_ID, UNSUPPORTED, NOT_OPEN, NO_HANDLER, MALFORMED = range(8)
PUBLISH, REQUEST, REPLY, CANCEL = range(4)
SETUP, PING, CLOSE = range(3)


def data(ch, kind, seq, body=b"", ack=False, flags=0):
    """A whole DATA packet: control, channel and kind, seq, then header and payload."""
    return bytes([0x10 | (2 if ack else 0) | flags, ch << 4 | kind, seq]) + body


def frag(ch, kind, seq, offset, chunk, ack=False, total=None, header=b""):
    """One FRAG packet; at offset 0 it carries total_len and the message header."""
    pkt = bytes([0x11 | (2 if ack else 0), ch << 4 | kind, seq]) + varint(offset)
    if offset == 0:
        pkt += varint(total) + header
    return pkt + chunk


def split(ch, kind, seq, header, payload, size, ack=False):
    """Packets of one message for packet size `size` (spec 6.1: fill every packet but the last)."""
    if 3 + len(header) + len(payload) <= size:
        return [data(ch, kind, seq, header + payload, ack)]
    total, off, out = len(payload), 0, []
    while off < total:
        fixed = 3 + len(varint(off))
        if off == 0:
            fixed += len(varint(total)) + len(header)
        chunk = payload[off:off + size - fixed]
        out.append(frag(ch, kind, seq, off, chunk, ack, total, header))
        off += len(chunk)
    return out


def ack_final(ch, status, seq):
    """A final ACK: control 20, channel and status, seq."""
    return bytes([0x20, ch << 4 | status, seq])


def ack_progress(ch, seq, offset):
    """A progress ACK: control 21, channel with status 0, seq, offset varint."""
    return bytes([0x21, ch << 4, seq]) + varint(offset)


def hello(my, echo, e=0, ver=0x11, max_packet=244, max_message=1024, frag_window=8,
          caps=1, names=0, ctrl=None):
    """A v1 HELLO of 18 bytes (spec 3.4); ctrl overrides the control byte."""
    return (bytes([e if ctrl is None else ctrl, ver]) + u32(my) + u32(echo) + u16(max_packet)
            + u16(max_message) + bytes([frag_window, caps]) + u16(names))


def h_publish(ident):
    """Message header of PUBLISH: the id varint."""
    return varint(ident)


def h_request(ident, call, deadline):
    """Message header of REQUEST: id, call_id u16, deadline_ms varint."""
    return varint(ident) + u16(call) + varint(deadline)


def h_reply(call, status):
    """Message header of REPLY: call_id u16, status u8."""
    return u16(call) + bytes([status])


def h_cancel(call):
    """Message header of CANCEL: call_id u16."""
    return u16(call)


def tlv(kind, value):
    """One SETUP TLV: type u8, length u8, value."""
    return bytes([kind, len(value)]) + value


def setup_payload(k, digest, schema, codecs):
    """The SETUP payload of spec 8.5: NAMES, SCHEMA, CODECS in this order."""
    return tlv(1, u16(k) + u32(digest)) + tlv(2, u32(schema)) + tlv(3, bytes(codecs))


def trailer(sender, receiver, pkt):
    """CRC trailer (4 bytes): prefix is sender nonce then receiver nonce; HELLO uses zeros."""
    if pkt[0] >> 4 & 3 == 0:
        prefix = bytes(8)
    else:
        prefix = u32(sender) + u32(receiver)
    return u32(crc_with_prefix(prefix, pkt))


def frame(content):
    """A stream frame: COBS of the content, then the 00 delimiter."""
    return cobs_encode(content) + b"\x00"
