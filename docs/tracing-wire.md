# Link call tracing, level 2: the trace context on the wire (proposal only)

**Decided by the project owner on 2026-12-28:** level 1 as designed (tracing.md) and option 0 of section 1 (the phone or gateway stamps the trace context when it exports the device's records) are approved. Nothing on the wire is approved: options A, B, C and D of section 2 are not. This file stays a proposal for the wire options, and level 2 is closed unless the owner opens it again.

**Apart from option 0, nothing here is accepted, built or put into spec.md; there is no code and no spec change. Level 1 (tracing.md) needs none of it.** Written 2026-12-28, before any code. Figures are computed from spec.md sections 3.2, 3.4, 4.2, 7.1 and 8.4 by hand, not measured.

## 1. What level 2 would add, and whether it is needed

W3C trace context is a trace id (16 bytes), a parent span id (8) and flags (1): **25 bytes**. Level 1 joins the records of two ends by the call key (tracing.md, section 2) and puts the same `link.call.key` on both spans, but a span at the device is not the child of the caller's span, and a trace id made upstream (backend to phone) does not reach the device.

ADVISOR (asked on 2026-12-28) ranked **no wire change first**, and I take it as the first step of this proposal:

- **Option 0: stamp at the edge, 0 bytes.** The phone or gateway that issues a call already holds the trace context of its own request. It keeps (session key, call_id) mapped to (trace id, its client span id) while the call is open. When it exports the device's level-1 records (the device's events, sent as a Link topic or read from a log), it fills in the trace id and the parent id of the device's operation. For backend to phone to device, with the device as the end point, this reaches the whole goal. The wire is needed only if the device **continues the trace itself**: a call or publish that the device starts as part of the caller's trace (a call from the device to the phone inside a handler), or an export from the device that never passes the stamping end (direct MQTT to a collector).

Check option 0 against the real flows before choosing anything below. If it covers them, level 2 is closed.

## 2. The options, with bytes

For each: the bytes added for one traced call, what a v1 peer does, the effect on the 20-byte unit floor (spec 4.2: the smallest first fragment must hold control 1, channel and kind 1, seq 1, offset 1, total_len 1 to 3, the whole message header up to 7, and one payload byte: 13 to 15 bytes, so 20 is the floor with room for a byte of marker) and on `max_message` (256 in the starter's link.yaml, 1024 in the spec's default).

| | A: flag bit, prefix in the payload | B: new kinds 9 and 10, prefix in the payload | C: HELLO capability bit 2 | D: per-session table |
| --- | --- | --- | --- | --- |
| Marker | one DATA flag bit, set only in the first fragment of a REQUEST or PUBLISH | kind 9 (REQUEST with trace) and 10 (PUBLISH with trace); continuation fragments already repeat the kind nibble (spec 3.2, rule 5) | bit 2 of the capabilities byte (bits 3-2 are reserved: sent 0, ignored); a **switch**, not a marker | a flag bit or a kind as in A or B, and a new channel-0 opcode (4 to 15 reserved) that announces an index |
| Bytes for one traced call | +25 (the prefix is the first 25 bytes of the payload) | +25, the same | 0 | 1 to 2 (the index), plus once per trace about 19 to 20 (opcode, index, 16, 1) |
| A v1 peer that is sent it | the packet has a reserved bit: dropped silently (RESERVED_FLAG), no ACK, the sender retries and loses the session. **Unusable without C** | a final ACK 4 UNSUPPORTED, the session stays (spec 7.1, kinds 9 to 15). Safe, but each REQUEST wastes a round trip; with C there is none | ignores the bit; never sets it. A pair of new peers sets it in both HELLOs and traces; any other pair does not | as A or B, and an unknown opcode is answered UNSUPPORTED |
| Unit floor 20 | unchanged: the prefix is payload and fragments like it (3.2 rule 2 binds only the header); a REQUEST of 10 payload bytes at 20-byte units goes from 1 to 3 packets | the same | none | holds (14 to 17) |
| `max_message` | the prefix counts as payload: 256 gives 231 for the user; a sender that would exceed `max_message` sends the message without a trace; no new buffer, because the 25 bytes sit in the message buffers that exist | the same | none | none, as the index is in the header |
| State cost | 0 | 0 | 0 | a table of about 17 bytes an entry on each end, against 20 bytes of headroom in the state budget (spec 13: 492 of 512) |
| Needs a spec change | flag bit (section 3.2), C, the rule of 8.4 | two kinds (7.1), C, 8.4 | HELLO (3.4), 8.4 | all of A or B, an opcode (8.5), the table's lifetime |
| Carries the parent id | yes | yes | n/a | no: only the trace id; the parent is recovered from level 1 |

