"""How many units reach spec 3.5 for the rx chunks of a stream case (3.6 PACKETS_IN, 4.4 receiver of a byte stream)."""

from lk_wire import cobs_decode


def stream_units(chunks, max_packet, crc=True):
    """Count the units handed to 3.5 for these chunks (bytes), the way the receiver of 4.4 reads the stream.

    A frame that is empty, longer than Fmax (FRAME_TOO_LONG), not valid COBS, or decodes to zero bytes (the frame 01)
    is not handed over (3.6 PACKETS_IN). Fmax = n + ceil(n/254), n = max_packet (+ 4 with CRC).
    """
    n = max_packet + (4 if crc else 0)
    fmax = n + -(-n // 254)
    buf, over, units = bytearray(), False, 0
    for chunk in chunks:
        for b in chunk:
            if b:
                if over:
                    continue
                if len(buf) >= fmax:
                    over = True
                else:
                    buf.append(b)
                continue
            if buf and not over:
                try:
                    units += len(cobs_decode(bytes(buf))) > 0
                except ValueError:
                    pass
            buf, over = bytearray(), False
    return units


def rx_count(steps, pair):
    """PACKETS_IN of a case: the non-empty rx units of a datagram binding, the framed units of a stream binding."""
    chunks = [bytes.fromhex(w[1]) for w in (s.split(" ") for s in steps) if w[0] == "rx" and len(w) == 2 and w[1] != "-"]
    if pair is not None and pair.stream:
        return stream_units(chunks, pair.cfg["max_packet"], pair.crc)
    return len(chunks)