What a prefix does at other unit sizes: with 64-byte or larger units the 25 bytes usually need no extra packet (3 + 7 + 35 = 45), so the cost is 25 bytes of the unit and no more. Unsampled calls cost 0 bytes in A, B and D; the marker is absent.

**C is needed by A, B and D.** Without it the first bytes of a v1 peer's life with this feature are a lost session (A), a wasted round trip on every REQUEST (B), or an UNSUPPORTED answer (D). A SETUP TLV was considered for the negotiation and rejected: a SETUP with one codec is 17 bytes, a TLV adds 3, and a SETUP that does not fit one 20-byte packet needs two (this is why stream_window went into HELLO, spec 3.4). C would be written into the spec in the manner of stream_window: a v1 peer sends only what v1 defines (spec 8.4).

## 3. Recommendation

1. **Option 0 first.** If the trace has to reach the device and nothing more, no byte is spent.
2. **If the wire is needed: C with A or B, the prefix as payload, parent id included.** 25 bytes only on sampled calls; no state; no change to the unit floor; the sender drops the trace when the message would not fit (so no "unit of 64 or more" rule). The advisor named A; **B is my addition** and has the same bytes: it takes two of the seven free kinds (9 to 15) instead of a DATA flag bit, and it fits the rule that continuation fragments repeat the kind. Which marker is the user's choice, and it depends on item 1 of section 4.
3. **D last, probably never.** It needs the marker of A or B as well, plus an opcode and a table; it pays only for many REQUESTs in one trace, while typical traces have 1 to 3 device calls and an update has one; its table entry does not fit the state headroom; the map message (channel 0) and the REQUEST (channel 2) are not ordered (spec 2), so the REQUEST must wait for the map's final ACK, which adds a round trip and competes with PING for channel 0's one slot in flight; and it loses the parent id. My first lean, C with D, is withdrawn: the advisor's costs are right.

The biggest risk is spending one of two reserved capability bits and one of two (or one) reserved flag bits, or two kinds, for good, on a feature that option 0 may already cover.

## 4. Open for the user, and problems found in documents

1. **The spec disagrees about the free DATA flag bits.** Section 3.2 says bits 2 and 3 are reserved. Section 7.1 (around line 780) said "DATA flag bit 2, the last free flag, stays free", as if only one were free. Item 7 of "Bytes that streaming and security change" (section 17, around line 2040; an earlier version of this file said section 11) says bit 3 is no longer earmarked for security and is plainly reserved. The advisor's reading: 3.2 is the normative text, both bits are reserved, the 7.1 sentence is out of date because bit 3 was once earmarked for security; take bit 3 and correct the 7.1 sentence in the same change; editorial, blocks nothing. **Done on 2026-12-28:** spec.md 7.1 now says "DATA flag bits 2 and 3 stay reserved (section 3.2)"; no vector changed. The wire options are not approved (top of this file), so no flag bit is taken. Section 11 of the spec still lists "DATA and ACK flag bit 3 (free)" in its table of extension points; that cell is not corrected here.
2. **Trust and privacy.** The context is **not authenticated**: a peer can send any trace id; it is for correlating records, never for a decision (rate, access, priority). In an unprotected session the ids travel in the clear; in a protected one they are inside SEALED packets (spec 3.7) like all DATA. The 16-byte trace id is not a secret and not a key; nothing here is a security claim, and this proposal has had no cryptographic review (none was needed: no cryptography is added).
3. **Not carried:** tracestate and baggage (variable length, not worth the bytes at 20-byte units). Sampling is decided by the first end that has a trace and carried in the flags byte.
4. Whether level 2 is wanted at all, once option 0 has been checked against the real flows.
