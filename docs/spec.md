# Link v1 specification

Status: draft for implementation. Link is a small message link between a device and anything else. It is payload-blind (it never looks inside a payload) and transport-independent (BLE, serial, UDP, MQTT 5 and CAN in v1).

A person with this file alone can write a runtime. Where the file says MUST, MUST NOT or MAY, the words are normative. Every "drop" below says whether anything is sent. Names in CAPITALS are protocol constants. Examples are in section 16; a runtime MUST reproduce every byte of them. Sections 11 and 12, the size budget of section 13, the comparison and the cost in sections 10.8 and 10.9, the worked layout of section 10.10 and the digest construction of section 9.3 are informative: a runtime does not need them to conform. Two features are optional at compile time: streaming calls (section 7.7) and security (sections 3.7 and 10). A session that uses neither sends and accepts exactly the bytes of a build that has neither, and a build without a feature answers as section 17 lists.

## 1. Conventions

- Fixed-width integers are unsigned and little-endian: u8, u16, u32.
- Bits are numbered 7 (high) to 0 (low). A "nibble" is 4 bits; the high nibble is bits 7-4.
- A varint is unsigned LEB128: 7 bits per byte, low group first, high bit set on every byte but the last. A varint MUST be minimal (`80 00` is malformed). Each field below states its maximum length in bytes and its range. A cut-off, non-minimal, too long or out-of-range varint, or a packet cut off inside its fixed part, in the packet layout (offset, total_len, the ACK offset) makes the packet malformed (BAD_VARINT or TRUNCATED, section 3.5 step 5). The same errors in a field of a message header make the message MALFORMED (answered, section 5.4 step 5).
- Time is a u64 count of milliseconds from a monotonic clock that the caller supplies. A timer fires when now >= its deadline. The core never reads a clock. The time given to the core does not go back. A core that is given a time smaller than the last one takes it as the last one (nothing runs again): this clamp is defined behaviour of every core, and a caller may rely on it. Every entry point of the core (a received packet, a call of the application, a timer poll) first runs all timers whose deadline is <= now, then does its work. Due timers run in order of deadline, ties in the order of the table of section 6.5; a timer whose owner was cleared by an earlier one does not run.
- "Drop silently": discard the packet, send nothing, count the reason. "Answer S": if the message had ACKREQ, send a final ACK with status S (section 3.3); otherwise drop silently. A packet is dropped without an answer when it fails before the sequence rules of section 5 run. A refused message is counted (section 3.6).
- A "message" is what the layer above sends: a payload plus the message header of its kind. A "packet" is one unit that the core returns to the binding (before any CRC trailer or framing). A packet is *taken* at the moment the core returns it: at that moment its pending flag is cleared and, for a packet of an acknowledged message in flight, its retransmission timer is armed (section 6.4); in a protected session a DATA or ACK packet is sealed at that moment and gets its counter then (section 3.7). A binding asks the core for a packet only when it can send one, or keeps the unit until its stack accepts it; it never discards a unit it asked for, and the core is never asked for the same packet twice. "Taken" has this meaning everywhere in this specification.
- Defaults of every compile-time and run-time number are collected in section 13 and the timers in section 6.5.
- Security terms (sections 3.7 and 10). A side is *required* when its local mode is required (section 10.2). A *protected session* is a session of a required side. A side is *keyed* from the moment the handshake of section 10.3 has given it its two cipher keys (Noise "Split"). A DATA or ACK packet is *plain* when it is not inside a SEALED packet.

## 2. Layers and what each one promises

| Layer | Unit | Promises to the layer above | Does not promise |
|---|---|---|---|
| Transport (not part of Link) | transport unit | Sends and receives units. Six facts: mtu (largest unit in bytes, at least 20; at least 24 when the binding adds the CRC trailer, section 4.2), boundaries (a unit arrives whole or not at all), integrity (a corrupt unit is not delivered), ordered (never delivers a unit after one sent later), reliable (while connected every unit arrives), connected (has up and down events). Link reads the facts and turns on only what is missing. | Anything that a fact does not state. |
| Packet | packet | One packet in is the same packet out, or nothing. Exactly one packet per transport unit (after framing and CRC when the binding needs them). | Delivery; order; no duplicates. |
| Session | HELLO, SETUP | Both peers are alive, speak a common version, know each other's sizes, and know each other's nonces (they make the CRC prefix of section 4.3; not a secret). A restarted peer is detected by the HELLO exchange (section 8.2). States CLOSED, HELLO, ESTABLISHED, OPEN. A protected session adds proof that the peer holds a pre-shared key, and confidentiality, integrity and replay protection for every DATA and ACK packet (sections 3.7 and 10). | Authentication and confidentiality in a session that is not protected. |
| Message | message | A payload of up to the peer's max_message bytes arrives whole on a channel, fragmented if it does not fit one packet. Best effort: zero or one time; stale and duplicate copies within the window of 16 are dropped; a copy 16 or more behind is accepted again (section 5.2). Acknowledged: at most once per session and in order per channel; exactly once if the sender sees final ACK OK. | Order between channels; order between the two sequence spaces of one channel. |
| Call | PUBLISH, REQUEST, REPLY, CANCEL (with streaming also ITEM, END, RITEM, GRANT, RGRANT) | Publish on a topic id. Request with one reply, matched by a call id, with a mandatory deadline, cancel and a status code. A handler runs at most once per request. With streaming a request and a reply may each be a stream of items, in order and under credit (section 7.7). | That a handler ran, when no reply arrived (section 7.6). |

## 3. The packet

### 3.1 Control byte

Every packet starts with one control byte.

| Bits | Name | Values |
|---|---|---|
| 7-6 | format | 0 in this specification. A packet with another format is dropped silently (reason BAD_FORMAT). |
| 5-4 | type | 0 HELLO, 1 DATA, 2 ACK, 3 SEALED (section 3.7; an off side, a build without security included, drops it silently, BAD_TYPE: section 10.2). |
| 3-0 | flags | Defined per type below. A reserved flag bit sent as 1 makes a DATA, ACK or SEALED packet malformed: dropped silently (RESERVED_FLAG). Senders MUST send reserved bits as 0. HELLO is the exception (section 3.4). |

There is no length field: a packet ends where the transport unit, or the stream frame after COBS and CRC removal, ends. There is no checksum inside a plain packet: the CRC is a trailer added by the binding only where the transport needs it (section 4.3). A SEALED packet carries a 16-byte authentication tag instead (section 3.7). The format field is the packet format, not the protocol version. HELLO is always format 0 in every future version; versions 1 to 15 are agreed inside HELLO. A later packet format may be used only after a HELLO has agreed a version that defines it.

### 3.2 DATA (type 1)

Flags: bit 0 FRAG, bit 1 ACKREQ, bits 2 and 3 reserved. Control byte = `10` | flags: `10` best effort whole, `12` acknowledged whole, `11` best-effort fragment, `13` acknowledged fragment. In a protected session a DATA packet travels inside a SEALED packet (section 3.7); the table below describes the packet inside.

| Offset | Field | Width | Range, meaning, when present |
|---|---|---|---|
| 0 | control | 1 | as above |
| 1 | channel, kind | 1 | channel in bits 7-4 (0..15); kind in bits 3-0 (sections 7.1 and 8.5) |
| 2 | seq | 1 | 0..255; which sequence space depends on ACKREQ (section 5.2) |
| 3 | offset | varint, 1..3 | only if FRAG. 0..65534: offset of this fragment's data in the payload. Varint and truncation errors: section 3.5 step 5. |
| next | total_len | varint, 1..3 | only if FRAG and offset = 0. 1..65535: payload length of the whole message. Varint and truncation errors: section 3.5 step 5. |
| next | message header | per kind | only if not FRAG, or offset = 0 (section 7.1). Absent on channel 0. |
| rest | payload bytes | 0.. | whole payload when not FRAG; payload[offset .. offset+len) when FRAG |

Rules:

1. The fixed part of a DATA packet is 3 bytes (control, channel and kind, seq). A packet that is cut off in it, or inside a varint of the packet layout, is TRUNCATED (section 3.5 step 5).
2. Offsets and total_len count payload bytes only. The message header travels once, in the first fragment, and MUST be entirely inside it. A first fragment too short for its header is a message-level error (MALFORMED, section 5.4).
3. A fragment MUST carry at least 1 payload byte. The checks of a first fragment (the header, then the payload against total_len) are section 5.4 steps 5 and 6; those of a continuation fragment are section 3.5 step 5 (no payload byte) and section 6.2 (offset + len <= total_len).
4. A whole message may carry 0 payload bytes. A fragmented one carries at least 1.
5. In a continuation fragment the sender MUST repeat the kind nibble of the first fragment; the receiver ignores it.
6. A sender fragments only when the message does not fit one packet (3 + header + payload > packet size). A receiver accepts any valid fragmentation. A FRAG packet that is complete in itself is handled by section 6.2.

Overhead of each packet kind on BLE (no framing, no CRC): section 16, X6. A SEALED packet adds 21 bytes (section 3.7).

### 3.3 ACK (type 2)

Flags: bit 0 PROGRESS; bits 1-3 reserved (a set bit: dropped silently, RESERVED_FLAG). ACKs exist only for ACKREQ messages. In a protected session an ACK travels inside a SEALED packet, except the ACKs (progress and final) of a SECURE message (section 3.7). An ACK says nothing about direction: it acknowledges a message that this side sent. An ACK is TRUNCATED when it ends before its 3 fixed bytes (section 3.5 step 5). Bytes after the defined end of a final ACK (3 bytes) or of a progress ACK (after its varint) are ignored.

| Offset | Field | Width | Meaning |
|---|---|---|---|
| 0 | control | 1 | `20` final ACK, `21` progress ACK |
| 1 | channel, status | 1 | channel in bits 7-4; status in bits 3-0, MUST be 0 in a progress ACK (otherwise RESERVED_FLAG) |
| 2 | seq | 1 | seq of the acknowledged message (ACKREQ space) |
| 3 | offset | varint, 1..3 | only if PROGRESS. 1..65534: payload bytes received in order so far. Varint and truncation errors (0 is out of range): section 3.5 step 5 |

Final status:

| Status | Name | Meaning |
|---|---|---|
| 0 | OK | delivered |
| 1 | BUSY | no slot (also for a continuation fragment whose slot is gone, section 6.2), no call entry, or the application refused it now. The sender sends it again by section 6.6. |
| 2 | TOO_LARGE | payload (or total_len) above the receiver's max_message, or above 64 on channel 0 |
| 3 | UNKNOWN_ID | id outside 32..31+m (m is the agreed count) or retired (section 9.3); also a SECURE message whose key_id has no key (section 10.3) |
| 4 | UNSUPPORTED | unknown kind or control opcode (a stream kind of section 7.1 or SECURE in a build without that feature too), channel the receiver does not have, unknown critical TLV, a second SETUP in the session, a second or unexpected SECURE message, an unknown suite, or a feature of a later version |
| 5 | NOT_OPEN | application channel before the receiver is receive-ready (it has not yet processed the sender's SETUP with status OK, section 5.4). NOT_OPEN is final: the sender does not send the message again. Exception: a continuation fragment (offset > 0) is never answered NOT_OPEN; with no slot it gets BUSY (section 5.4) |
| 6 | NO_HANDLER | known id, nobody registered |
| 7 | MALFORMED | bad message header; also a SECURE message of the wrong length |
| 8 | AUTH | the Noise read of a SECURE message failed: a wrong pre-shared key, or an altered handshake message or HELLO field (section 10.3). It is the answer to a SECURE message only, never to a message that has a completion: the sender of a SECURE message maps it by section 8.6, and a sender that receives a final ACK 8 for any other message treats it like the reserved statuses 9..15 (section 7.5) |
| 9-15 | reserved | never sent; a final ACK that carries 9..15 is a valid packet (only a progress ACK checks the status nibble); a sender treats a received 9..15, and a received 8 for a message that is not SECURE, as a permanent failure (section 7.5) |

Every final status, BUSY included, consumes the sequence number (section 5.2). The one exception is an unknown channel, which has no state (section 5.1).

### 3.4 HELLO (type 0)

Flags: bit 0 E ("I have seen my own nonce echoed"); bits 3-1 are sent as 0 and IGNORED on receipt. A v1 HELLO is 18 bytes. A HELLO of 18 or more bytes is accepted, subject to the size check of section 3.5 step 4, and the bytes after the 18th are ignored; a shorter one is dropped silently (TRUNCATED). "At most 20 bytes" is a promise about what later versions send (they extend SETUP, not HELLO), not a limit that a receiver checks. HELLO is never acknowledged and has no seq.

| Offset | Field | Width | Range |
|---|---|---|---|
| 0 | control | 1 | bits 7-4: format 0, type 0; bit 0: E; bits 3-1 ignored. A sender sends `00` or `01` |
| 1 | versions | 1 | highest link version in bits 7-4, lowest in bits 3-0; v1 only = `11`. Valid when 1 <= lowest <= highest. |
| 2 | my_nonce | u32 | never 0 |
| 6 | echo_nonce | u32 | the peer nonce last seen, or 0 |
| 10 | max_packet | u16 | >= 20: largest packet (without CRC trailer or framing) this side can receive; a configuration value, not necessarily equal to the size this side sends (section 4.2) |
| 12 | max_message | u16 | >= 1: largest payload this side reassembles |
| 14 | frag_window | u8 | >= 1: fragments the peer may have outstanding beyond the last acknowledged offset of one message |
| 15 | capabilities | u8 | bit 0 RELIABLE: this side's transport is reliable and ordered while connected; it is set when the transport facts reliable AND ordered are both true, and a transport that is reliable but not ordered does not set it. Bit 1 SECURE: this side is required (section 10.2); a hint for diagnostics that never decides anything. Bits 3-2 reserved, sent as 0, ignored. Bits 7-4 stream_window W, 0..15: 0 means this side has no streaming; 1..15 is the number of items of one stream that this side accepts beyond those its application has consumed (the credit rules are in section 7.7). A side with neither feature sends `00` or `01`. |
| 16 | names_count | u16 | 0..12256: number of entries in this side's name table (section 9.3) |

A HELLO with any field outside these ranges is dropped silently (BAD_HELLO). The defaults of max_message, frag_window and stream_window are in section 13.

Every HELLO that a side sends with one nonce MUST carry the same bytes 1 and 10 to 17 (versions, max_packet, max_message, frag_window, capabilities, names_count): only the E flag and echo_nonce change between them. A side that needs another value starts a new attempt with a new nonce (section 8.1). A protected session binds these bytes into its handshake (section 10.3).

stream_window is part of the configuration given when the link is created (section 13): a run-time value from 0 to the compile-time maximum of the build (at most 15; 0 in a build without streaming); a larger value is an invalid argument. It is the value of every HELLO of the link, since one nonce keeps its bytes (above). A runtime MAY offer a call that changes it later; a new value then applies from the next nonce, and the HELLOs of the current nonce keep the old one. stream_window is frozen with the other peer sizes at ESTABLISHED (section 8.1). Streaming is usable in a session when both sides sent W >= 1. Otherwise a local send of an ITEM, an END or an RITEM is refused locally with UNSUPPORTED and nothing is sent (sections 6.7 and 7.7), and a build without streaming (W = 0) answers a stream kind that arrives anyway UNSUPPORTED (section 5.4 step 4). W adds no byte: HELLO stays 18 bytes. A SETUP TLV for the window was rejected: it adds 3 bytes to SETUP, which then no longer fits one 20-byte packet, and 15 items are enough because each item may be as large as max_message.

### 3.5 What a receiver does with a packet, in order

1. Deframe: the binding removes the framing. A unit of zero length, an empty frame, or a frame that decodes to zero bytes (the frame `01`) is an empty unit: drop silently (EMPTY_FRAME); a bad frame: COBS, FRAME_TOO_LONG (section 4.4).
2. Read the control byte: the format is checked first: a wrong format is dropped silently (BAD_FORMAT) whatever the type bits are; then a wrong type (BAD_TYPE; type 3 is a wrong type at an off side, a build without security included, in every state: section 10.2). This comes before the CRC, so no prefix is needed for such a packet.
3. CRC, when the binding has it (section 4.3): a unit shorter than 5 bytes is dropped (CRC) in every state, before the state is looked at; a failed comparison: drop silently (CRC). The trailer is stripped in every state; only the comparison is skipped, for a DATA, ACK or SEALED packet in state CLOSED or HELLO (no nonce pair is agreed). The CRC of a SEALED packet covers the whole packet, counter, ciphertext and tag (section 4.3).
4. A packet of any type, a HELLO too, longer than own max_packet (after framing and CRC removal; every binding): drop silently (OVERSIZE).
5. Parse by type. A DATA or ACK packet is checked in this order, and the first failure decides: (1) a reserved flag bit of the control byte set: RESERVED_FLAG; (2) the fixed part is not all there: TRUNCATED; (3) a progress ACK with a status nibble other than 0: RESERVED_FLAG; (4) each packet-level varint in turn: TRUNCATED if the packet ends inside it before its maximum length (a FRAG packet with no offset byte, a first fragment that ends before its first total_len byte, and a progress ACK with no offset included), BAD_VARINT if it is not minimal, reaches its maximum length with the continuation bit still set (also when the packet ends there), or is out of range; (5) BAD_FRAGMENT for a continuation fragment (offset > 0) with no payload byte: this is the only payload check of this step; the other BAD_FRAGMENT drops come later (a first fragment longer than total_len: section 5.4 step 6, after the header checks of step 5; a continuation past total_len: section 6.2). A HELLO: TRUNCATED, BAD_HELLO as in section 3.4. These drops, and the BAD_FRAGMENT drop of section 5.4 step 6, never touch sequence state. A packet that fails here is never answered and never causes a stray HELLO, in any state. A SEALED packet is not parsed by this list: step 5 only checks its control byte for a reserved flag bit (RESERVED_FLAG), and its other checks follow step 6 in the order of section 3.7. The packet inside a SEALED packet is parsed by this list, from step 5 on, after it was opened.
6. HELLO: section 8. DATA, ACK and SEALED (at a required side; an off side dropped it at step 2) in state CLOSED: drop silently (NOT_ESTABLISHED); nothing is sent. In state HELLO: drop silently (NOT_ESTABLISHED) and send a HELLO (section 8.2).
7. ACK: section 6.3. DATA: sections 5.1 to 5.4 and 6.2. SEALED: section 3.7, which ends by running steps 5 to 7 on the packet inside. At a required side a plain DATA or ACK packet in state ESTABLISHED or OPEN first meets the PLAIN rule of section 3.7 (drop silently, nothing is sent), before section 5.1 and section 6.3 look at it.

### 3.6 Drop reasons (counted; used by test vectors)

The 20 drop reasons of every build, and 4 more in a build with security (24). A drop is counted under its reason:

- BAD_FORMAT, BAD_TYPE, RESERVED_FLAG.
- TRUNCATED and BAD_VARINT: errors of the packet layout; the boundary and the order are in section 3.5 step 5.
- BAD_FRAGMENT: a fragment that breaks a length rule; the three cases are a continuation with no payload byte (section 3.5 step 5), a first fragment longer than total_len (section 5.4 step 6) and a continuation past total_len (section 6.2).
- BAD_HELLO (also a HELLO that carries my own nonce).
- CRC, COBS, FRAME_TOO_LONG, EMPTY_FRAME.
- OVERSIZE (a packet longer than own max_packet, section 3.5 step 4).
- NOT_ESTABLISHED.
- STALE_SEQ (duplicate or old, section 5).
- GAP (a fragment at an offset above next_offset, section 6.2).
- NO_SLOT (a best-effort continuation fragment with no matching slot).
- NO_CHANNEL (DATA or ACK for a channel this side does not have).
- UNSOLICITED_ACK (an ACK that matches nothing in flight, or a progress ACK when both sides are RELIABLE).
- BAD_ACK (progress offset beyond what was sent, or at or above total_len).
- PROTOCOL (ACKREQ missing on a kind that needs it: REQUEST, REPLY and CANCEL, and at a side whose own stream_window is 1 or more also ITEM, END, RITEM, GRANT and RGRANT; at a side with stream_window 0 the kinds 4 to 8 are unknown kinds and are never PROTOCOL; or wrong on a channel 0 opcode, or a best-effort fragment on channel 0, section 5.4 step 2).
- In a build with security, four more, all from section 3.7; an off side of such a build counts none of them (section 10.2): PLAIN (a plain DATA or ACK packet that a required side does not process), NO_KEYS (a SEALED packet received by a required side that is not keyed), REPLAY (a SEALED packet whose counter was seen or is below the replay window) and AUTH (a SEALED packet whose tag failed).

The other counters:

- Every refused message, acknowledged or best effort, is counted whether or not an ACK is sent, under the name of the status it is answered with, or would be: REFUSED_NOT_OPEN, REFUSED_UNKNOWN_ID, REFUSED_UNSUPPORTED, REFUSED_NO_HANDLER, REFUSED_MALFORMED, REFUSED_TOO_LARGE, REFUSED_BUSY. A d = 255 copy (section 5.2) and the answer for an absent channel (section 5.1) move no REFUSED counter. A SECURE message answered AUTH (section 10.3) is counted in AUTH, which is also the name of the drop reason: the status and the reason share one counter.
- A runtime keeps one counter per name. Counters are local and never sent.
- HANDLER_BAD_RESULT is kept with them but is not a drop reason: a handler result that Link could not use (section 7.3, which also counts the message in REFUSED_MALFORMED).
- PACKETS_IN: units handed to section 3.5 after deframing, dropped ones included (a SEALED packet counts once; the packet inside is not counted again); a stream frame that fails COBS or is too long (FRAME_TOO_LONG) is not handed over and is not counted, and neither is an empty frame or an empty unit.
- PACKETS_OUT: packets taken, retransmissions included (a SEALED packet counts once).
- RETRANSMITS: packets taken again after a retransmission timer expired (section 6.4); a resend after BUSY is a new message and is not counted.
- SESSIONS_OPENED: entries into OPEN.
- SESSIONS_LOST: the session losses of section 8.7, LOCAL_CLOSE included.
- WOULD_BLOCK: local send calls that returned WOULD_BLOCK.
- CALLS_EXPIRED: caller calls completed with DEADLINE_EXCEEDED, and served calls freed at their deadline; an expiry that does nothing, in Replied, in REPLYING or in Cancelling (the application already cancelled the call), is not counted.

With the 20 drop reasons, the 7 REFUSED counters and HANDLER_BAD_RESULT that makes the 35 counters of section 13; a build with security has the 4 reasons above as well: 39 counters.

### 3.7 SEALED (type 3)

A SEALED packet carries one DATA or ACK packet, the *inner packet*, of a protected session. It exists only in a build with security (section 10). An off side, a build without security included, drops type 3 as BAD_TYPE at step 2 of section 3.5 and never looks at it again (section 10.2); everything below is about a required side.

| Offset | Field | Width | Meaning |
|---|---|---|---|
| 0 | control | 1 | `30`: format 0, type 3, flags 0. A flag bit set: RESERVED_FLAG |
| 1 | counter | u32 | the number of this packet in its direction, from 0 after the handshake; it is the Noise nonce n of the ciphertext |
| 5 | ciphertext | 3.. | the inner packet, encrypted with ChaCha20-Poly1305 |
| last 16 | tag | 16 | the authentication tag of the ciphertext |

A SEALED packet is the inner packet plus 21 bytes, so at least 24 bytes (the smallest inner packet is a final ACK of 3).

**Inner packet.** A whole DATA or ACK packet exactly as sections 3.2 and 3.3 define it, with no CRC trailer and no framing. A HELLO is never sealed, and a SEALED packet is never inside another one (BAD_TYPE).

**Keys and nonce.** Each direction has its own key: the first key of Split for the initiator's packets, the second for the responder's (section 10.3). The 96-bit nonce is 4 zero bytes, then the counter as a 64-bit little-endian number: `00 00 00 00 c0 c1 c2 c3 00 00 00 00`, where c0 to c3 are the counter bytes as sent (Noise section 12.3). The associated data is empty (zero length, as Noise section 5 requires for transport messages). The counter travels with each packet, as Noise section 11.4 provides for transports that lose or reorder packets, so one format serves every binding; the alternatives are in section 10.8.

**Which packets are plain.** A keyed side seals every DATA and ACK packet it sends, except the packets of the handshake: a SECURE message (channel 0, kind 3) and the ACKs (progress and final) of a SECURE message. A side that is not keyed sends only HELLO, SECURE messages and ACKs of channel 0 (section 10.3). A side with secure_refused is not keyed for the rest of the session, also when it held keys before (section 8.6). The receiver of channel 0 notes, together with last_status (section 5.2), whether the message it finished last was a SECURE message that arrived plain and was answered by the rules of section 10.3 (with OK, with a refusal, or with UNSUPPORTED for one that is not expected); a final ACK built from that state (a repeated one, d = 255, included) is plain when the note is set and sealed otherwise. So the UNSUPPORTED answer of a keyed side to a SECURE message that arrived sealed is sealed. A progress ACK of channel 0 is plain when the channel 0 slot holds a SECURE message (its first fragment gave the kind) and sealed otherwise.

**Sender.** The counter is given when the packet is taken (section 1). The two directions count apart, from 0, one step for each SEALED packet taken. A packet that is taken again (a retransmission, a repeated final ACK) is sealed again with a new counter: the inner bytes repeat, the outer bytes do not. Counters 0 to FFFFFFFE are used and FFFFFFFF never. When a packet would need FFFFFFFF, the session is lost instead (cause SECURITY, section 8.7) and no packet is taken for it; the next session runs a new handshake. The loss happens inside the call that would have taken the packet: that call returns no packet, and the HELLO of the new attempt is returned by the next call.

**Receiver.** After steps 1 to 4 of section 3.5 (type, CRC, and OVERSIZE against own max_packet, all on the outer packet) the checks run in this order, and the first failure decides:

1. A flag bit is set: RESERVED_FLAG.
2. State CLOSED: NOT_ESTABLISHED. State HELLO: NOT_ESTABLISHED and send a HELLO (section 3.5 step 6).
3. This side is not keyed (the handshake is not done, or secure_refused is set, section 8.6): NO_KEYS.
4. Shorter than 24 bytes: TRUNCATED.
5. The replay check below fails: REPLAY.
6. The tag does not verify: AUTH.
7. The counter is marked as seen. The replay state changes here and never before the tag was verified.
8. The inner packet is not of format 0 and type DATA or ACK: BAD_TYPE.
9. The inner packet is processed as if it had arrived plain, from section 3.5 step 5 on.

Apart from the HELLO of check 2, none of these drops is answered, and none touches sequence state. A packet that passed check 7 has used its counter, even when a later rule drops its inner packet.

**Replay window** (RFC 4303 section 3.4.3, RFC 6479). The receiver keeps the highest counter accepted, hi, and a 64-bit map in which bit k (0..63) says that counter hi - 1 - k was accepted. A counter c is accepted when nothing was accepted yet, or c > hi, or hi - 64 <= c < hi and its bit is clear. Every other counter is REPLAY: c = hi, c below hi - 64, or a marked bit. Marking: when c > hi, the bits move up by c - hi, the bit of the old hi is set, bits that leave the map are lost, and hi = c; otherwise the bit of c is set. The window is cleared at session loss.

**Plain packets at a required side.** A required side never processes a plain SETUP, application message, PING or CLOSE. In state ESTABLISHED or OPEN it applies the PLAIN rule before sections 5.1 and 6.3:

| Side | A plain packet is processed when | Every other plain DATA or ACK packet |
|---|---|---|
| not keyed | it is DATA on channel 0 with kind 3 (a SECURE message), or an ACK on channel 0 | dropped silently (PLAIN) |
| keyed | it is DATA on channel 0, kind 3, with ACKREQ and d = 255 (section 5.2) for a SECURE message of the peer that was already processed (it gets the plain final ACK again), or an ACK (progress or final) that matches this side's own SECURE message still in flight | dropped silently (PLAIN), a CLOSE included; nothing is sent |

A side with secure_refused is not keyed (section 8.6): it applies the first row, so a plain SECURE message or ACK of channel 0 is processed (a SECURE message is answered UNSUPPORTED and not processed, section 10.3) and a SEALED packet is dropped NO_KEYS, like any other packet of a side that holds no keys.

The ACKs of a SECURE message, progress and final, are always plain, so a peer without the key can forge one. A forged OK stops the repeats of a SECURE message that may not have arrived, and the handshake then ends by setup_timeout (section 8.6). A forged refusal status is taken as a refusal (section 8.6): SECURITY_REFUSED at once, and the session stays ESTABLISHED until the application closes it or setup_timeout loses it, after which the side starts again at HELLO with a new nonce. A forged or damaged SECURE message 1 is answered AUTH and has the same effect as a forged refusal status. So a forged packet costs one attempt (at most one setup_timeout). All of these only deny service, as a forged HELLO does (section 10.5); none gives a plain session or a key. An off side, and a build without security, process plain packets as this specification says everywhere else (section 10.2).

**Sizes.** Own max_packet and the unit are sizes of the outer packet. The packet size of a message (section 4.2) is min(local usable size, peer max_packet) minus 21 in a protected session, for every message that travels sealed. The CRC trailer and the stream frame of a binding go around the SEALED packet unchanged (sections 4.3 and 4.4).

## 4. Transports

### 4.1 The contract

A transport binding offers: send one unit, receive one unit (or, for a stream, bytes), the six facts of section 2, and events up and down. Both ends of one binding are configured alike for framing and CRC: it is a property of the binding, not negotiated. For a stream binding the mtu is configured (at least 20, no default; the examples use 244) and counts packet bytes only. A binding that sets RELIABLE MUST NOT lose a unit it took: it passes units to its stack in order and repeats a unit that the stack refused instead of skipping it (section 1 defines "taken"). On the receiving side it MUST NOT drop silently a unit that it received and cannot hand to Link, for example because its hand-over queue is full: it reports transport down instead (section 8.7, TRANSPORT_DOWN). A binding that cannot do this MUST NOT set RELIABLE; progress ACKs and the fragment window then protect the transfer.

### 4.2 What Link turns on

| Missing fact | Link adds |
|---|---|
| boundaries false | Stream frame: COBS(packet, then CRC when the binding has it), then one `00` (section 4.4). |
| integrity false, or ordered false | CRC trailer of 4 bytes (section 4.3). A transport with ordered false MUST use it. |
| reliable false (either side's HELLO has RELIABLE = 0) | Progress ACKs, the fragment window and the shorter ack timeout (section 6). When both sides set RELIABLE, none of them is used. |
| connected | Nothing on the wire. "Up" is when the application starts the link; "down" is when the application reports it. Retries exhausted is not "down": it is a session lost (section 8.7). |
| nothing missing: a required side (a local mode, not a fact) | A SEALED packet of 21 bytes around every DATA and ACK packet but those of the handshake (section 3.7). The CRC trailer and the stream frame go around it unchanged. |

Sizes:

- Usable packet size of the local side = unit size minus 4 when the CRC trailer is on (datagram bindings), otherwise the unit size; for a stream binding the configured mtu. A binding with the CRC trailer needs units of at least 24 bytes (usable packet at least 20; a stream binding's configured mtu already counts packet bytes only). A required side needs a usable size of at least 41, so units of at least 45 with the CRC trailer (section 10.3). A unit is at most 65535 bytes, so a packet is at most 65535 bytes (65531 when the binding adds the CRC trailer).
- Own max_packet (HELLO, section 3.4) is a configuration value of at least 20, independent of the current send size.
- Packet size for sending a message = min(local usable size, peer max_packet), read when the first packet of that message is made and kept for that message including all retransmissions. In a protected session the packet size of a message that travels sealed is that minimum minus 21 (section 3.7), which is at least 20 because a required side does not start below 41; a SECURE message is plain and uses the minimum itself. A unit size that grows is used by messages started afterwards.
- If the usable packet size becomes smaller than the packet size of a message that uses the old size (next item), that message can no longer be sent: the session is lost with the cause MTU (section 8.7), and the next session uses the new size. The comparison uses the packet size kept for that message (not the length of its packets). In a protected session both sides of the comparison are taken minus 21, and a usable size below 41 loses the session with the cause MTU even when no message uses the old size, because no packet can be made. The loss takes effect when the new unit size is reported. A binding whose unit can shrink should state its smallest unit at the start.
- For this rule a message counts as using the old size when a packet of it has been made and it has not ended: an acknowledged message until its final ACK or its failure, whole or fragmented; a best-effort message until its last packet is taken. A message waiting for a resend after BUSY (section 6.6) does not count, although it holds its channel's in-flight position (section 6.7): its resend is a new message and uses the new size. A message that was accepted but of which no packet has been made does not count either.
- Overhead: a SEALED packet is 21 bytes (inside the CRC trailer and the frame); the CRC trailer is 4 bytes; the stream frame is 1 COBS code byte plus the 1-byte delimiter (1 + 1) for content up to 254 bytes, and one more code byte for each further 254. One more `00` byte is added in front of the frame in the two cases of section 4.4.

### 4.3 The CRC trailer

| Parameter | Value |
|---|---|
| Algorithm | CRC-32/ISO-HDLC (the CRC of zlib, Ethernet, PNG) |
| width | 32 |
| poly | 0x04C11DB7 |
| init | 0xFFFFFFFF |
| refin, refout | true, true |
| xorout | 0xFFFFFFFF |
| check | CRC of the 9 ASCII bytes `31 32 33 34 35 36 37 38 39` = 0xCBF43926 |
| Input | an 8-byte prefix, then the packet bytes (of a SEALED packet: the bytes as sent, counter, ciphertext and tag). The prefix is never sent |
| Prefix of DATA, ACK and SEALED | the sender's nonce, then the receiver's nonce, each u32 little-endian. The side that builds the packet uses my_nonce then peer_nonce; the side that checks it uses peer_nonce then my_nonce (section 8.1) |
| Prefix of HELLO | 8 zero bytes |
| Trailer | 4 bytes after the packet: the CRC as u32 little-endian |

The receiver strips the last 4 bytes, reads the type from the control byte of the rest (after the format and type checks of section 3.5), picks the prefix (HELLO: zero; DATA, ACK and SEALED in ESTABLISHED or OPEN: peer_nonce then my_nonce), recomputes and compares. The drops (a unit shorter than 5 bytes, a mismatch, a DATA, ACK or SEALED packet in CLOSED or HELLO, where no nonce pair is agreed) are section 3.5 steps 3 and 6.

The ordered pair (sender nonce, receiver nonce) is new whenever either nonce is new, so a packet of an earlier session is checked against another prefix. A packet reflected to its own sender is too: the two nonces are swapped and are never equal (section 8.2 step 1). Different prefixes do not guarantee different CRCs. If only one of the two nonces differs, the CRC of the same packet always differs (the difference is a burst of at most 32 bits, which CRC-32 always detects). If both differ, each difference of one nonce has exactly one difference of the other that gives the same CRC, for every packet: about 2^-32 for random nonces. A side that repeats its own nonce leaves only the other side's nonce to make the pair new; if both repeat, old packets pass (section 8.1). This detects accidents only; an attacker can compute it (section 10). In a protected session the CRC is checked first and spares the cost of opening a damaged SEALED packet; whether a packet is genuine is decided by its tag (section 3.7), never by the CRC.

### 4.4 COBS framing for streams

Frame on the wire = COBS(content) followed by one `00` delimiter. Content = packet, then the CRC trailer when the binding has one. A SEALED packet is a packet here: it is framed whole and counts against own max_packet. A sender MUST put one extra `00` byte in front of a frame, in the same unit, in two cases: the first frame after the transport comes up, and a frame that is taken 100 ms or more after the previous frame was taken. Such a unit is `00`, COBS(content), `00`. A receiver counts and ignores the resulting empty frame (EMPTY_FRAME); it MAY discard a partial buffer after an idle gap of at least 100 ms.

Encoder (canonical; vectors depend on it). Let d be the content, n its length. Write blocks; each block is one code byte followed by data bytes. Start at i = 0 and repeat: take the longest run of non-zero bytes from i, at most 254 bytes; write code = run length + 1, then the run. Then: if the run had 254 bytes, set i to the end of the run and stop when i = n (no extra block; a zero that follows starts the next block); else if a zero byte follows the run, consume it, and continue even when it was the last byte of d (this writes a final block with code `01`); else stop. The encoded length is n + ceil(n/254) at most for n >= 1, and 1 for n = 0; it contains no `00`.

Decoder. Read a code c; c = 0 is an error (COBS). If fewer than c - 1 bytes remain: error (COBS). Copy c - 1 bytes. If c < 255 and bytes remain, output one `00`. Repeat to the end. A `00` byte anywhere in the input of the decode function is an error (COBS): as a code byte, and as a data byte inside a block; in a stream it cannot occur, because `00` is the delimiter. The empty input decodes to the empty content, without error (a zero-length unit is EMPTY_FRAME by section 3.5 step 1, so a receiver never decodes one). A decoder accepts any input these rules accept, including non-canonical ones.

Receiver of a byte stream: keep a buffer of at most Fmax bytes, where Fmax = n + ceil(n/254) and n = own max_packet (+ 4 with CRC). Fmax counts code bytes, not the delimiter. Example: max_packet 244 with CRC: n = 248, Fmax = 248 + 1 = 249. On a byte other than `00`: if the buffer already holds Fmax bytes, set an overflow flag (that byte and the following ones are discarded until the next `00`); otherwise append it. A frame of exactly Fmax bytes is legal. On `00`: an empty buffer without overflow is an empty frame (drop silently, EMPTY_FRAME); overflow: drop silently (FRAME_TOO_LONG); otherwise COBS-decode (error: drop silently, COBS); a frame that decodes to zero bytes (the frame `01`) is an empty unit (drop silently, EMPTY_FRAME); otherwise hand the decoded unit to section 3.5. Then clear buffer and flag. This resynchronises at the next `00` after garbage, a lost delimiter or a cut frame; a merged frame passes COBS and the CRC only with probability about 2^-32. A non-canonical frame may decode to more than n bytes (this needs n of 255 or more; below that the buffer of Fmax bytes cannot hold such a frame): section 3.5 step 4 drops it (OVERSIZE).

Test vectors for the encoder (without delimiter):

| Input (hex) | Encoded (hex, no delimiter) |
|---|---|
| `00` | `01 01` |
| `00 00` | `01 01 01` |
| `00 11 00` | `01 02 11 01` |
| `11 22 00 33` | `03 11 22 02 33` |
| `11 22 33 44` | `05 11 22 33 44` |
| `11 00 00 00` | `02 11 01 01 01` |
| `01 02 03 04 05 06 ... FC FD FE (254 bytes)` | `FF 01 02 03 04 05 ... FC FD FE (255 bytes)` |
| `01 02 03 04 05 06 ... FD FE FF (255 bytes)` | `FF 01 02 03 04 05 ... FE 02 FF (257 bytes)` |

### 4.5 Bindings

| Binding | boundaries | integrity | ordered | reliable | Link adds | Notes |
|---|---|---|---|---|---|---|
| BLE GATT | yes | yes | yes | yes where the stack reports the completion of a write, no where it does not (iOS) | nothing; where reliable is no: progress ACKs | mtu = min(ATT_MTU - 3, what the stack allows), at least 20 (section 4.6) |
| Serial (UART, USB CDC) | no | no | yes | no | frame + CRC, progress ACKs | mtu configured |
| UDP | yes | no (weak checksum) | no | no | CRC, progress ACKs | unit 24..1400 bytes, so packet 20..1396 (45 or more for a required side); one packet per datagram |
| Test pair and bad link | configurable | configurable | configurable | configurable | as the facts say | the bad link runs with CRC on |
| TCP (later) | no | yes | yes | yes | frame without CRC | |
| MQTT 5 | yes | yes | yes | no | progress ACKs | two topics per device, one unit per PUBLISH, QoS 1; the broker can discard a unit that it took, so not reliable (section 4.7) |
| CAN, classic and FD | yes | no (a frame CRC is not a unit CRC) | yes | no | CRC trailer, progress ACKs | ISO-TP in Link's own engine, one unit per ISO-TP message; unit 24..65535, default 244; a frame holds 8 bytes (FD: 64), below the 20-byte minimum, so there is no unit per frame (section 4.8) |

For a binding that is reliable only while connected, RELIABLE in HELLO means "while connected"; a disconnect is a transport-down event.

### 4.6 BLE GATT binding (normative)

| Item | Value |
|---|---|
| Service | E4112112-D52A-4AB3-9147-E635778DED59 |
| Characteristic "to device" | F3925508-CCE0-4D66-94C5-053AB5B0AA8B, property Write Without Response. The central writes exactly one packet per write. |
| Characteristic "from device" | 491670C2-B484-46EC-A10E-B152F4391578, property Notify. The peripheral sends exactly one packet per notification. |
| Roles | the central (phone) writes and subscribes; the peripheral (device) is the other end of the link. |
| Discovery | The peripheral advertises the 128-bit service UUID above in its advertising data or in its scan response. A central scans for that UUID, connects to the device it finds, discovers the service and the two characteristics, and subscribes. |
| Transport up | the central has enabled notifications on "from device" and the stack has reported that the subscription succeeded. A binding for a required side SHOULD also wait until the unit size is known (the ATT MTU exchange has ended, with success or not) before it reports transport up, because section 10.3 reads the size once, at ESTABLISHED. Transport down: disconnect or notifications disabled. |
| Unit size | min(ATT_MTU - 3, what the stack allows for one write or one notification) bytes, at least 20. A change of this size during a connection follows section 4.2: a larger size is used by later messages, a smaller one can end the session with the cause MTU. Prepared (long) writes and long reads MUST NOT be used. A protected session needs 41 bytes or more (ATT_MTU 44 or more, section 10.3); on the default ATT_MTU of 23 the unit is 20 and a required side does not start. |
| Security | Both characteristics SHOULD require an encrypted link (LE Secure Connections pairing), so that Link is not exposed to a peer that has not paired (section 10). This stays the choice where the unit is smaller than 41 bytes; where it is larger, Link's own protection (section 10) is the other choice, and the two may run together. |
| Overhead | none beyond the packet; no CRC, no framing |

When the ATT MTU, or what the stack allows, changes, the transport reports the new unit size at once; section 4.2 says what a larger and a smaller size do. HELLO advertises max_packet as the largest packet the side can receive; a device that can receive 244 bytes advertises 244 even before the MTU exchange, and the sender is bounded by its own transport mtu.

A BLE binding sets RELIABLE when its stack reports completion (next paragraph), and then it follows section 4.1 for Write Without Response and for Notify alike; a BLE binding that cannot do this MUST NOT set RELIABLE. For section 4.1 the stack has taken a unit when it reports that it accepted the write or the notification for sending (its completion report), not when the call that starts it returns; one write or notification is open at a time. A completion report of a failure is a transport down.

A stack that gives no completion report for a write MUST NOT have its binding set RELIABLE: the binding reports RELIABLE clear. Such a stack is the central of iOS: CoreBluetooth has no completion report for a write without response; it says only when it can accept the next write (canSendWriteWithoutResponse and peripheralIsReady(toSendWriteWithoutResponse:)), which is flow control of the phone's own queue and not a report that the unit left the phone or arrived (from the SDK headers as read for the Swift design, not run on a phone). The binding paces its writes by that signal of the stack: it makes a write only while the stack says it can accept one, keeps the unit until then, and never skips or reorders a unit (section 1, "taken"). With RELIABLE clear on the central, Link adds what section 4.2 says for a transport that is not reliable (progress ACKs, the fragment window and the shorter ack timeout, for the whole session: it is enough that one side's HELLO has RELIABLE = 0), and its own acknowledgement and resend repair every loss, as on any such transport; the other side, a peripheral that reports completion, keeps RELIABLE set. A binding of such a stack may set RELIABLE later only on evidence from a test on real devices (a phone and a board, a load that fills the write queue, every unit counted at both ends, none lost); until the test has run, RELIABLE stays clear.

The transport down that section 4.1 asks for, when the binding cannot hand a received unit to Link, does not need the connection to end: a binding that owns the connection may end it, and a binding that only borrows a stack it must not disconnect keeps the connection and, while the central's subscription still stands, may report transport up again once it can receive (and, for a required side, once the unit size is known), without a new subscription. The session then starts anew with a new nonce (section 8), which is how the central learns of it.

Pairing. Link v1 needs none: the protocol runs on a link that is not encrypted, and the Security row is a SHOULD for the product, not a condition of Link. Link's own protection (section 10) needs no pairing either: it needs a pre-shared key and a unit of 41 bytes or more. A product that requires an encrypted link for the characteristics gets the subscription only after the link is encrypted, so transport up is reported only after the subscription succeeded (row Transport up), never before (section 10).

### 4.7 MQTT 5 binding (normative)

This binding carries one link between a device and its peer, the host, through a broker that speaks MQTT 5.0 (OASIS Standard, March 2019). "MQTT 5 section n" below names a section of that standard. Only MQTT 5.0 is defined (protocol version 5 in CONNECT): MQTT 3.1.1 has no Session Expiry Interval, no No Local, no Retain Handling, no reason code in PUBACK, no Receive Maximum and no Maximum Packet Size, and the rules below use all of them. The broker is a third party. Each end has its own connection to it, so a unit crosses two legs (the device to the broker, the broker to the host) and the Link session runs end to end over both. "Device" and "host" only name the two topics: Link has no initiator (section 8.2) and neither end is a server of Link.

| Item | Value |
|---|---|
| Topic, device to host | `<prefix>/<device_id>/from-device` |
| Topic, host to device | `<prefix>/<device_id>/to-device` |
| Unit | exactly one packet (section 3) as the whole payload of one PUBLISH. No CRC trailer, no stream frame |
| Facts reported | boundaries yes, integrity yes, ordered yes, reliable NO. HELLO capabilities bit 0 (RELIABLE) is 0. The unit size is computed at transport up (below) |
| Link adds (section 4.2) | progress ACKs, the fragment window and the shorter ack timeout; nothing else |
| QoS | 1 for every PUBLISH and every subscription |
| Session | CONNECT with Clean Start 1 and no Session Expiry Interval (0): the broker keeps nothing of a connection after it ends |
| Retained messages | none: RETAIN 0 in every PUBLISH; Retain Handling 2 in every subscription |
| Will | none on a topic of this binding |
| Security | none of its own: TLS, authentication and access control of the broker are the deployment's; Link's own protection (section 10) is separate and end to end |

**Topics.** A topic name is the prefix, `/`, the device_id, `/` and one of the two last levels above. The device_id is the deployment's name of one device, 1 to 64 bytes of `A-Z`, `a-z`, `0-9`, `.`, `_` and `-`, compared byte for byte (case matters); it is given where the device is made or provisioned, for example its serial number. Link does not carry it, derive it from a nonce or check it: it exists only in topic names. The prefix is chosen by the deployment: one or more levels of the same characters, separated by `/`, no empty level, at most 128 bytes in all; it is the same at both ends of a link. The prefix of this specification is `tpp/link`, so that two ends that were given nothing agree. With these characters a topic name has no wildcard, does not start with `$` and is at most 205 bytes. A difference of prefix or device_id between the two ends is not detected by Link: no unit reaches the peer, and both ends send HELLOs (section 8.2) for ever. Every PUBLISH is built from a prefix and a device_id that were checked against these rules, and never from a payload or from anything else that was received, with one exception: a host takes the device_id from the topic name of a unit it received and publishes the answer on the to-device topic of that device_id. A topic name in a PUBLISH has no wildcard (MQTT 5 section 3.3.2.1 forbids one).

**Subscriptions.** A device subscribes to one filter, its own to-device topic. A host that has a list of the devices it serves (the application gives it at the start) subscribes from the start to one `<prefix>/<device_id>/from-device` for each device of the list, and to no wildcard; it works with a broker that has none. A host that has no list subscribes to `<prefix>/+/from-device` for all its devices and needs the wildcard: when the CONNACK says Wildcard Subscription Available 0, or the SUBACK refuses the filter, its start fails (transport up below), and it does not change to one subscription for each device, since it has no list to make them from. A CONNACK has no reason code for a missing wildcard, so the code that the application sees is the binding's. When the CONNACK says Wildcard Subscription Available 0 the host sends no SUBSCRIBE, ends the connection with a DISCONNECT of reason code 0x00 and tells the application the reason code 0xA2 (Wildcard Subscriptions not supported). When the SUBACK refuses the filter the host ends the connection with a DISCONNECT of reason code 0x00 and tells the application the reason code of that SUBACK as the broker sent it (0xA2 from a broker that names this cause). The value 0xA2 is the one that the paho.golang v0.24.0 constants (packets/disconnect.go and packets/suback.go) and the mochi-mqtt v2.7.9 constant (packets/codes.go) hold; it was not checked against the text of the MQTT 5 specification. `+` matches one level and a device_id has no `/`, so the filter yields exactly the topic names of this binding. Every subscription asks for Maximum QoS 1, No Local 1, Retain As Published 0 and Retain Handling 2, and has no Subscription Identifier. A shared subscription (`$share/...`) MUST NOT be used: it gives each unit to one member of a group, so the units of one link would be split between several consumers, and a link has one peer (below). A host that serves several devices makes one link for each (a link is one device and one host, section 2) and gives each link the units of its device_id in the order in which they arrived; a host that hands units to several threads MUST keep that order within one device_id (ordered, below).

**One unit per PUBLISH.** The payload of a PUBLISH is one packet of section 3 and nothing else: not two packets, not a part of one, no length, no CRC trailer, no COBS frame, no extra `00`. MQTT delimits the unit (boundaries) and carries it over TCP, or over TLS or WebSocket where the deployment has them (integrity, as for TCP in section 4.5), so section 4.2 adds neither the CRC trailer nor the stream frame, and sections 4.3 and 4.4 are not used. A PUBLISH with a payload of zero length is either delivered to Link as a unit of zero length (EMPTY_FRAME, section 3.5 step 1) or ignored and counted by the binding itself (a binding whose receive entry point uses a length of 0 for "no unit now" cannot hand one over; the count is the binding's own, not a drop reason of section 3.6); in both cases it is acknowledged with a PUBACK, and it is never a reason to end the connection. Link never makes one. The in-flight limit and the acknowledgement of a received unit follow the same rule as in section 4.1: the binding asks the core for a packet only while fewer than N of its PUBLISH packets are unacknowledged, where N is the smaller of 64 and the Receive Maximum of the CONNACK (65535 when absent; 0 is a protocol error of the broker and no connection reaches transport up with it, below); a PUBACK frees one place; a binding never skips a unit: its send waits for a free place of the in-flight limit, it neither drops the unit to make room nor sends it out of turn, and a unit that still waits when the connection ends is discarded with the connection (transport down, below). A received PUBLISH is acknowledged (PUBACK) only after the unit was given to the link, and the binding sends a Receive Maximum in CONNECT that is the number of units its hand-over can hold, at most 64; so the hand-over cannot overflow. A unit that still cannot be handed over is a transport down (section 4.1).

**Unit size.** The unit size is the size of the payload, and so of the packet. It is fixed for a connection, because MQTT has no message that changes a limit after the CONNACK, so the rule of section 4.2 for a smaller unit does not arise. The binding computes it when the connection is made: U = min(65535, C, P - H), where C is the size the application configured (at least 20; this specification gives no default), P is the Maximum Packet Size of the CONNACK (absent: the broker sets none, and U = min(65535, C)) and H is the number of bytes of a PUBLISH packet other than its payload: 1 (fixed header), R (the remaining length field), 2 and the length of the topic name, 2 (packet identifier, QoS 1), and the length of the properties field with its own length byte and its properties (1 when there are none; 4 when the end sends the topic alias below). A broker can have a limit that it does not advertise (a configured size of a message): the deployment sets C below it, because such a broker closes the connection or drops the unit. Own max_packet (section 3.4) is a configuration value: the largest payload this end accepts, at least 20, and it SHOULD be the size of its receive buffer. An end that sends a Maximum Packet Size in CONNECT MUST leave room for its own max_packet, the PUBLISH header of the topic it receives on and 256 bytes for the properties that a broker adds, because a broker discards a PUBLISH above that limit without telling the sender (MQTT 5 section 3.1.2.11.4) and the units of the peer would be lost for ever; an end SHOULD send none, since max_packet already tells the peer what it may send.

**H, exactly.** R is the length of the remaining length field of the PUBLISH packet whose payload is U, so that H depends on U: the remaining length is 2 + the topic name + 2 + the properties field + U, and R is 1 below 128, 2 below 16384 and 3 below 2097152 (4 does not occur: U is at most 65535 and a topic name at most 205 bytes). U is the largest payload, not above min(65535, C), for which the whole PUBLISH packet is not above P. The size of the whole packet grows by 1 with each byte of payload, and by 2 where R grows, so P - H gives that payload exactly for every P that is the size of such a packet. A P of 130 and a P of 16387 are the size of no PUBLISH packet (R grows between the packets of 129 and 131 bytes, and of 16386 and 16388): for such a P, U is the payload of the largest packet below it, that is, U for P - 1, and the packet of the binding is one byte shorter than P.

**A configured size below 20** is an error of the configuration, not a state of a connection: the binding refuses to start and reports INVALID_ARGUMENT, makes no connection and does not report "not up". A C of 20 or more is valid; U can still be below 20 because of P, and then the binding does not report transport up (below).

**A topic alias** does not change U. U is computed with the full topic name and with 4 for the properties: the first PUBLISH of a connection that uses the alias carries the name and the alias together, and it is the largest PUBLISH of the connection; the later ones carry an empty topic name and are shorter. So the shorter later PUBLISH packets do not make U larger, and U is the same for the whole connection.

**Facts: ordered, and why.** MQTT 5 section 4.6 has a client resend in the order in which it sent, and has a server treat every topic as an Ordered Topic when it forwards to non-shared subscriptions. Units that one client publishes on one topic then reach one subscriber in that order. The two directions use two topics and Link needs no order between them (section 2). This holds under these conditions, which are the deployment's: one broker, or a cluster that keeps the order of a topic also across a reconnect of the publisher; no bridge that does not; QoS 1 on both legs; no shared subscription; and a host that keeps the order within one device_id (above). It matters more than on a binding with a connection of its own, because this binding has no CRC prefix: units of an older session are stopped by order alone (section 5.2, last sentence). A broker that does not keep the order is outside this binding: a late unit of an older session could be taken for one of the new session, and section 7.6 item 3 would not hold. Order across a reconnect: a unit that an end published and that the broker accepted but did not yet deliver may still be delivered to a peer that stays connected after the publisher's connection dropped. It arrives before any unit that the publisher sends on its next connection, on the same topic, that is, before the HELLO that starts the next session. The peer is then still in the old session or has left it, and sections 8.2 and 8.7 cover both. A unit that the broker held for a connection that ended is discarded by the broker (the session expiry is 0).

**Facts: reliable is no, and why.** The PUBACK of a QoS 1 PUBLISH says that the broker has taken the unit, not that the peer has it. The broker may take it and discard it: there is no subscriber (PUBACK reason code 0x10, or 0x00 from a broker that does not say), the unit is larger than the Maximum Packet Size of the subscriber (MQTT 5 section 3.1.2.11.4: discarded, and treated as sent), a limit or quota of the broker is reached. The leg to the peer can also be dead while the broker has not noticed it (it waits one and a half times the keep-alive of the peer). The sender is told of none of this. BLE is different: both ends are in one link-layer connection and no unit is lost between them while it stands (section 4.6). So the binding MUST NOT set RELIABLE (section 4.1): a unit it took can be lost although the binding did nothing wrong. Link then uses progress ACKs, the fragment window and the shorter ack timeout (section 6), and a lost unit is repaired by its retransmission; the cost is one progress ACK per half window of a fragmented message, and nothing for a message that fits one unit. QoS 1 is still used. QoS 0 gives no PUBACK, no reason code and no in-flight limit, and a broker drops QoS 0 first when it is under load. QoS 2 costs four packets for each unit and state at both ends, for a guarantee that holds for one leg only and that Link does not need (duplicates, below). A deployment SHOULD set ack_timeout (section 6.5, a local setting) above the time of a unit and its ACK over four legs (device to broker, broker to host, and back); the default of 400 ms is below the round trip through many brokers. A retransmission that is too early is harmless (it is a duplicate, below) and only costs units.

**Duplicates.** MQTT 5 section 4.4 has a client or a server resend an unacknowledged PUBLISH only when a stored session is resumed, which this binding never does (Clean Start 1, no session expiry). A copy can still be made by a client library that resends after a timeout or from an outbox of its own, by a bridge, or by a client or broker that does not follow section 4.4. Link takes a copy by its own rules, and the binding adds no filter: an acknowledged message is dropped by d = 255 and its ACK is sent again (section 5.2); a best-effort message by the stale window of 16 (section 5.2); a fragment by STALE_SEQ or GAP (section 6.2); an ACK by UNSOLICITED_ACK (section 6.3); a HELLO by the reply rule, at most one HELLO per 100 ms (section 8.2); a SEALED packet by the replay window (section 3.7). These rules hold inside one session, and a copy is safe while fewer than 255 newer acknowledged messages of its channel and direction were finished (section 5.2): the in-flight limit N of at most 64 keeps a copy of a unit made on this connection far inside that. A copy from an older session is not covered by them; only order stops it (above). So the binding MUST NOT let a unit outlive its connection. At transport down it discards every PUBLISH that it has not sent and every one that was sent and not acknowledged; while the transport is not up it asks the core for no packet; and its client runs with no outbox, no offline queue and no persistent session store that could send a PUBLISH after a reconnect (some libraries keep one by default). A REQUEST of an older session that arrived after the new handshake would be taken for the first message (seq 0) of the new session and its handler would run again: that is what section 7.6 item 3 excludes.

**Transport up and down.** Transport up of a connection needs all of these, and the binding reports it to Link only then: the CONNACK is a success; its Receive Maximum is absent or at least 1 (MQTT 5 section 3.2.2.3.3 makes a Receive Maximum of 0 a protocol error of the server: the binding sends DISCONNECT with reason code 0x82, Protocol Error, closes the connection and sends no SUBSCRIBE); QoS 1 is available (Maximum QoS of the CONNACK absent or 1); a host that has no list of devices finds the wildcard allowed (Wildcard Subscription Available absent or 1; when it is 0 the host sends no SUBSCRIBE, see Subscriptions above); the SUBACK of every subscription has reason code 0x01 (0x00 is a grant of QoS 0, and 0x80 or more a refusal); U is at least 20. A HELLO that was sent earlier could be answered into a subscription that does not exist yet. When one of them fails (the first that fails, in the order of this list, decides the reason), the binding closes the connection, tells the application the reason code (0x82 for a Receive Maximum of 0, 0xA2 for a wildcard that the CONNACK does not allow, the code of the SUBACK for a refused subscription, 0x95 for a U below 20); for a U below 20 the DISCONNECT has reason code 0x00 and the application is told 0x95 (Packet too large: the Maximum Packet Size of the CONNACK leaves no room for a unit of 20 bytes), as 0xA2 is told for a wildcard while the DISCONNECT is 0x00. The value 0x95 is the one that the paho.golang v0.24.0 constants (packets/disconnect.go and packets/connack.go) and the mochi-mqtt v2.7.9 constant (packets/codes.go) hold; it was not checked against the text of the MQTT 5 specification. The binding then tries again by its reconnection policy (below). The host serves many links on one connection: the connection is up for all of them, and the transport up of a link is reported when the application starts that link and the connection is up, always before the binding hands the link its first unit (a HELLO that meets a link that is not up is dropped, section 8.3). A host SHOULD start a link for a device when it receives a unit from it (a device whose peer is absent sends a HELLO every 4000 ms at the longest, section 8.2) or when the application lists the device, and not for every device it could serve: a link in state HELLO publishes a HELLO every 4000 ms for an absent device. A host that starts links from received topics MUST bound their number, because any client that may publish on a from-device topic can name a device; a unit for a device without a link, for which the host starts none, is ignored and counted by the binding (this is not a drop reason of section 3.6).

Transport down, at the end that sees it: the connection to the broker ends (a closed or reset TCP connection, a TLS error, a missing PINGRESP, the keep-alive of the broker); a DISCONNECT arrives, with any reason code; a unit cannot be handed to Link (section 4.1); or the application closes the link (a DISCONNECT with reason code 0x00, when the connection serves no other link). A host's connection that ends is a down for all its links. A PUBACK with a reason code of 0x80 or more is not a down: the unit is lost, which Link repairs; the binding reports the code to the application and counts it, and a code that repeats (0x87, not authorized) shows as a link that never opens. After a down the state is CLOSED and the session is lost with the cause TRANSPORT_DOWN (sections 8.3 and 8.7): every open call fails with UNAVAILABLE and nothing is replayed (section 7.6 item 5). When and how often the binding reconnects is a local setting; it SHOULD wait at least 1 s between attempts and double the wait up to at most 60 s. Every connection that reaches transport up is a new transport up and starts a new session with a new nonce (section 8.2). After a DISCONNECT with reason code 0x8E (Session taken over: another connection uses the same client identifier) the binding MUST NOT reconnect of its own accord, because two holders of one client identifier would take the connection from each other for ever; it tells the application.

**The peer: HELLO alone.** The connection says nothing of the peer; transport up means that this end's leg is usable. The peer is present when its HELLOs arrive and the handshake of section 8.2 completes, as over UDP. No last will, birth message or presence topic is part of the binding. A will is fixed at CONNECT, before the nonces of a session exist, so it cannot be a Link unit (a CLOSE has no ACK and a protected session needs its keys to seal one); a connection has one will, so a host that serves many devices could not say which device it lost; and a presence that a later subscriber can read needs a retained message, which this binding does not use. The binding MUST NOT set a will on a topic of this binding. A deployment MAY publish presence on topics of its own, with its own will and retained birth message, and its application may use them to close a link at once: Link does not read them. A peer that vanishes is found as on every binding: by the end of the retries of an acknowledged message (section 8.7), by a PING, or by the HELLO of the peer when it returns (section 8.2 step 2). The keep-alive of MQTT checks the leg to the broker only; it is no keep-alive of Link (section 6.5).

**Sessions, restarts and drops (section 7.6).** A Link session never outlives its connection: Link v1 cannot resume a session, so a drop of 100 ms ends it as a drop of an hour does.

| Event | The end that sees it | The other end |
|---|---|---|
| The connection of one end ends, however briefly | Transport down at once: the session is lost (TRANSPORT_DOWN), calls fail UNAVAILABLE, nothing is replayed. After the reconnect: transport up, a new nonce, a HELLO | Not told. It keeps its session until its retries end (RETRIES, section 8.7) or until the HELLO of the returning end arrives. That HELLO has a new nonce and does not echo this end's nonce, so it is answered (section 8.2 step 2b); the answer echoes the new nonce, which loses the old session (PEER_RESTART, step 2a) |
| The broker restarts or stops | Both ends see their connections end: both are down, and both reconnect, subscribe and send HELLOs. The HELLOs of the end that is back first reach nobody; they repeat at the longest every 4000 ms (section 8.2) | the same |
| The peer's connection ends and the broker keeps running | No event. The broker takes the units for the absent peer and discards them (no subscription, session expiry 0). The retries of an acknowledged message end the session (section 8.7) | the first row |
| An end restarts and loses its RAM | A new session with a new nonce (section 8.1), the first row for the other end | |

The guarantee of section 7.6 does not change: a handler runs at most once for a call whatever the broker does; after UNAVAILABLE the application decides on a second run (item 5).

**MQTT 5 properties.** The binding uses or forbids these. A property that is allowed in the packet and that the binding does not use is ignored on receipt and is no reason to end the connection (a broker may add some when it forwards a unit, for example a User Property).

| Property | The binding sends | When it receives it |
|---|---|---|
| Session Expiry Interval | absent (0); MUST NOT be above 0 | not applicable |
| Receive Maximum | in CONNECT: the capacity of its hand-over, at most 64 | in CONNACK: bounds N (above); 0 is a protocol error of the broker (transport up, above) |
| Maximum Packet Size | in CONNECT: none (see Unit size) | in CONNACK: bounds the unit size |
| Maximum QoS, Wildcard Subscription Available | not applicable | in CONNACK: read; see transport up and Subscriptions |
| Server Keep Alive | not applicable | in CONNACK: used in place of the keep-alive that was asked for |
| Topic Alias Maximum | in CONNECT: 0 (absent), so the broker sends no alias | in CONNACK: when it is 1 or more, a device MAY send its from-device topic once with Topic Alias 1 and then an empty topic name with the same alias, which saves the topic bytes in every later unit of the connection, and does not change U (unit size, above); a host that serves many devices SHOULD NOT use aliases |
| Payload Format Indicator | absent: the payload is bytes; MUST NOT be 1 (a broker may check for UTF-8 and refuse the unit) | ignored |
| Content Type | not sent | ignored |
| Message Expiry Interval | MUST NOT be set: the broker would discard an expired unit with no notice | ignored |
| Response Topic, Correlation Data | MUST NOT be sent: Link has its own calls (section 7.4: call id, deadline, status, cancel and streams), and a second request and response layer would give one call two ways to be matched, on this binding only | ignored |
| User Property | not sent | ignored |
| Subscription Identifier, Request Problem Information, Request Response Information | not used | ignored |
| Authentication Method, Authentication Data | the deployment's: enhanced authentication ends before the CONNACK and Link does not look at it | not applicable |
| Will, Will Properties | none | not applicable |
| Reason String, Assigned Client Identifier | not applicable | read for diagnostics; an assigned client identifier is used |

The client identifier of a device SHOULD be its device_id, so that a broker's access control can tie the topics to the connection (a pattern on the client identifier) and so that a second connection that claims the same device_id takes the first one over (MQTT 5 section 3.1.4, reason code 0x8E). A host uses an identifier of its own, unique among its connections; a standby host that uses the identifier of the active one takes the connection over, and the broker disconnects the old one (reason code 0x8E, no reconnect, above). The keep-alive is the deployment's; the binding uses the Server Keep Alive of the CONNACK when there is one.

**Security: what the binding does not do, and what the broker sees.** The binding has no TLS, authentication or authorisation of its own. It opens the connection that the application gives it (TCP, TLS, WebSocket), with the credentials the application gives (user name and password, a client certificate, enhanced authentication); all of this is the deployment's, and Link does not look at it. TLS to the broker protects each leg against others on the network and does not protect against the broker (section 10.7). The topic name is the only identity of a device. A deployment MUST configure the broker's access control so that only the connection of a device_id can publish on its from-device topic and subscribe to its to-device topic, and only its host can publish on the to-device topic and subscribe to the from-device topic; Link cannot check this, and without it any client that the broker accepts can pose as a device or as its host. Link's own protection (section 10) is independent of all of this and end to end: its keys are the application's (section 10.4), and the handshake binds the HELLO fields and the nonces, not the topic names, so one key for each pair of device and host (section 10.5) leaves a client that can publish on the topic of D, but does not hold the key of D, unable to open a session as D. What a broker sees and can do:

| Case | The broker sees | What it can do |
|---|---|---|
| Section 10 is off (the session is not protected) | the topic names (so the device_id), the connection details, and every unit in clear: the HELLOs (nonces, versions, max_packet, max_message, frag_window, capabilities, names_count), every header (channel, kind, ACKREQ, FRAG, seq, offsets, total_len, topic ids, call ids, deadlines, statuses, codec ids), the SETUP (digests, codecs), PING and CLOSE, and all payloads | read, drop, delay, copy, change and inject any unit. There is no CRC trailer here to find a change, and a CRC would not stop it (section 10.7) |
| Section 10 is on at both ends, the handshake is done | the topic names, the connection details, the time and the size of every unit; in clear: the HELLOs (the same fields, and that security is on), the two SECURE messages and their ACKs (suite, key_id, the two ephemeral public keys, the tags); for every later unit: the control byte `30`, the 4-byte counter (so the number of units of each direction) and the length, which is the length of the inner packet plus 21 (an ACK of 24 bytes is told from data) | not read a payload, a header field, a kind, an id, a call or a status; not change or forge a sealed unit (the tag) or repeat one (the replay window). It can still drop and delay units and send a forged HELLO that resets the session (section 10.5) |
| Section 10 is on at one end only | the same as the first row until the session fails to open (section 10.2) | stop the session |

**Several hosts for one device: not allowed.** A link has one peer: at any time one client publishes on the to-device topic of a device_id and one subscribes to its from-device topic. Link cannot tell two peers from one that restarted: their HELLOs carry different nonces, and each HELLO of the other that echoes this end's nonce loses the session (section 8.2 step 2a), so the sessions would end and restart for ever; in a session that is not protected a REPLY or a final ACK can reach the wrong host. What stops two: (1) the broker's access control above, which gives the topics of a device to one host (MUST); (2) no shared subscription (MUST NOT, above); (3) the client identifier: only one connection can hold it, and a second one takes it over (above), which is how a standby host replaces an active one, never both; (4) Link itself does nothing, and the count of sessions lost (SESSIONS_LOST) shows the fault. A host that is split over processes gives each process its own devices, by device_id, with a per-device subscription for each (not a shared one).

**Limits that this binding adds (section 13).**

| Limit | Value |
|---|---|
| device_id | 1 to 64 bytes of A-Z, a-z, 0-9, `.`, `_`, `-` |
| prefix | 1 to 128 bytes, one or more levels of the same characters; default `tpp/link` |
| topic name | at most 205 bytes |
| unit size | 20 to min(65535, configured size, broker's Maximum Packet Size - the PUBLISH header) (the formula above; a configured size below 20 is INVALID_ARGUMENT at start); no CRC trailer, so the packet is the unit; a protected session needs a usable size of at least 41 (section 10.3), which a configured size of 41 or more gives |
| unacknowledged PUBLISH packets in each direction | N, at most 64 |
| MQTT overhead of one unit | 7 bytes and the topic name when there is no alias, 8 with a remaining length of 128 or more, 9 with 16384 or more (40 bytes for a device_id of 12 bytes and the default prefix, with a unit of up to 89 bytes); an 18-byte HELLO then takes 58 bytes on the leg |
| HELLO traffic of an absent peer | one PUBLISH every 4000 ms for each link in state HELLO (section 8.2); a host starts links when it hears a device (above) |
| links on one host connection | no limit of the binding; the host's own memory (one link state for each) and the broker's limits |

**Alternatives that were rejected (informative).**

| Alternative | Why not |
|---|---|
| One topic for all devices, the device in a user property or in the first bytes of the payload | costs bytes in every unit, and a broker's access control works on topic names, not on properties |
| QoS 0 | no PUBACK, no reason codes, no in-flight limit; the first unit a broker drops; the binding would be the same in every other respect, and a later version may offer it with no change to the rules (the facts do not change, reliable stays no) |
| QoS 2 | four packets for each unit and state at both ends, for a guarantee for one leg that Link does not need |
| ordered false and the CRC trailer (section 4.3) | stale units of an older session would be stopped by the nonce prefix whatever the broker does, at 4 bytes for each unit, and it needs a second mode that both ends must have alike; rejected because MQTT 5 requires ordered topics. It is the answer for a broker that does not keep the order (open question of the owner) |
| COBS or a length prefix and several units in one PUBLISH | saves the MQTT overhead for small units, at the price of a frame, a second kind of unit and a binding that is no longer one packet for each unit |
| Persistent sessions (Clean Start 0, expiry above 0), so that a drop of a leg does not end the Link session | the broker queues units of an older session for a returning end, and they arrive after the new HELLO (above: they are the stale units that only order stops, and in a queue they are old by minutes); a device that wakes after hours would meet a flood; and the end that sees no drop cannot tell. It needs a resume in Link, which v1 does not have |
| Retained messages | a broker keeps the last retained message of a topic and gives it to every later subscriber: a unit of an older session, and one unit instead of all |
| Last will and retained birth message as the presence of the peer | above |
| MQTT 5 request and response (Response Topic, Correlation Data) for the calls of Link | above |
| Shared subscriptions to share a host's load | above |
| Topic aliases in both directions as a must | not every broker has them, and a host with many devices has more topics than the broker allows aliases |
| MQTT 3.1.1 | above |

**Vectors (informative).** The binding defines no bytes beyond the topic strings and the arithmetic of the unit size. Link on this binding is Link with the facts boundaries, integrity and ordered true and reliable false, no CRC and no frame, which the existing files already run (the test pair with reliable=0, for example the macros of reliability.linkvec). So no file of Link cases is added for the wire. A file `mqtt.linkvec` of function cases, with no link, in the style of `frame.linkvec`, would hold: the topic name for a prefix, a device_id and a direction (correct, and each refusal: an empty device_id, 65 bytes, a byte outside the set, `+`, `#`, `/`, a non-ASCII byte, an empty level in the prefix, a leading or a trailing `/`, a prefix of 129 bytes, a prefix that starts with `$`); the parse of a received topic name into a device_id for a given prefix and a direction (the right shape, the other direction, an extra level, a different prefix, a device_id that is not valid); the unit size U for given C, P, topic length and the properties (P absent; P at each size where the remaining length field gets longer, 129 and 131 and 16386 and 16388, and at the two sizes of no packet, 130 and 16387; U below 20; C above 65535; C below 20, which is INVALID_ARGUMENT and not "not up"); and the in-flight limit N from a Receive Maximum (absent, 0 which is a protocol error, 1, 64, 65). The behaviour against a broker (drops, restarts, duplicates, retained messages, the properties on the wire, takeover) is tested in each runtime against a real broker on the loopback address (api.md section 7.3), not by vectors.

### 4.8 CAN binding (normative)

This binding carries one link between two nodes of one CAN bus. A unit is one packet and travels as one ISO-TP message (ISO 15765-2): a single frame (SF) when it fits one, otherwise a first frame (FF), flow control from the receiver (FC) and consecutive frames (CF). The frames are classic CAN data frames (ISO 11898-1, 0 to 8 data bytes) or CAN FD data frames (up to 64 data bytes). The ISO-TP of this section is Link's own: a small engine inside the binding that runs over a frame port (api.md section 7.4). The binding does not use the ISO-TP of a platform (Zephyr's isotp, the Linux can-isotp module), because platforms differ where it matters here (a first frame that arrives during a reception, below) and one engine has one set of tests. Where this text and ISO 15765-2 differ, this text decides. The frame layouts and the timers are those of the standard as the implementations named at the end of this section have them; that paragraph also says which statements were not checked against the text of the standard. "Node" is one device on the bus. Link has no initiator and neither node is a server (section 8.2).

| Item | Value |
|---|---|
| Bus | one CAN bus; two nodes for each link; other nodes may share the bus and have links of their own (below) |
| Frames | classic CAN or CAN FD, chosen for each link and the same at both nodes; data frames only. A remote frame (RTR) is ignored on receipt and never sent; error and overload frames are the controller's business and carry no unit |
| Unit | one packet (section 3) followed by the CRC trailer of section 4.3, as the data of one ISO-TP message. No stream frame: section 4.4 is not used |
| Facts reported | boundaries yes, integrity NO, ordered yes, reliable NO. HELLO capabilities bit 0 (RELIABLE) is 0 |
| Link adds (section 4.2) | the CRC trailer (integrity is false), progress ACKs, the fragment window and the shorter ack timeout; nothing else |
| Unit size | a local setting, 24 to 65535, trailer included, default 244; fixed while the transport is up (below) |
| Addressing | ISO-TP normal addressing: two CAN identifiers for each link, one for each direction (below) |
| Flow control | the receiver's: block size BS and separation time STmin in every FC (below) |
| Timeouts | N_As, N_Ar, N_Bs and N_Cr, 1000 ms each (below) |
| Security | none of its own: any node can send any identifier. Link's protection (section 10) is end to end |

**Frames.** The frame data length F of a frame is the number of data bytes it holds. Classic CAN has F from 0 to 8. CAN FD has F from 0 to 8, and 12, 16, 20, 24, 32, 48 and 64; a sender uses the smallest of these that holds what it has to send and fills the rest with `CC`. Every frame of a link has the same format, classic or FD; an FD sender sets FDF 1 and sets BRS as the deployment says (a link has one setting of BRS). The sender's frame data length for a first frame is TX_DL: 8 for classic CAN, one of 8, 12, 16, 20, 24, 32, 48 and 64 for CAN FD (default 64). A receiver does not need to know the sender's TX_DL: it takes it from the first frame of each unit. All frames of Link are ISO-TP frames, with the protocol control information (PCI) in the first data byte or bytes:

| Frame | Byte 0 | Following bytes | Unit bytes in the frame |
|---|---|---|---|
| SF, unit of 1 to 7 bytes | `0L`, L the length | the unit | L |
| SF, unit of 8 to F - 2 bytes (CAN FD only) | `00` | L, then the unit | L |
| FF, a unit that does not fit an SF, up to 4095 bytes | `1H`, H bits 11-8 of the length | bits 7-0 of the length, then the unit | F - 2 |
| FF, unit of 4096 bytes or more (the escape) | `10` | `00`, the length as u32 big-endian, then the unit | F - 6 |
| CF | `2N`, N the sequence number | the unit | F - 1 |
| FC | `3S`, S the flow status | BS (u8), STmin (u8) | none |

A sender uses an SF when the whole unit fits one (L at most 7, or at most F - 2 in an FD frame longer than 8) and an FF otherwise; it uses the escape only for a unit above 4095 bytes. The FF carries the first bytes. The CFs carry the rest, F - 1 bytes each, where F is that of the FF, and the last carries what is left. The sequence number N of the first CF is 1; each next CF has N + 1 modulo 16 (15 is followed by 0). The flow status S is 0 CTS (continue to send), 1 WAIT, 2 OVFLW (overflow). An FC OVFLW, and a WAIT where a sender is built to send one, is sent as `32 00 00` (`31 00 00`): BS and STmin are 0, because they mean nothing for them; a sender does not read the BS and STmin of a WAIT or of an OVFLW, whatever they hold. A receiver drops a frame, counts it (CAN_BAD_FRAME) and sends nothing for it when: the frame data length is 0, or too short for its PCI; the PCI type (the high nibble of byte 0) is 4 to 15; an SF has a length of 0, or one that does not fit the frame, or is in the form that its frame does not have (the form follows the frame data length F: `0L` with L from 1 to 7 when F is 8 or less, `00` and L with L from 1 to F - 2 when F is above 8; so a low nibble of 8 to 15 is never taken, in a classic frame it cannot fit anyway, nor is any `0L` in a frame of more than 8 bytes, while `00` and an L of 7 or less in such a frame is taken, though a Link sender does not make it; the forms by frame length are the standard's, from memory, not checked against ISO 15765-2); an FF is in a frame of fewer than 8 bytes, or has a length that is not above what an SF of the same frame data length holds (7 up to F = 8, otherwise F - 2), or has the escape with a length of 4095 or less. Bytes after the length in a frame are padding and are ignored. A frame is judged in this order. (1) Its form, from the frame alone, by the list above: a frame that fails it is counted CAN_BAD_FRAME and nothing else, whatever the engine is doing (a 2-byte FC that no transfer waits for is CAN_BAD_FRAME and not CAN_UNEXPECTED), and it changes nothing: a reception or a transfer under way goes on, as a frame of no use to it. (2) The engine it is for: an SF, an FF or a CF is for the reception, an FC for the transfer (an SF or an FF of the peer never touches this node's own transfer); a frame that the receiver cannot match to its engine is counted and ignored, and never changes the state of a reception or of a transfer, except as the rules below say. (3) Its place in the unit, in the paragraph on the receiver: the sequence number of a CF first, then its length. The counters are the binding's own and not drop reasons of section 3.6, as in section 4.7: CAN_BAD_FRAME, CAN_UNEXPECTED, CAN_SEQ, CAN_RX_FULL, CAN_N_AS, CAN_N_AR, CAN_N_BS, CAN_N_CR, CAN_FC_ABORT, CAN_RX_OVERRUN, CAN_PASSIVE and CAN_BUS_OFF.

**Sender.** One unit is on its way in a direction at a time; the engine asks the core for the next packet only when it is idle (section 4.1 and section 1, "taken"). It sends an SF, or an FF and then waits for the first FC. CTS: it sends CFs, with at least STmin between the confirmation of one CF and the sending of the next; when BS is not 0 it waits for another FC after BS CFs, and when BS is 0 it sends all the rest. STmin holds across a block too: the first CF after an FC CTS that follows a block goes when the STmin of that FC has passed since the confirmation of the last CF of the block, and at once when it has already passed (it usually has); the first CF after the FF has no CF before it and is not delayed. The reason: a Link receiver sends its next FC as soon as its BS-th CF is in, not when it has drained them, so the STmin it announced is the only time it gets between that CF and the next. A sender of another stack may send the first CF of a block as soon as the FC is in (from memory of Linux can-isotp and Zephyr isotp.c, not checked against ISO 15765-2, whose STmin I remember as the least gap between consecutive CFs, with nothing said of a block boundary); a receiver that may meet one announces a BS of at most q - 1 (below). WAIT: it waits for the next FC, and N_Bs starts again; it honours at most WFTmax = 3 WAITs in a row for one block (the FC after the FF, or after the last CF of a block), and the 4th WAIT in a row aborts the transfer, so a CTS after three WAITs is taken; a CTS ends the series, and the next block starts again at none (a Link receiver never sends a WAIT, below; the bound keeps a sender from being held for ever by a peer that is not Link, since the one sender also carries the ACKs, the HELLOs and the SETUP, and setup_timeout is 10 s). OVFLW, or a flow status of 3 to 15: it aborts. An abort by an FC (the 4th WAIT, an OVFLW, a status of 3 to 15) is counted CAN_FC_ABORT, ends the transfer without a frame to the peer, and loses the unit as a timeout does (below); a frame that fails the form (CAN_BAD_FRAME) is ignored and is not a WAIT, and does not end a series. An FC that arrives when the sender waits for none is ignored and counted (CAN_UNEXPECTED). STmin is read as the receiver announced it: 0 to 127 is that many milliseconds; 241 to 249 is 100 to 900 microseconds in steps of 100, which the sender rounds up to 1 ms because Link's clock counts milliseconds; any other value is taken as 127 ms. The engine keeps at most one frame of its identifier in the port at a time and hands the next one over when the port has confirmed the last, because a controller may send queued frames of one identifier in another order (the mailboxes of some controllers are chosen by identifier or by buffer number; Zephyr's include/zephyr/drivers/can.h says for can_send that the sender must queue one frame at a time if FIFO order is needed); a port that states that it keeps such frames in order (api.md section 7.4) may be given more. When an FC and a CF are both waiting, the FC goes first, so that the peer's sender is not held up by this node's own transfer. This rule is what makes the fact "ordered" true below.

**Receiver.** One reception is on its way in a direction at a time. SF: the unit is complete; hand it over (below). FF: a length above own max_packet + 4 is answered with FC OVFLW and nothing is stored (section 3.5 step 4 would drop the packet as OVERSIZE; here it is stopped before it is stored). Otherwise, with a buffer: FC CTS with its own BS and STmin, then it expects a CF with N = 1 within N_Cr. Without a buffer for it (H units are waiting for the core, H below, or a pool of buffers that several links share is empty): FC OVFLW. An FF that is answered FC OVFLW, for either reason, is counted CAN_RX_FULL (the one counter of this binding for a unit that the receiver has no room for: too long, no buffer at its first frame, or an SF that is complete with no room, below); no reception starts, so a CF that follows is ignored and counted CAN_UNEXPECTED, and an FF that also ended a reception counts both. A Link receiver never sends WAIT: Link repairs the lost unit, and ten WAITs of 1000 ms each would hold the peer's one sender longer than setup_timeout. After each CF the next one must have N + 1; when BS is not 0, after BS CFs it sends the next FC CTS (its BS and STmin may differ from those of the last), but only when the unit is not complete: the CF that completes the unit is answered by handing the unit over and never by an FC, also when it is the BS-th CF of its block. The unit is complete when its length is reached; bytes of the last CF beyond the length are padding. Any frame of the wrong kind during a reception is handled by one rule: **an SF or an FF of the peer's identifier that arrives during a reception ends that reception (the partial unit is dropped and counted, CAN_UNEXPECTED) and is processed as the start of a new unit**; a CF with another N than expected ends the reception (CAN_SEQ) and nothing is sent; a CF with the expected N is checked against the first frame next: its frame data length must not be above that of the FF, and a CF that is shorter must be the last, holding all the bytes still missing (F - 1 at least the missing bytes); a CF that is not so ends the reception (the partial unit is dropped) and nothing is sent, counted CAN_BAD_FRAME and not CAN_SEQ, because its bytes are lost for good (ISO-TP sends no CF again) and a CF with another N is judged by its N before its length, so that one fault is one count; a CF or an FC when no reception or transfer is waiting for one is ignored and counted (CAN_UNEXPECTED, as for an FC that the sender does not wait for). The reason for the first rule: the default ack_timeout of Link (400 ms, section 6.5) is shorter than N_Cr, so the retransmission of a unit often begins while the receiver still waits for a CF of the failed one, and it must win. The ISO-TP of Zephyr instead ends the reception and also drops the new frame (isotp.c, ISOTP_N_UNEXP_PDU in process_cf), so the retransmission would be lost too. A unit that is complete is handed to Link at once, in order (as one call of the receive entry point, sections 3.5 and 4.1). The hand-over holds H complete units for Link, H a local setting of 1 to 64; a unit counts from the moment it is complete until Link has taken it. The default of H is 1 for a binding in which Link takes each complete unit before the binding handles the next frame from the port (a call of the receive entry point in the same pass: the unit then waits no time), and 4 for any other binding, such as one that hands over by a queue, a channel or a mailbox that another thread or task reads. A value that the application gives is used as given. A binding with a small fixed memory may offer only 1, and says so; with traffic in both directions at once it then answers most first frames with OVFLW, and each unit so lost is repaired only after Link's ack timeout; H = 4 makes this rare, not impossible. The rule, a unit waiting until Link has taken it, is the same for every binding; only the default differs, and H is not on the wire; a unit that is complete when H are waiting is dropped and counted (CAN_RX_FULL): this binding is not reliable, so section 4.1's rule against a silent drop does not apply, and Link repairs it. **BS and STmin are chosen by the receiving end** and announced in every FC, because only the receiver knows how fast its port, its interrupt and its application drain frames. The defaults are BS 0 and STmin 0 for a node whose port holds the frames of a whole unit; a node with a hardware queue of q frames announces a BS of at most q (at most q - 1 when its peer may be a node of another stack, Sender above) and an STmin at or above its worst time to drain one frame (api.md section 7.4). A Link receiver announces STmin only in whole milliseconds, 0 to 127.

**A frame that the port refuses.** The write of a frame to the port (api.md section 7.4) can be refused in three ways, and each has one answer. WOULD_BLOCK, the queue has no room: this is not a failure. The engine keeps one frame of its identifier in the port, so the room is taken by other traffic, and mostly for a short time; the frame stays with the engine and is offered again at every pass, as an FC is. N_As (N_Ar for an FC) runs from the first offer, so a queue that stays full ends the transfer (or the reception) by the timeout, counted CAN_N_AS (CAN_N_AR), and the unit is lost as for any expiry; a pending FC is dropped when N_Ar expires. IO, the controller is in bus-off or stopped: the transfer is aborted and the unit is lost; the port's state event takes the transport down (below), which counts CAN_BUS_OFF, and the frame is not offered again. UNSUPPORTED, a format the port lacks (the start of a link refuses such a port first): the transfer is aborted at once, the unit is lost and CAN_N_AS counts it, since a frame that the port will not take is a frame never confirmed as sent. So no unit is lost without a counter, and no frame is offered again after an abort.

**Timeouts.** The values are those of ISO 15765-2 for the four timeouts (Zephyr's Kconfig of isotp gives 1000 ms for each as "ISO 15765-2: 1000ms"). They are fixed in this version, not settings.

| Timeout | Owner | Runs from | Until | On expiry |
|---|---|---|---|---|
| N_As | sender | a frame is first offered to the port (a refusal does not stop it: above) | the port confirms it as sent on the bus | the transfer is aborted and the port is told to abort its queued frames (below); the unit is lost |
| N_Ar | receiver | its FC is first offered to the port | the port confirms it | the reception is aborted; the partial unit is dropped |
| N_Bs | sender | the FF, and the last CF of each block, is confirmed | an FC arrives (a WAIT starts it again) | the transfer is aborted; the unit is lost |
| N_Cr | receiver | its FC CTS is confirmed, and each CF arrives | the next CF arrives | the reception is aborted; the partial unit is dropped |

What expiry does to the unit: it is lost, as a unit is lost on any binding that is not reliable. Nothing is sent to tell the peer; the transport stays up; the engine does not send the unit again, because a second copy that overlaps the first would be a duplicate in flight; the counters CAN_N_AS, CAN_N_AR, CAN_N_BS and CAN_N_CR go up. Link repairs it as it repairs any lost unit: the core's retransmission timer (section 6.4) fires, and the engine takes the packet again when it is idle, so a retransmission can wait for the end of a transfer that is failing (at most N_As plus N_Bs). A node alone on the bus has no ACK for its frames (below), so every frame it sends ends by N_As and a HELLO to an absent peer is a failed unit every time; the HELLO schedule (section 8.2) goes on as for any absent peer. An SF needs no FC and ends when its frame is confirmed.

**Padding.** A classic frame is not padded: its frame data length is its PCI and its data. A final ACK (3 bytes, section 3.3) with its trailer is 7 bytes, and one classic frame of 8 data bytes holds it as an SF. An FD frame is filled with `CC` to the next frame data length where F is not a valid one. A receiver accepts a frame filled to the full frame length as well (a stack that pads classic frames to 8 bytes, as AUTOSAR asks, is accepted; Zephyr's isotp pads with `CC` when it is configured to). The padding value is never read.

**Unit size and Link's own fragmentation.** The unit is the packet followed by the CRC trailer (section 4.2), and it is the ISO-TP message, so its length L is the packet size plus 4. The unit size U of the binding is a local setting from 24 to 65535 (the largest packet is then 65531), default 244, the size the examples of this specification use. A unit has at least 24 bytes, so Link never gives the engine an empty one; the engine's split of a unit of 0 bytes, or of more than 65535, is refused with INVALID_ARGUMENT and no frame is made (an SF of length 0 is what a receiver drops, Frames above), and its split of a unit of 1 to 23 bytes is defined and not used. It is fixed while the transport is up, so the rule of section 4.2 for a smaller unit does not arise. Own max_packet (section 3.4) is the largest packet this end accepts and SHOULD be its receive buffer less 4. A unit of 4096 bytes or more is sent with the escape of the first frame. A node that does not implement the escape (a port with a small buffer) sets max_packet to 4091 or less: the largest unit the peer sends it is min(the peer's unit size, that max_packet + 4), because the peer's packet is at most min(its unit size - 4, that max_packet) and the unit is the packet plus the trailer of 4 bytes (section 4.2; a unit size counts the trailer, a max_packet does not). That unit is 4095 bytes or less, the longest that a first frame without the escape announces, so the peer never sends that node a first frame with the escape. A receiver that is sent a unit above its own max_packet + 4 anyway (a first frame with the escape is always one when max_packet is 4091 or less) answers FC OVFLW and stores nothing. Which layer splits what: Link splits a message into packets (section 6.1): a message that fits the packet size S of section 4.2 is one packet however many frames it takes, and a larger one is cut by Link into fragments, each a packet of its own and each one ISO-TP message. ISO-TP splits a packet, with its trailer, into frames. The two splits do not know each other: an ISO-TP frame has no offset and no ACK of its own, and a Link fragment is never cut to fit a frame. A frame that is lost loses the whole unit, and Link repairs it as it repairs any lost unit (progress ACKs, the fragment window, sending again from the last acknowledged offset: sections 6.1 to 6.4). So U is a trade: a large unit has fewer headers and fewer ACKs and does not fragment a message of up to S - 3 - header bytes (1041 bytes with the default max_message of 1024); a small one costs less when a frame is lost and holds the identifier for a shorter time. The ack timer of Link starts when the core returns the packet (section 1, "taken"), not when its last frame is on the bus, so a deployment SHOULD set ack_timeout (section 6.5, a local setting) above twice the time of the largest unit it sends plus the time of the ACK, counting the STmin of the peer: the default of 400 ms suits the unit of 244 bytes at 125 kbit/s and above with an STmin of 0 (table of times below), and does not suit a unit of 4095 bytes at 125 kbit/s, which alone takes about 520 ms (computed, with no stuff bits). A retransmission that is too early is harmless for Link (it is a duplicate, section 5.2) and costs bus time.

**Addressing.** Each link has two CAN identifiers: tx_id, on which this node sends its SFs, FFs and CFs, and the FCs of the units it receives, and rx_id, on which it receives the same from the peer. This node's rx_id is the peer's tx_id and the other way round, and the two differ (a node that gets its own frames back, as some SocketCAN set-ups do, ignores a frame whose identifier is its tx_id). Both are 11-bit identifiers (standard format, IDE 0) or both are 29-bit (extended format, IDE 1), and the format belongs to the identifier: 0x123 as an 11-bit and as a 29-bit identifier are two identifiers, so a node checks identifier and IDE. This is ISO-TP normal addressing: the identifier alone tells the pair and the direction, and no address byte is put in the data. Extended and mixed addressing, which take a data byte for an address, are not used: they cost a byte in every frame, and a pair has identifiers of its own. How the two nodes get the pair: the deployment gives it, as it gives the device_id in section 4.7. There is no discovery, no negotiation and nothing on the wire for it, because Link's HELLO finds the peer (section 8.2). Two forms: (1) explicit: the deployment gives each node its tx_id, its rx_id and the format; (2) fixed (29-bit only): the deployment gives each node an address from 0 to 255 and, for each link, the peer's address, and the identifier of a frame from node SA to node TA is (P << 26) | 0xDA0000 | (TA << 8) | SA, where P is 0 to 7 (default 6, so `18 DA TA SA`). The layout (priority in bits 28 to 26, EDP and DP 0, the target address type in bits 23 to 16, TA in 15 to 8, SA in 7 to 0) is that of Zephyr's isotp.h; the type 0xDA, physical addressing, is that of ISO 15765-2's normal fixed addressing as remembered. A node accepts a frame whose bits 25 to 0 are those of (0xDA, its own address as TA, the peer's address as SA) whatever bits 28 to 26 say, so each end chooses the priority of its own frames; Zephyr's receiver instead matches any SA and answers to the SA it finds, which is a server and not a link. A frame of the functional type (0xDB) is not for the link (below).

**Several nodes on one bus.** A link is two nodes (section 2). A bus whose nodes talk in pairs has a link for each pair, with two identifiers of its own, and a node that talks to several peers has several links, each with its own engine (a sender, a receiver and a receive buffer) and its own identifier pair, on one port. Every node sees every frame: the controller's acceptance filters only spare it work, and the binding checks identifier and IDE of every frame it is given, whatever the filters let through. The number of hardware filters can be smaller than the number of links (an ESP32-S3 has one mask filter): the port then gets a mask that covers all the rx_ids and the software check does the rest. A tx_id MUST be sent by one node only. Two nodes that send one identifier at once, with different data, find different bits after the arbitration is over: bit errors, error frames and, if it goes on, bus-off at both. That is a fault of the deployment that Link does not detect, except by the counters of the port. A link has one peer: a second node on the rx_id of a link cannot be told from a peer that restarted (section 4.7, "Several hosts for one device"). A host with many devices makes a link for each and bounds their number.

**Priorities.** The arbitration lets the lowest identifier win, so the identifier is the priority of every frame of a link, and of nothing else: Link's channels (section 5.5) only decide which packet is taken next, and a unit that is on its way is not interrupted by a packet of a higher channel. A deployment SHOULD give the identifiers of Link higher numbers than the frames that have deadlines, so that those win every arbitration. Frames with a higher number than Link's wait while a transfer runs, because a transfer with an STmin of 0 sends a frame whenever the bus is idle, up to 586 frames for a unit of 4095 bytes; so the STmin that a node announces is also its choice of how much of the bus it leaves to them, and a node on a loaded bus SHOULD announce 1 ms or more.

**What a deployment configures.**

| Setting | Meaning | Default |
|---|---|---|
| frame format | classic, or FD with BRS on or off and TX_DL | classic; FD: BRS on, TX_DL 64 |
| bit rates | nominal, and data for FD; the port's and the transceiver's, set before the link starts. Link does not read them | none (required) |
| identifiers | tx_id, rx_id and the format; or, for 29 bits, own address, peer address and P | none (required) |
| unit size U | above | 244 |
| max_packet | the receive buffer less 4 | U - 4 |
| BS, STmin | announced by this node as a receiver | 0, 0 |
| hand-over H | the complete received units that wait for Link, 1 to 64 (above) | 1 where Link takes at once, otherwise 4 (above) |
| ack_timeout | section 6.5, local | 400 ms (above) |
| bus-off recovery | automatic by the controller, or asked of the port by the binding after the wait below | the port's |
| wiring, termination, transceiver | the board's | none |

**A setting out of its range is refused.** The ranges are those of this section: unit size 24 to 65535; BS 0 to 255; hand-over H 1 to 64; STmin 0 to 127, in whole milliseconds (128 and above is refused, the microsecond codes 241 to 249 of the wire too, because a Link receiver does not announce them); TX_DL one of the values above (8 for classic CAN); P 0 to 7; an address 0 to 255; an identifier up to 0x7FF (11 bits) or 0x1FFFFFFF (29 bits). Two settings must also differ: own address and peer address, and tx_id and rx_id (the fixed form gives equal identifiers only for equal addresses and priorities, so the first rule covers it). A setting that breaks one of these is an error of the configuration and not a state of the bus: the binding refuses to start and reports INVALID_ARGUMENT, no transport comes up and "not up" is not reported (as for a configured size below 20 in section 4.7).

A bus that carries FD frames needs controllers that accept them: a classic controller that is not FD-tolerant takes an FD frame for an error and disturbs the bus (from memory), so a deployment that mixes classic and FD nodes keeps Link on classic frames.

**Facts: boundaries, yes.** An ISO-TP message reaches Link whole or not at all: its length is in the SF or FF, a reception that ends before the length is reached is dropped, and a unit is handed over only when it is complete.

**Facts: integrity, no, so the CRC trailer stays on.** Each frame has a CRC of its own (15 bits in classic CAN, 17 or 21 in CAN FD), a format check and an ACK slot; a receiver's controller discards a frame that fails and the sender's controller sends it again. That repairs most corruption at the frame, which is why ISO-TP has no checksum. What can still reach Link: (1) a frame whose corruption the CRC does not see. The Hamming distance of 6 of the 15-bit CRC holds for the bits the CRC covers, but the receiver removes stuff bits before it checks, and a corruption that makes it take a stuff bit for a data bit, or the reverse, is not covered; in the worst case two flipped bits can pass (from memory of the literature on CAN; the stuff count and the fixed stuff bits of CAN FD were added for this). The probability is small and not zero. (2) A change inside the node after the controller took the frame (a RAM or DMA fault, a driver or queue bug). (3) A frame from a node that uses the identifier by mistake or is not a Link node: its CRC is right and authenticates nothing. ISO-TP adds checks of another kind: the length in the SF or FF and the 4-bit sequence number of the CFs. They find a CF that is lost, repeated or out of turn, and any loss that leaves the unit short, even the loss of exactly 16 consecutive CFs (the sequence number is right again, the unit is 112 bytes short at F = 8, and the reception ends by N_Cr). They do not see a changed byte, a whole unit that is lost, or an SF that is repeated. Nothing in ISO-TP guards the content, and a REQUEST whose argument was changed by (1) or (2) would reach its handler with the wrong argument: section 7.6 says at most once, and nothing about what it ran with. So the binding does not claim integrity: it reports integrity false and Link adds the trailer of section 4.3 (section 4.2). It cannot be switched off and it is not optional, because it is a property of the binding, the same at both ends and not negotiated (section 4.1): a node with the trailer and a node without it never open a link, and neither says why (every unit fails step 3 of section 3.5, counted CRC). The cost is 4 bytes in each unit, at most one more CF (a final ACK with its trailer is 7 bytes, still one classic frame). The benefit is that a changed byte is found (section 4.3), and that the two nonces make the CRC of a unit differ from one session to the next, so that a unit of an older session, still on its way or kept by a controller, cannot pass for one of this session.

**Facts: ordered, yes, by construction.** One unit is on its way in a direction at a time, so units cannot overtake each other; the frames of one unit leave in order because the engine keeps one frame of its identifier in the port (above); frames are received in the order they were on the bus. The two directions need no order between them (section 2). A port that is given more than one frame at a time must keep frames of one identifier in order, and says so (api.md section 7.4).

**Facts: reliable, no, and why.** The ACK slot of a CAN frame is set by any node that received the frame without error: not by the peer in particular, and not by the peer's software. A frame can be acknowledged and still lost to its peer: the peer's acceptance filter did not pass it; the peer's receive queue overflowed (an overrun: the controller drops the frame and tells the node, if at all, by a flag or a counter); the peer was in bus-off or stopped while another node set the ACK; the peer's engine had no buffer. The sender is told of none of this: the flow control checks only that a peer answered the first frame, and nothing confirms the last CF or an SF. The controller's automatic retransmission repeats a frame until some node acknowledges it, or until the controller is stopped by bus-off; it is not delivery of the unit, and the engine never repeats a unit itself (above). So the binding MUST NOT set RELIABLE (section 4.1), and Link uses progress ACKs, the fragment window and the shorter ack timeout (section 6). One-shot mode (no automatic retransmission) changes none of this and is not used. Section 1 says a binding never discards a unit it asked for: the ISO-TP engine is the stack of this binding. A unit that the core has returned waits in the binding until the engine is idle; once its first frame has been handed to the port, a failure of the transfer (N_As, N_Bs, OVFLW, WAIT) is a loss on the way, counted, as is a unit that a broker took in section 4.7.

**Transport up, down and the errors of the bus.** The port has four states (api.md section 7.4): ERROR_ACTIVE (below 128 error counts; ESP-IDF and Zephyr name a warning level at 96, which is the same state here), ERROR_PASSIVE (128 and above), BUS_OFF (256 and above: the controller takes no part in the bus), and STOPPED (the application or the platform stopped the controller). The limits are those that ESP-IDF's twai_types.h and Zephyr's can.h state; they agree with the CAN specification as remembered.

- Transport up: the application started the link, the port is neither STOPPED nor BUS_OFF, and the identifiers are set. It is reported to Link at once, with the unit size U. Nothing of the peer is part of it: the peer is present when its HELLOs arrive and the handshake of section 8.2 completes, as over UDP and MQTT.
- Error passive does not take the transport down: the node still sends and receives, a busy or noisy bus puts nodes there, and a node alone on the bus is error passive for ever. The binding counts it (CAN_PASSIVE) and tells the application.
- Transport down: BUS_OFF; STOPPED; a failure that the port reports (a SocketCAN interface that goes down, an adapter that is pulled out); or the application closes the link. At once the binding ends its transfer and its reception, drops the partial unit and every unit that is complete and not yet handed over, tells the port to abort every queued frame, and empties the port's receive queue before the next transport up (a unit must not outlive its connection, as in section 4.7). The state is then CLOSED and the session is lost with the cause TRANSPORT_DOWN (sections 8.3 and 8.7): every open call fails with UNAVAILABLE and nothing is replayed (section 7.6 item 5).
- An overrun that the port reports is the loss of frames that were not seen. It is counted (CAN_RX_OVERRUN) and is not a transport down: the unit that was being received ends by its sequence number or its length, and Link repairs it. A node that overruns announces a larger STmin or a smaller BS.
- Recovery: the controller leaves BUS_OFF by itself, after the 128 occurrences of 11 consecutive recessive bits that the CAN specification asks for (from memory), or when the binding asks the port to recover (the ESP-IDF TWAI driver has twai_node_recover, and Zephyr has a manual recovery mode). The node is then error active and the binding reports a new transport up; every transport up is a new session with a new nonce (section 8.2). When the binding has to ask, it waits at least 1 s before the first request and doubles the wait at each further bus-off that follows with no frame of the peer received in between, up to 60 s, as section 4.7 does for a connection. A port that recovers by itself gives the binding no say, and the binding does not hold it back.

The cases (section 7.6):

| Event | The node that sees it | The peer |
|---|---|---|
| This node goes bus-off, then recovers | Transport down at once: the session is lost (TRANSPORT_DOWN), calls fail UNAVAILABLE, nothing is replayed. After the recovery: transport up, a new nonce, a HELLO | Not told: no frame of this node is on the bus meanwhile. It keeps its session until its retries end (RETRIES, section 8.7) or the HELLO of the returning node arrives; that HELLO has a new nonce and does not echo the peer's nonce, so it is answered (section 8.2 step 2b), and the answer echoes the new nonce and loses the old session (PEER_RESTART, step 2a) |
| The peer goes bus-off | Nothing: its frames stop. Other nodes may still set the ACK for this node's frames, so no error shows. The retries of an acknowledged message end the session (section 8.7) | as the row above, for the node that went bus-off |
| The bus is cut or short-circuited | Errors, then error passive, then bus-off, as each node sends: both are down | the same |
| This node is alone on the bus (no node sets the ACK) | Error passive; every frame it sends ends by N_As, so a HELLO is a failed unit every time; the HELLO schedule (section 8.2) goes on | not present |
| A node restarts and loses its RAM | A new session with a new nonce (section 8.1). A reception under way at the peer is ended by the first SF or FF of the restart (the rule above) | the first row, for the node that restarted |

**Functional and broadcast addressing: refused in v1.** ISO-TP has functional addressing (one request to all nodes: single frames only and no flow control) and a frame on any identifier is heard by every node. No link uses a functional identifier, and no node sends a Link unit on one. A link has one peer (section 2), and the ACKs of section 6 are for one peer: a frame sent to many nodes would be answered by many or by none. A frame on the fixed form with the target type 0xDB is ignored and counted (CAN_BAD_FRAME). Sending a publish to many nodes is the business of a layer above Link; v1 has none.

**Security: none of its own.** CAN has no sender authentication (the identifier, and an address inside it, is claimed by whoever sends it), no confidentiality and no replay protection, and a node on the bus can read every frame, send any frame, fill the bus, and send another node to bus-off by corrupting its frames (an attack that is published; from memory). Link's own protection (section 10) is end to end and does not depend on the bus: a protected session needs a usable size of 41, so a unit of 45, which every unit size of 45 or more gives. It stops reading, forging and replaying and not the denial of service that the bus allows (section 10.5). On a classic bus its cost in frames is large: a final ACK of 3 bytes inside a SEALED packet (21 bytes, section 3.7) and with its trailer is 28 bytes, which is an FF, four CFs and an FC, six frames in place of one; with FD frames of 64 bytes it is one SF. That is computed from the layouts above and not measured. Without section 10, any node that can send on the bus can pose as the peer.

**Limits that this binding adds (section 13).**

| Limit | Value |
|---|---|
| unit size | 24 to 65535 (packet 20 to 65531), default 244; 4096 or more uses the escape of the first frame |
| frame data length | classic 8; FD 8, 12, 16, 20, 24, 32, 48 and 64 |
| identifier | 11 or 29 bits; two for each link |
| timeouts | N_As, N_Ar, N_Bs and N_Cr 1000 ms each; WFTmax 3 at a sender, no WAIT sent |
| flow control announced | BS 0 to 255; STmin 0 to 127 ms in whole milliseconds |
| hand-over | 1 to 64 complete received units waiting for Link, default 1 where Link takes at once, otherwise 4 |
| frames of one unit (FF and CFs; the FC of the peer is one more), classic | 1 for a unit of 7 bytes or less; 35 for 244 (1 FF and 34 CFs); 586 for 4095; 9363 for 65535 (the escape) |
| bus-off recovery wait | at least 1 s, doubled to 60 s, when the binding has to ask |

**Alternatives that were rejected (informative).**

| Alternative | Why not |
|---|---|
| Link fragments straight into CAN frames, no ISO-TP | a packet is at least 20 bytes (section 4.2) and a classic frame holds 8, so it would be a new fragmentation with its own sequence, length check and flow control: that is ISO-TP. The tools of CAN also know ISO-TP (candump, can-utils and the dissector of Wireshark; from memory), so a link can be read on a bus with them |
| CANopen SDO | an exchange between a client and a server on an object dictionary, with fixed identifiers of 0x600 and 0x580 plus a node number from 1 to 127 (from memory). Link is symmetric and payload-blind and has no dictionary; it would be an adapter and a second addressing scheme |
| SAE J1939 transport (TP.CM and TP.DT, BAM and CMDT) | 29-bit only, classic only, at most 1785 bytes (255 packets of 7; from memory), tied to PGNs and address claiming. ISO-TP's fixed normal addressing already uses the same identifier layout where a J1939 bus is the setting |
| The ISO-TP of a platform (Zephyr isotp, Linux can-isotp) | a first frame during a reception is dropped by Zephyr's (above); the TWAI driver headers read have no ISO-TP; one engine on a port with a simulated bus is tested the same way everywhere |
| No CRC trailer (integrity yes) | the first draft of this section. Rejected: a corruption that passes the frame CRC reaches a handler (above), and the cost is 4 bytes |
| An optional CRC trailer | a link whose two ends differ never opens, and says nothing |
| A WAIT from a Link receiver | the sender is held for 1000 ms per WAIT, and ten of them are longer than setup_timeout |
| ISO-TP extended or mixed addressing | one data byte in every frame, for an address that a pair does not need |
| An engine that repeats a failed unit | a copy that overlaps the first is a duplicate in flight, and Link already repeats |

**Time of one unit (informative; computed, not measured).** One unit of 244 bytes (a packet of 240 and the trailer), classic frames with 11-bit identifiers, no padding, one FC of 3 bytes after the FF, BS 0, STmin 0, the bus otherwise idle, the 3-bit intermission counted, and no time for the receiver to answer the FF or for the sender between two frames. A classic frame with n data bytes has 47 + 8n bits without stuff bits (67 + 8n with 29-bit identifiers) and at most floor((33 + 8n) / 4) more with stuff bits (floor((53 + 8n) / 4) with 29-bit). The formulas are from memory of ISO 11898-1 and were not checked against its text.

| Bus | Frames | Bits, no stuffing, worst case | 125 kbit/s | 500 kbit/s |
|---|---|---|---|---|
| classic, 11-bit identifiers | FF, FC, 34 CFs (34 x 7 + 6 = 244) | 3956, 4810 | 31.6 ms, 38.5 ms | 7.9 ms, 9.6 ms |
| classic, 29-bit identifiers | the same | 4676, 5710 | 37.4 ms, 45.7 ms | 9.4 ms, 11.4 ms |
| CAN FD, 64-byte frames, arbitration 500 kbit/s, data 2 Mbit/s | FF (62 bytes), FC, 3 CFs (63, 63, 56 and filled to 64) | not counted with stuff bits | not used | 1.42 ms in all (334 microseconds for each 64-byte frame, 87.5 for the FC) |

For FD each frame has 17 bits of arbitration and 13 of end at the arbitration rate and the rest at the data rate: for 64 bytes 1 + 4 + 512 + 4 stuff count and 27 of CRC with fixed stuff bits, for the FC of 3 bytes 1 + 4 + 24 + 4 and 22. An STmin of 1 ms makes the 34 CFs take at least 33 ms between the first and the last whatever the bit rate: at 500 kbit/s STmin, and not the bus, sets the time. The unit of 4095 bytes takes 521 ms (nominal) to 634 ms (worst case) at 125 kbit/s and 130 to 158 ms at 500 kbit/s; the largest, 65535 bytes, 8.3 s at 125 kbit/s and 2.1 s at 500 kbit/s (nominal).

**Sources, and what was not checked (informative).** Checked against files on the machine of the author: Zephyr 4.5.1, subsys/canbus/isotp/isotp.c, isotp_internal.h and Kconfig, and include/zephyr/canbus/isotp.h (the PCI types, the length byte of an FD single frame, the 12-bit length of the first frame and its 32-bit escape above 4095, the sequence number that starts at 1 and its 4 bits, the FC layout and the three flow statuses, the STmin ranges and the 127 ms for a reserved value, the fill byte `CC`, the four timeouts with 1000 ms, WFTmax 10, the valid frame lengths, the fixed addressing layout, the abort of a reception by an unexpected frame, the end of a reception by a CF of the wrong length (ISOTP_N_ERROR in process_cf), the SF form by frame length with the escape only above 8 bytes (process_ff_sf) and the FF of at least 8 bytes (ISOTP_FF_DL_MIN)); Zephyr's include/zephyr/drivers/can.h (one frame at a time for one identifier, the states and their counts, one-shot mode, retransmission by default); ESP-IDF 6.1.0, components/esp_driver_twai/include/esp_twai.h, esp_twai_types.h and esp_twai_onchip.h, components/esp_hal_twai/include/hal/twai_types.h and components/soc/esp32s3/include/soc/soc_caps.h (the states and counts, the retry setting, the filters, the frame header with its FD fields, twai_node_recover, one controller and one mask filter on the ESP32-S3, and no FD flag for it). **From memory and not checked against any text, because ISO 15765-2 and ISO 11898-1 are not on the machine and nothing was downloaded:** that the SF forms of the standard follow the frame data length (4-bit length up to 8 bytes, the escape above), and that an escape SF with a length of 7 or less is valid; that the standard's four timeouts are 1000 ms (Zephyr's Kconfig says so; the standard was not read); the start of N_Bs at the confirmation of a frame (this section's rule, Zephyr starts it earlier); that the standard has a receiver restart on an SF or an FF (this section says so whatever the standard says); the target address types 0xDA and 0xDB and the priority 6 of normal fixed addressing; the error counter limits and the bus-off recovery of 128 times 11 recessive bits; the CRC degrees and the weakness of the 15-bit CRC with stuff bits; the frame formats and every bit count of the table of times, the CAN FD ones above all (the fixed stuff bits of the CRC field, the stuff count, which bits run at the data rate); the meaning of the ACK slot; the behaviour of a classic controller that sees an FD frame; the standard's functional addressing; AUTOSAR's padding rule; CANopen SDO, SAE J1939-21 and the attack on error handling. Nothing in this section was run: no frame was sent and no controller was used.

**Vectors (informative).** The binding defines no bytes of Link's wire beyond the CRC trailer of section 4.3 and the unit size: Link on it is Link with boundaries 1, integrity 0, ordered 1 and reliable 0, no frame. No link line of the existing files has exactly these four settings (checked by a search of the link lines; reliable=0 with integrity=0 and ordered=1 does not occur, and integrity=0 with reliable=1 does), so a few generated link cases for the combination are due: the HELLO with RELIABLE 0, the CRC trailer on every packet, the packet size as the unit minus 4, and the progress ACKs in use. Beyond that no file of Link cases is needed for the wire. A file `can.linkvec` of function cases, with no link, in the style of frame.linkvec, would hold: the split of a unit into frames and the join of frames into a unit, classic and FD (an SF of 1 and of 7 bytes and, in FD, of 8 and of 62; the first FF length, one above the SF limit; 4095, the longest 12-bit length, and 4096, the first with the escape, and 65535; the sequence number across 15 to 0; the last CF at each FD frame length, 9 to 12 filled to 12 and so on; a unit joined from frames that another stack filled to 8 bytes); every refusal of the join (a skipped CF, a repeated CF, the loss of 16 CFs that leaves a short unit, a CF first, an SF of length 0 or one too long for its frame, an FF whose length fits an SF, an FF with the escape and 4095 or less, a PCI type of 4 to 15, an FC with the status 3); the STmin codes (0, 127, 128, 240, 241, 249, 250 and 255) as milliseconds, rounded microseconds or 127 ms; and the identifiers of the fixed form for given P, TA and SA, and the identifier that a receiver accepts. The file is vectors/pending/can.linkvec, of thirteen functions with no link and no time (docs/vectors.md describes them; tools/check_vectors.sh checks their syntax), and no runner reads it yet; it holds more than the list above (the refused settings, the order in which a frame is judged, the WAITs). The state machine (the four timeouts, the sending of CFs by BS and STmin, the restart on an SF or an FF, overrun, bus-off; not the count of WAITs, which the function can_fc_seq holds) needs time and frames, for which the format has no step: each runtime tests it on the simulated bus of api.md section 7.4.

## 5. Channels, sequence numbers and sending order

### 5.1 Channels

A channel (0..15, the high nibble of byte 1) is an independent ordered flow in each direction with its own sequence state. Channel 0 is Link's control channel (section 8.5); 1..15 are for the application. Lower number means higher priority. The number of channels a runtime supports is a compile-time number (section 13) and is not negotiated. A DATA packet on a channel the receiver does not have is answered UNSUPPORTED without touching any state and without consuming a seq (counted NO_CHANNEL only, section 3.6); without ACKREQ it is dropped silently (NO_CHANNEL). In ESTABLISHED and OPEN the channel is checked first, before the state. An ACK for a channel this side does not have is dropped silently (NO_CHANNEL). The answer for an absent channel uses one global pending place (channel, seq); a newer one replaces it before it is sent. So at most one such answer is pending, not one per packet received; no other state is kept.

### 5.2 Two sequence spaces

Per channel and per direction there are two sequence spaces, both 8 bits, both starting at 0 in every session: one for ACKREQ messages, one for best-effort messages. The ACKREQ flag says which space the seq byte belongs to. A sender gives each new message the next number of its space, modulo 256, when the message is accepted into a transmit slot; a message built from a call entry (section 7.7) gets its number when it is taken. Retransmissions repeat the seq. A message that is dropped before any of its packets was taken (a REQUEST that is cancelled or expires while it is still queued, section 7.4; an ITEM or RITEM of a call that ends, section 7.7) does not consume its seq: next_ack is set back, so the next acknowledged message of the channel carries that seq.

State per channel and direction:

| Side | Variable | Meaning |
|---|---|---|
| sender | next_ack, next_be | next seq of each space |
| sender | in-flight acknowledged message (at most one) | section 6.1 |
| receiver | expected | next acknowledged seq |
| receiver | last_status, finished | status of the last finished acknowledged message; whether one exists in this session |
| receiver | last_be, have_be | last accepted best-effort seq, and whether any |
| receiver | pending final ACK, pending progress ACK | flags, not queues (section 5.3) |

**Best-effort receiver.** The rule is applied to a whole packet or a first fragment. The message is stale if have_be is true and (last_be - seq) mod 256 < 16 (the same seq, or one of the 15 before it): drop silently (STALE_SEQ). Otherwise accept it and set last_be = seq and have_be = true, whatever happens to the message afterwards (a refusal, a missing slot); the one exception is a BAD_FRAGMENT drop (section 5.4 step 6), which touches nothing. An accepted seq (whole packet or first fragment) frees the best-effort slot that the channel holds for another seq: the sender has moved on. BE_STALE_WINDOW = 16 is fixed in v1. Consequences: a burst loss of any length heals within at most 16 messages, because only the 16 values up to last_be are refused; a copy that is reordered by 16 or more messages of the same channel is taken as new, and it moves last_be back, so copies of the messages after it are accepted once more. A continuation fragment is not checked against last_be: it is matched by (channel, ACKREQ, seq) against the slot (section 6.2).

**Acknowledged receiver.** Let d = (seq - expected) mod 256.

| d | Meaning | Action |
|---|---|---|
| 0 | the current message | process it (section 5.4). When it finishes with a final status: last_status = status, finished = true, expected = expected + 1 mod 256, mark a final ACK pending. |
| 255 | a copy of the message just finished (any fragment or whole packet) | if finished: mark the final ACK for last_status pending (seq = expected - 1), deliver nothing. If not finished (nothing completed yet in this session): drop silently (STALE_SEQ). |
| 1..127 (ahead), 128..254 (old) | not expected | drop silently (STALE_SEQ) |

STALE_SEQ is counted for every DATA packet that is not the current message: the best-effort stale case and every acknowledged d other than 0, the d = 255 copy that gets its final ACK repeated included. A d = 255 copy only counts STALE_SEQ: the message is not judged again (section 3.6). The window is 1, far below 128, so the three cases never overlap. A copy of a DATA or ACK packet is safe while fewer than 255 newer acknowledged messages of the same channel and direction were finished after the message it belongs to (for an ACK: the message it acknowledges); BUSY resends are messages and count. At 255 a DATA copy has d = 0 and is taken as the current message. Copies from an older session are stopped by the ordered transport or by the CRC prefix, up to the collision of section 4.3.

### 5.3 Pending ACKs

At most one final ACK and one progress ACK are pending per channel. A final ACK supersedes a progress ACK: a final ACK for the channel clears the pending progress ACK. The final ACK is built when it is sent, from state: channel, last_status and seq = expected - 1. A pending progress ACK stores its seq and offset when it is marked, and a later mark overwrites them: it carries channel, status 0, the slot's seq and its next_offset. The answer for an absent channel (section 5.1) is one more global place, not per channel. One received packet marks at most one ACK, so it causes at most one packet in reply: a HELLO or an ACK, never larger than 18 bytes.

### 5.4 Processing the current message, in order

A message is judged twice. At admission (the whole packet, or the first fragment of the current message) the checks below run in this order, and their answers are given at once. At completion (the whole packet, or the last fragment) the application's own answer is given.

At admission:

1. Channel: a channel this side does not have is handled by section 5.1.
2. ACKREQ: on channels 1..15 REQUEST, REPLY and CANCEL MUST have ACKREQ, and so MUST ITEM, END, RITEM, GRANT and RGRANT at a side whose own stream_window is 1 or more. At a side with stream_window 0 the kinds 4 to 8 are unknown kinds, as before streaming existed: this rule does not look at them and step 4 handles them, a best-effort one too (no ACK is sent; it is counted REFUSED_UNSUPPORTED). On channel 0 SETUP, PING and SECURE (section 8.5) MUST have ACKREQ and CLOSE MUST NOT; a best-effort fragment on channel 0 (first or continuation) is not allowed. A violation: drop silently (PROTOCOL); no seq rule runs. This check precedes section 5.2.
3. State: channel 0 needs ESTABLISHED or OPEN. Channels 1..15 need that this side has processed the peer's SETUP with status OK ("receive-ready"); otherwise answer NOT_OPEN. A side accepts application messages from that moment on, even if its own SETUP is not acknowledged yet, and sends application messages only in OPEN. The peer is OPEN only after this side acknowledged the peer's SETUP, so a correct peer never gets NOT_OPEN; NOT_OPEN is the answer before that point.
4. Kind: an unknown or reserved kind or control opcode (the kinds 4 to 8 too, with or without ACKREQ, when this side's stream_window is 0, section 7.7), or a second SETUP (section 8.5): answer UNSUPPORTED.
5. Message header (section 7.1): any error (truncated header, bad or non-minimal varint, a field outside its range of section 7.1, CANCEL, END, GRANT or RGRANT with payload, a first fragment with no payload byte after its header): answer MALFORMED. These are not BAD_VARINT or TRUNCATED.
6. After step 5: a first fragment whose payload is longer than total_len: drop silently (BAD_FRAGMENT); no sequence state is touched (section 3.5 step 5).
7. Size: payload length (whole) or total_len (fragmented) above own max_message, or above 64 on channel 0: answer TOO_LARGE. Channel 0 is limited by 64 only, never by max_message.
8. PUBLISH and REQUEST: an id outside 32..31+m (section 9.3): answer UNKNOWN_ID. REQUEST: a call_id already open on this side (reserved, HANDLING or REPLYING): answer MALFORMED; no free callee entry: answer BUSY; otherwise the entry is reserved at once. ITEM, END, RITEM, GRANT and RGRANT: the call_id is looked up in the table that section 7.1 names for the kind. No open entry (in the table of served calls: the entry is not HANDLING; in the table of issued calls: the call is not open, or is cancelling, completed or Replied): answer OK and deliver nothing; this is the normal race of a call that has ended. An ITEM after the END of its call, a second END, and an ITEM or RITEM outside the window (section 7.7): answer MALFORMED. An answer given at admission, OK included, ends the message: its seq is consumed, no slot is taken, and the later fragments of a fragmented message are copies (d = 255, section 5.2).
9. Fragmented: take a slot (section 6.2); none free: answer BUSY. A FRAG packet that is complete in itself needs no slot (section 6.2).

At completion the message is delivered (section 7.3) and the application's own answer is given; the answer is the return value of the delivery call (the results are listed in section 7.3), and Link never defers a final ACK. On channel 0 the opcode's own check runs now (the PING length, the SETUP TLVs: section 8.5). The callee deadline starts at delivery (section 7.4). A reserved callee entry is freed when the message is answered with anything but OK (also when that answer is given to a first fragment of the slot's seq, which frees the slot with it), when its slot times out or is freed by a whole message of its key (section 6.2), and when the session is lost.

Continuation fragments (offset > 0) are not admitted again: of steps 1 to 9 only step 1 applies to them and, on channel 0, the ban of step 2 on a best-effort fragment. A continuation is matched to its slot (section 6.2) and its kind nibble is not looked at; with no slot it is answered BUSY (acknowledged) or dropped (NO_SLOT) in every state in which DATA is processed, also while this side is not yet receive-ready (no NOT_OPEN answer).

A FRAG packet at offset 0 that carries the seq of an open slot of its key runs steps 1 to 6 like any first fragment: an unknown kind is answered UNSUPPORTED and a header error MALFORMED (for an acknowledged message that answer ends the message of that seq and frees the slot, section 6.2), and step 6 drops it. After step 6: if its payload is shorter than total_len it is a repeat of the first fragment, whatever its total_len and its bytes are: it is compared with nothing in the slot, the slot keeps the total_len and the bytes it holds, and the packet is not admitted again (steps 7 to 9 do not run, so not even a total_len above max_message is answered TOO_LARGE; section 6.2, row "slot, offset = 0"); if its payload length equals total_len it is complete in itself (section 6.2, row 1) and steps 7 to 9 run.

### 5.5 Which packet is sent next

Each call that asks for a packet returns at most one, chosen in this order:

1. A queued local CLOSE (section 8.5).
2. A pending HELLO.
3. Pending ACKs, ordered by channel, lowest first; within a channel the final ACK before the progress ACK. The global answer for an absent channel (section 5.1) takes its place by its channel number, as a final ACK.
4. DATA of the lowest-numbered channel that has a packet ready. The two sequence spaces of a channel are independent senders; each sends its messages in the order they were accepted, one at a time. When several packets of one channel are ready: (a) a due retransmission of the acknowledged message in flight, (b) the next packet of the best-effort message, (c) the next first-pass packet of the acknowledged message. A packet is ready only if the window of section 6.1 allows it. A message built from a call entry (a CANCEL, a GRANT, an RGRANT or an END) needs no transmit slot; how it takes the channel's in-flight position is section 7.4. When several of them wait for one channel, the first to go is a CANCEL, then the grants (GRANT and RGRANT), then an END; between calls the order is not specified (section 7.7).

What the core may return in each state:

| State | May be returned |
|---|---|
| CLOSED (also until a local CLOSE is taken, section 8.1) | only the queued local CLOSE |
| HELLO | HELLO |
| ESTABLISHED | HELLO, ACKs, DATA of channel 0 |
| OPEN | everything |

So a best-effort reading on the same channel as an acknowledged transfer also waits for one packet only. A ready packet of a higher-priority channel is returned after a pending HELLO and the pending ACKs (at most two per channel), and its message needs a free transmit slot. Strict priority can starve a low channel; that is intended.

Transmit slots and reassembly slots are each one pool shared by channels 1..15, not one pool per channel. Two transfers on two channels can therefore hold both default transmit slots, and a third message then gets WOULD_BLOCK whatever its priority. The remedy is to size the pools for the number of concurrent fragmented or acknowledged messages.

## 6. Fragments, acknowledgements, reliability

### 6.1 Sender

A message is whole if 3 + header + payload fits in the packet size S of section 4.2, otherwise it is cut into fragments. The first fragment has control, channel|kind, seq, offset 0, total_len, the whole message header, and as many payload bytes as fit (at least 1; the largest first-fragment header is 14 bytes and S >= 20). Each later fragment has control, channel|kind, seq, the offset varint, and as many payload bytes as fit. A sender SHOULD fill every packet but the last; the examples and vectors assume it. The offset of a fragment decides the length of its offset field, so the amount of payload per fragment depends on the offset (section 16, X6).

Best effort: send the packets once; nothing is kept after the last one is taken.

Acknowledged: at most ONE acknowledged message in flight per channel and direction (message window 1 in v1). It is kept in its transmit slot until the final ACK; a CANCEL, an END, a GRANT and an RGRANT are the exception: each is kept in its call entry (sections 7.4 and 7.7). Variables: acked_offset (0 at the start), next_offset, sent_end (the highest end offset taken in this transfer; never lowered; it bounds the progress ACKs the sender accepts), retries (0), timeout (initial ack_timeout). When progress ACKs are in use (not both sides RELIABLE), at most W fragments may be outstanding, where W is the peer's frag_window and outstanding means fragments whose end offset is in (acked_offset, next_offset]; a timeout sets next_offset = acked_offset and so empties the window. When both sides are RELIABLE there is no limit, acked_offset stays 0, and a retransmission repeats the message from offset 0.

**frag_window on a transport that does not keep order (informative; a note that changes no rule and no vector).** frag_window is a local setting of the side that sends it in its HELLO (sections 3.4 and 13); no rule derives it from the transport facts of section 2, so a binding whose fact "ordered" is false offers the default unless the application sets another value. The window of section 6.1 is the one the peer offered, and it is in use whenever the transport does not set RELIABLE (a transport that is not ordered never does, section 3.4). With W above 1 a later fragment can reach the receiver before the first fragment of its message, because the transport does not keep order (section 6.8). The receiver has no slot and answers that continuation fragment with final ACK BUSY, in every mode (section 6.2). The sender sends the message again by section 6.6, and each such BUSY costs one of the 8 resends. A message is sent at most 9 times, so a chain of BUSY answers can end it with RESOURCE_EXHAUSTED (sections 6.6 and 7.5) although the peer is there. A REPLY has no completion (section 6.6): when it ends this way the callee frees its entry, nothing is reported, and the call ends only at the deadline of its caller with DEADLINE_EXCEEDED (section 7.4). A side on such a transport that cannot afford this SHOULD offer frag_window 1: one fragment is then outstanding at a time, so no later fragment can overtake the first, at the cost of one fragment per round trip. The wire behaviour is unchanged.

### 6.2 Receiver slots

A slot is keyed by (channel, ACKREQ) and holds seq, the parsed message header, total_len, next_offset, a progress count and a timer. At most one slot per key. The slots of channels 1..15 are one pool shared by all of them, a fixed number (section 13), each with a caller-supplied buffer of max_message bytes. Channel 0 has one slot of its own with a 64-byte buffer, outside the pool, so application traffic cannot block control. Whole messages need no slot. ACKREQ and channel MUST be the same in every fragment of a message. A slot matches a packet only when channel, ACKREQ and seq are all equal; otherwise the packet is treated as having no slot. A whole current message that arrives while a slot holds the same key frees the slot and is processed as a whole message, also when admission refuses it (a FRAG complete in itself is a whole message): the answer is the refusal, and the slot is freed all the same. The slot is also freed when a first fragment that carries the slot's seq is refused at step 4 or 5 of section 5.4.

For a DATA packet with FRAG that passed the sequence rules (current message; best effort: a first fragment accepted by section 5.2, or a continuation), find the slot that matches it. The rows for a repeat, a duplicate and a gap apply to acknowledged messages; best effort is given in the Action column:

| Situation | Action |
|---|---|
| offset = 0 and payload length = total_len | the message is complete in one packet: no slot; it is processed and delivered like a whole message (a slot of the same key is freed). A FRAG packet at offset 0 with the seq of an open slot: section 5.4, after the list of steps |
| no slot, offset = 0 | steps 1 to 8 of section 5.4 have run for this packet; if none refused it, take a slot (step 9), copy, next_offset = length, progress count = 1 |
| slot, offset = 0 (a repeat of the first fragment: section 5.4, after the list of steps) | drop the data (STALE_SEQ); progress ACK with next_offset if in use. Best effort: not reached, section 5.2 has dropped it (STALE_SEQ) |
| slot, offset = next_offset | if offset + length > total_len: drop silently (BAD_FRAGMENT). Otherwise copy and advance; when next_offset = total_len deliver (section 5.4, completion), free the slot, answer with the result |
| slot, offset < next_offset (duplicate) | a fragment with offset < next_offset is a duplicate even if it extends beyond next_offset: drop the data (STALE_SEQ); progress ACK with next_offset if in use. Best effort: dropped (STALE_SEQ), the slot stays |
| slot, offset > next_offset (gap) | drop the data (GAP); progress ACK with next_offset if in use. Best effort: the slot is freed and the data dropped (GAP); later fragments of the message find no slot (NO_SLOT) |
| no slot, offset > 0 | acknowledged (d = 0): final ACK BUSY (below); best effort: drop silently (NO_SLOT) |

Progress ACKs are "in use" when not both sides are RELIABLE; otherwise none is sent, not even for a duplicate or a gap. In use, one is sent after every ceil(own frag_window / 2) accepted fragments of the message, and on every duplicate and gap, never for the fragment that completes the message (that gets the final ACK), and never for a best-effort message. The fragment counter starts at 1 with the first fragment and is reset to 0 by every progress ACK sent, whatever caused it.

A missing slot is answered with BUSY, in every mode (also when both sides are RELIABLE): an acknowledged continuation fragment of the current message (d = 0, offset > 0) for which no slot exists is answered with final ACK BUSY and counted REFUSED_BUSY (section 3.6). The seq is consumed like every final status; later fragments of that message have d = 255 (section 5.2) and repeat the BUSY ACK (one pending ACK). The sender sends the message again by the BUSY rule of section 6.6. This covers: the first fragment was lost and a later one arrived first; the slot was freed by the reassembly timeout; the slot was never taken. A retransmitted first fragment (offset 0) of the current message with no slot simply takes a slot as usual (second row of the table). The reason: one rule for both modes. When progress ACKs are in use, a transfer on a low channel that was starved for longer than the peer's reassembly timeout restarts after 100 ms instead of sending the rest blind. When both sides are RELIABLE, the sender's timer (2000 ms) fires before the receiver's reassembly timeout (3000 ms) and the sender repeats from offset 0, so a starved transfer does not normally meet a missing slot there (walk-through "Reassembly timeout against a retransmission"); the answer is then seen after a lost or overtaken first fragment.

The reassembly timeout (3000 ms, local) of a slot restarts on every fragment of the slot's message that reaches the slot: accepted, duplicate or gap, a repeat of the first fragment and a best-effort continuation duplicate included. A fragment that is dropped without reaching the slot does not restart it: a BAD_FRAGMENT, and a best-effort first fragment that is stale (section 5.2 drops it before the slot is looked at). A slot for which no such fragment arrived for that time is freed silently by the timer before the next packet is processed (section 1); the timer does not consume the seq. A retransmitted first fragment then takes a new slot; a later fragment is answered BUSY (above). A message larger than the buffer is never stored.

### 6.3 ACKs at the sender

| Packet | Condition | Action |
|---|---|---|
| final ACK | seq equals the in-flight message on that channel, and a packet of it was taken (a message that waits for its first packet, a resend after BUSY included, matches nothing) | complete the message with the status. OK frees the slot and reports OK. BUSY: section 6.6. Any other status completes the message and frees its entry (a REPLY, CANCEL, END, GRANT or RGRANT too) and is reported at once (for a stream message: section 7.7) |
| final ACK | no match | drop silently (UNSOLICITED_ACK) |
| progress ACK | both sides RELIABLE | drop silently (UNSOLICITED_ACK) |
| progress ACK | message not fragmented or not in flight, or seq differs | drop silently (UNSOLICITED_ACK) |
| progress ACK | offset > sent_end, or offset >= total_len | drop silently (BAD_ACK) |
| progress ACK | acked_offset < offset <= sent_end, offset < total_len | advance: acked_offset = offset (next_offset is raised to it if lower); retries = 0; timeout = initial; arm the timer again (section 6.4) |
| progress ACK | offset <= acked_offset | ignore (a repeat or a stale copy): no action, nothing is counted, the timer decides (this prevents a storm of repeats) |

ACKs are matched by channel and seq only. A copy of a final ACK that arrives when the same seq is in flight again on that channel (the 256th newer message) completes that message with the old status, although the message may be lost; a late copy of a progress ACK can advance acked_offset of that later message if its offset is in range. Link does not detect either; the bound of section 5.2 is the condition. Inside one message a late progress ACK is harmless (the "ignore" row). Copies from an older session are stopped as in section 5.2.

A progress ACK only ever advances. The receiver never sends a progress ACK with offset 0 (a missing slot is answered with final ACK BUSY, section 6.2); one that arrives is malformed (BAD_VARINT, section 3.3).

### 6.4 Timers expiring

The retransmission timer is armed (with the current timeout) every time a packet of the in-flight message is taken, retransmissions included, and again on every progress ACK that advances acked_offset. It is stopped only by the final ACK or by session loss. On expiry: if retries is already at the limit the session is lost (reason RETRIES, section 8.7); otherwise retries + 1, timeout = min(2 x timeout, cap), next_offset = acked_offset (a whole message: the same packet again, byte for byte). In a protected session a packet that is sent again is sealed again with a new counter (section 3.7); a SECURE message is sent again as the same bytes (section 10.3). The cap is the one of the mode in section 6.5 (3200 ms, 8000 ms when both sides are RELIABLE), but never below the initial ack_timeout: a configured ack_timeout above the cap stays as it is and does not shrink. After an expiry the timer is armed again only when the next packet of the message is taken, so a channel that is starved after an expiry spends at most one retry per starvation. An ACK that advances acked_offset resets retries and timeout. There is no way to skip a message inside a session, so exhausted retries end the session (section 8.7).

### 6.5 Timers and who owns them

| Timer | Default | Cap, count | Owner | Notes |
|---|---|---|---|---|
| HELLO repeat | 500 ms, doubled after each timer-driven send | 4000 ms | session layer, local | schedule and restarts: section 8.2 |
| Stray-packet HELLO limit | 100 ms | one per 100 ms | session layer, local | a stray-caused HELLO is sent only if 100 ms or more have passed since the last stray-caused HELLO was taken (exactly 100 ms is allowed), the same test as the session HELLO limit; the first stray-caused HELLO of a state HELLO is sent at once; counts stray-caused sends only |
| Session HELLO limit | 100 ms | one per 100 ms | session layer, local | in ESTABLISHED and OPEN; the rule is "HELLO rate" in section 8.2 |
| ack_timeout, progress ACKs in use | 400 ms | cap 3200 ms, but not below a configured ack_timeout (section 6.4); 5 retransmissions | the sender, local | not negotiated; section 6.4 |
| ack_timeout, both RELIABLE | 2000 ms | cap 8000 ms, but not below a configured ack_timeout (section 6.4); 2 retransmissions | the sender, local | section 6.4 |
| BUSY resend delay | 100 ms, doubled | cap 3200 ms; 8 resends | the sender, local | counted from the BUSY ACK; section 6.6 |
| Reassembly timeout | 3000 ms | none | the receiver, local | per slot; section 6.2 |
| setup_timeout | 10000 ms | one | session layer, local | from ESTABLISHED until OPEN; stopped by a refusal of a SETUP (section 8.6), not by a refusal of a SECURE message: after that refusal the session is lost at the timeout and the side starts again (section 8.6). It is shorter than the retry budget of an acknowledged message (400 + 800 + 1600 + 3200 + 3200 + 3200 = 12400 ms with progress ACKs in use; 2000 + 4000 + 8000 = 14000 ms when both are RELIABLE), so a SETUP that cannot get through ends by SETUP_TIMEOUT first; both lead to the same restart (section 8.7) |
| Call deadline | in the REQUEST | 1..2097151 ms | caller (from issuing) and callee (from delivery) | section 7.4 |
| Keep-alive | none | | | Link v1 has no keep-alive; a dead peer is found by retry exhaustion of an acknowledged message or by an application PING |

Only max_packet, max_message, frag_window and RELIABLE are exchanged. Every timer above is a local setting. Due timers run in the order of section 1.

### 6.6 BUSY

A final ACK BUSY consumed the seq. The sender keeps its transmit slot and its channel position while it waits (state BusyWait holds the slot; the channel still returns WOULD_BLOCK). A message in BusyWait holds no seq: the BUSY consumed the old one, and the resend gets its seq when it is queued. The sender sends the same message again as a NEW message (next seq, same content; for a REQUEST the deadline field is the time remaining when the first packet of the new message is taken) after 100 ms, then 200, 400, ... up to 3200 ms. Each delay counts from the BUSY ACK. A message is sent at most 9 times (the first send and 8 resends). A BUSY for the 9th send ends the message: the entry and the slot are freed, and the completion is reported where the message has one: an acknowledged publish, a PING or a REQUEST completes with RESOURCE_EXHAUSTED (section 7.5); an ITEM, END or RGRANT ends its call in the same way, and an RITEM or GRANT is reported by STREAM_FAILED (section 7.7). An END, a GRANT and an RGRANT are built again when they are taken, so a grant that is sent again carries the limit of that moment. A SETUP, a REPLY and a CANCEL have no completion, so for them nothing is reported (the SETUP: section 8.5). This applies to every acknowledged message, and to a BUSY that answers a continuation fragment with no slot (section 6.2): it costs one of the 8 resends.

### 6.7 Backpressure

A send call returns WOULD_BLOCK when the channel already has an acknowledged message in flight (acknowledged send only; a message in BusyWait counts, and so does a call that was cancelled, section 7.4, and so does a message built from a call entry that waits for the position, section 7.7), or no transmit slot is free, or the send is an ITEM or an RITEM and its stream has no credit (sent equals limit, section 7.7). "Can send": the link has one flag. A send call that returns WOULD_BLOCK sets it. When it is set and a transmit slot, a channel's in-flight position or an entry of the issued-call table becomes free, or a grant raises the limit of a stream (section 7.7), CAN_SEND is reported once and the flag is cleared; the event has no argument. CAN_SEND is a hint: it says that something was freed, not that the next send will be accepted; a send made after it can return WOULD_BLOCK again (a waiting CANCEL takes a freed position before CAN_SEND is reported, section 7.4), which sets the flag again. A session loss clears the flag without the event. When the same step also completes a message or a call, the completion is reported first. A call is rejected locally, sending nothing, with: NOT_OPEN (state is not OPEN, except channel 0 messages in ESTABLISHED), UNSUPPORTED (a send of an ITEM, END or RITEM while the stream_window of either side is 0, section 7.7), TOO_LARGE (payload above min(peer max_message, own transmit slot size); on channel 0 above 64), UNKNOWN_ID (the local result for every id that section 9.3 rejects locally, id 0 and ids above 16383 included), NO_CODEC (no common codec for a message with a non-empty payload). A channel this side does not have, and a call deadline outside 1..2097151, are invalid arguments; a full table of issued calls is WOULD_BLOCK. When several local rejections apply to one send call, the first of this order is the result: invalid argument; NOT_OPEN; UNSUPPORTED; UNKNOWN_ID; TOO_LARGE; NO_CODEC; WOULD_BLOCK. For reply() the order is: invalid argument (a status above 16); "no such call" (NOT_FOUND, section 7.4); NOT_OPEN; TOO_LARGE; NO_CODEC; WOULD_BLOCK (a reply names no id, so there is no UNKNOWN_ID). For the sends of an item, an END and an RITEM, which name a call and no id (item() and end() name a call of the table of issued calls, ritem() a call of the table of served calls; a call id that is open only in the other table is "no such call", NOT_FOUND, section 7.4), the order is: invalid argument (an item or a second END after the END of its call included); "no such call" (NOT_FOUND, section 7.4: the call is not open at this side); NOT_OPEN; UNSUPPORTED; TOO_LARGE; NO_CODEC (an item with a non-empty payload, section 9.2); WOULD_BLOCK. Best-effort messages also wait in a transmit slot until all their packets are taken. Channel 0 has its own transmit buffer (section 13) so that SETUP and PING cannot be blocked.

### 6.8 Loss, duplicate, reorder, stop, too large

| Case | Result |
|---|---|
| Lost best-effort packet | the message is lost |
| Lost fragment of a best-effort message | the next fragment is a gap: the slot is freed and it is dropped (GAP); later fragments find no slot (NO_SLOT) |
| Slot freed by the reassembly timeout | the next acknowledged continuation fragment gets final ACK BUSY (section 6.2) |
| First fragment lost, or the first two fragments swapped on an unordered binding (acknowledged) | no slot: the continuation fragment gets final ACK BUSY (section 6.2) |
| Lost acknowledged data or lost ACK | retransmission after ack_timeout; the d = 255 rule repeats the ACK |
| Duplicate | dropped by seq or by offset; for an acknowledged message the ACK is repeated |
| Reorder | out-of-order fragments are dropped; acknowledged: sent again from the last acknowledged offset; best effort: the message is lost |
| Peer stops in the middle | receiver: the slot times out; sender: retries, then the session is lost |
| Message above the receive buffer | answer TOO_LARGE; nothing is stored. A correct sender never sends it because it knows max_message |

## 7. Messages and calls

### 7.1 Kinds and message headers

The kind nibble on channels 1..15:

| Kind | Name | Sent by | Message header | Payload | Looked up at the receiver in |
|---|---|---|---|---|---|
| 0 | PUBLISH | either side | id: varint, 1..2 bytes, 1..16383 | the message | |
| 1 | REQUEST | caller | id (as above), call_id u16, deadline_ms varint 1..3 bytes (1..2097151, mandatory) | the request | creates an entry of the table of served calls |
| 2 | REPLY | callee | call_id u16, status u8 | the response when status is 0, else optional error detail | issued calls |
| 3 | CANCEL | caller | call_id u16 | none | served calls |
| 4 | ITEM | caller | call_id u16 | one message of the request stream | served calls |
| 5 | END | caller | call_id u16 | none | served calls |
| 6 | RITEM | callee | call_id u16 | one message of the reply stream | issued calls |
| 7 | GRANT | callee | call_id u16, limit u8 | none | issued calls |
| 8 | RGRANT | caller | call_id u16, limit u8 | none | served calls |
| 9..15 | reserved | | | | a receiver answers UNSUPPORTED |

REQUEST, REPLY, CANCEL, ITEM, END, RITEM, GRANT and RGRANT MUST be sent with ACKREQ (section 5.4 step 2). The messages of a call MUST travel on the channel of its REQUEST: the order of its messages, and the rule that a late item cannot meet a reused call_id, rest on window 1 of that one channel (section 6.1). A receiver does not check the channel (section 7.3): a call is identified by call_id alone, in the table that the last column names. Any error in a message header is MALFORMED (section 5.4). call_id is 1..65535 in every kind that has one; call_id 0 is a header error (MALFORMED, section 5.4 step 5). A CANCEL, an END, a GRANT and an RGRANT have no payload: a payload byte is MALFORMED, and none of them is ever fragmented (a first fragment whose header is one of them is MALFORMED, because it would need a payload byte). A REPLY status of 17..255 is reserved: a receiver reports it as UNKNOWN (2).

An item has no header beyond call_id: an ITEM or RITEM packet has 5 header bytes, so 15 payload bytes fit a 20-byte packet; an END has 5 header bytes and no payload, a GRANT or RGRANT 6.

Why five kinds and not one: each side numbers its own calls from 1 and keeps two tables (section 7.4), so a call_id alone does not say which table is meant when items go both ways. A kind for each direction costs no byte per item, where a direction byte would cost one on every item; DATA flag bits 2 and 3 stay reserved (section 3.2). REQUEST, REPLY and CANCEL keep their bytes and their meaning. Streaming calls are section 7.7.

### 7.2 Topics and ids

One id space for topics and methods. A side's table is a list of n entries; the entry at position p (1..n) has id p + 31. Static ids are 32..12287. Ids 1..31 and 12288..16383 are reserved for session aliases (section 11); 0 is invalid. Topics come from resource names (proposal 0024): the text subject is formed at the gateway from the resource pattern and the device identity; on the wire only the id travels. There is no subscribe message in v1: a publisher publishes when its application says so; a receiver with no subscriber answers NO_HANDLER (ACKREQ) or drops (best effort). Control opcodes are reserved for subscribe and unsubscribe.

### 7.3 Delivery of each kind

| Kind | At the receiver |
|---|---|
| PUBLISH | admission: section 5.4 step 8. Completion: a retired id: UNKNOWN_ID; no subscriber: NO_HANDLER; the subscriber may refuse now: BUSY; else deliver, OK |
| REQUEST | admission: section 5.4 step 8 (the entry is reserved at once). Completion: a retired id: UNKNOWN_ID; no handler: NO_HANDLER; the handler refuses now: BUSY (the entry is freed); else the entry becomes HANDLING, its deadline starts, deliver, OK. A reply() made inside the handler, and a REQUEST that is served before this side is OPEN: below the table |
| REPLY | call_id open at the caller and not cancelled: deliver, complete the call (while a message of the call is still in flight the entry moves to Replied, section 7.4). Otherwise (unknown, completed, cancelled, Replied): drop the message but answer OK, so that the replier stops retrying. The channel is not checked. |
| CANCEL | a valid CANCEL is answered OK, whatever its channel. If the call is HANDLING: tell the handler (CALL_CANCELLED, section 8.7), free the entry, send no REPLY. If a REPLY was already accepted for sending, or the call is unknown: nothing else. |
| ITEM | admission: section 5.4 step 8 (no open entry: OK, nothing delivered; after the END of the call, or outside the window: MALFORMED). Completion: deliver the item to the application with the call id; the delivery result is the final status (the results below; no handler for the items of that call: NO_HANDLER) |
| END | admission: as ITEM. Completion: tell the handler that the request stream is complete (REQUEST_END, argument: the call id); OK |
| RITEM | as ITEM, at the caller |
| GRANT, RGRANT | admission: as ITEM, without the END and window checks. Completion: update the limit (section 7.7); OK |

If reply() for the call was accepted before the handler returned, the handler's result is ignored: the final status is OK and the entry is REPLYING; a result other than OK is counted as HANDLER_BAD_RESULT (section 3.6).

A REQUEST can reach the handler of a side that is receive-ready and not yet OPEN (its own SETUP is not acknowledged yet, section 5.4 step 3). A reply() made then returns NOT_OPEN (section 6.7), the entry stays HANDLING and its deadline runs, and the application replies again after the event OPEN. Only the event OPEN, or the loss of the session with the cause SETUP_TIMEOUT, ends this wait; that it normally lasts about one retransmission of the SETUP is an estimate, not a bound.

The results a handler may give are OK, BUSY, NO_HANDLER, UNKNOWN_ID, UNSUPPORTED and MALFORMED. Any other result is answered MALFORMED and counted in HANDLER_BAD_RESULT and in REFUSED_MALFORMED (it is a refused message like any other, section 3.6). The same list holds for the delivery of an item. The END of a request stream is reported to the handler as the event REQUEST_END and is always answered OK.

While a served call is REPLYING (a reply was accepted), an ITEM, END or RGRANT for it is dropped and answered OK (section 5.4 step 8). RITEMs that were accepted before the reply are sent before the REPLY: a channel sends one acknowledged message at a time, in the order of acceptance (section 6.1).

### 7.4 Calls

Call ids: the caller numbers calls with a u16 counter that starts at 1 in every session, skips 0 and skips the id of every entry still in the table of issued calls: open, cancelling, or Replied (a message of the call is not yet acknowledged). A caller MUST NOT reuse an id within its longest deadline plus the retry time of a REPLY (the callee keeps the call open, in REPLYING, until the REPLY has its final ACK); with the counter that means not issuing 65536 calls in that time. Each side keeps two tables of open calls, each with a compile-time size (section 13): calls it has issued, and calls it is serving. A call id is looked up in one table only: item() and end() name a call of the table of issued calls, ritem() one of the table of served calls, and cancel() and consume(caller) the table of issued calls, reply() and consume(callee) the table of served calls. An id that is open only in the other table is "no such call" (NOT_FOUND); the two tables are not one number space.

Deadline: relative, in milliseconds. The deadline field of a REQUEST is the time remaining when the first packet of the REQUEST is taken, also for a resend after BUSY. A call is issued when it is accepted into a transmit slot; it can wait there only for the scheduler of section 5.5, never for another acknowledged message of its channel (that is WOULD_BLOCK). The caller counts the deadline from the moment it issues the call (a call that waited for the scheduler carries a smaller field than the application gave), the callee from the moment the REQUEST is delivered. At expiry the caller completes the call with DEADLINE_EXCEEDED and cancels as below. The rule about late replies is on accepting, not on the wire: after the deadline the callee frees the entry, tells the handler (CALL_EXPIRED, section 8.7), and a later reply() fails locally (below); a reply accepted before the deadline is sent and retransmitted until its final ACK, whatever the clock says. A reply() on an entry that was freed (by a CANCEL, by the deadline, or because it was already answered) fails locally with "no such call"; the specification does not name different results for the three causes.

Replied: a REPLY that arrives while a message of the call is still in flight (the REQUEST; in a streaming call also an ITEM, END or RGRANT) completes the call and moves the entry to Replied (invisible to the application). The final ACK of that message (any status; BUSY too, with no resend) or session loss frees it; a deadline expiry does nothing there, and cancel() returns "no such call" (the call is complete); another REPLY is handled by section 7.3.

Cancel: the caller completes the call locally with CANCELLED at once and marks the entry CANCELLING (invisible to the application). cancel() on a call that never existed, is completed, is in Replied, or was freed returns "no such call"; cancel() on a call that is already in Cancelling returns OK and has no effect. A deadline that expires does the same with DEADLINE_EXCEEDED. The messages of the call that are queued with no packet taken (an ITEM in its transmit slot, an END, a pending RGRANT) are dropped and their seq is given back (section 5.2); a stream message that waits for a BUSY resend is dropped (section 6.6); section 7.7.

A cancelled call needs a CANCEL when a packet of its REQUEST was taken and the REQUEST did not end with a final ACK other than OK: the REQUEST is in flight, or its final ACK was OK and no REPLY has come. It needs none when its REQUEST is still queued with no packet taken (it is dropped with its entry, and its seq is given back, section 5.2), when its REQUEST waits for a BUSY resend (dropped; no seq changes, section 6.6), when its final ACK was not OK (the callee has no call; BUSY included, also when that ACK arrives after the cancel), and in Replied. A stream message of the call that waits for a BUSY resend does not remove the need: the callee has the call.

The CANCEL is built from the call entry and needs no transmit slot. It uses the channel's in-flight position for acknowledged messages (window 1). It takes that position when it is free; it reserves it when another message of the channel holds it (a message of the call itself, that is its REQUEST or in a streaming call an ITEM, END or RGRANT, or another message): the CANCEL is then next in line, the position does not become free in between, and no send of the application can take it first. When a message of the call holds the position, the position passes to the CANCEL at that message's final ACK OK. At any other status: for the REQUEST the entry is freed, no CANCEL is sent, and the position is free (CAN_SEND, section 6.7); for an ITEM, END or RGRANT the callee has the call, so the position passes to the CANCEL all the same (a BUSY is not answered by a resend, because the call is cancelled). A CANCEL that takes or reserves the position does so before the completion is reported, so a send on that channel made inside the CANCELLED or DEADLINE_EXCEEDED completion callback returns WOULD_BLOCK. A waiting CANCEL takes a freed position before CAN_SEND is reported; when several CANCELs wait for the same channel, their order is not specified.

From the moment a call that needs a CANCEL is cancelled until its CANCEL has its final ACK or the entry is freed without one, acknowledged application sends on that channel return WOULD_BLOCK (section 6.7): before the CANCEL is taken, by this rule; afterwards, because the CANCEL is the channel's in-flight acknowledged message (BusyWait included). The CANCEL goes on the same channel after the transfer of the message that holds the position ends (window 1); when that message is the REQUEST, only when it got the final ACK OK. While that ACK is pending the CANCEL waits for it. The entry is freed when the CANCEL has its final ACK (any status but BUSY; BUSY follows section 6.6) or the session is lost. A REPLY that crossed the CANCEL: section 7.3.

The REPLY is an ordinary acknowledged message of the callee, kept in its transmit slot until its final ACK. The callee frees its entry when the REPLY has a final ACK of any status but BUSY (BUSY follows section 6.6, which also frees the entry after the last resend), or the session is lost.

### 7.5 What the caller sees without a REPLY

| Event at the caller | Completes the call with |
|---|---|
| final ACK UNKNOWN_ID or NO_HANDLER | UNIMPLEMENTED |
| final ACK BUSY after the 8 resends | RESOURCE_EXHAUSTED |
| final ACK TOO_LARGE or MALFORMED | INVALID_ARGUMENT |
| final ACK 8..15 (reserved) | INTERNAL |
| final ACK NOT_OPEN | FAILED_PRECONDITION |
| final ACK UNSUPPORTED | UNIMPLEMENTED |
| deadline expired | DEADLINE_EXCEEDED |
| cancel by the application | CANCELLED |
| session lost | UNAVAILABLE |

An acknowledged publish maps its final statuses by the same table (OK completes it with OK); so does a PING; so does a stream message of a call (section 7.7). Status 8 is AUTH only as the answer to a SECURE message (section 3.3); it is never the answer to a message that has a completion, so for those it is a reserved status like 9..15 and the row above applies. A call never completes with UNAUTHENTICATED because of a final ACK.

Status numbers in a REPLY are those of google.rpc.Code: 0 OK, 1 CANCELLED, 2 UNKNOWN, 3 INVALID_ARGUMENT, 4 DEADLINE_EXCEEDED, 5 NOT_FOUND, 6 ALREADY_EXISTS, 7 PERMISSION_DENIED, 8 RESOURCE_EXHAUSTED, 9 FAILED_PRECONDITION, 10 ABORTED, 11 OUT_OF_RANGE, 12 UNIMPLEMENTED, 13 INTERNAL, 14 UNAVAILABLE, 15 DATA_LOSS, 16 UNAUTHENTICATED.

### 7.6 The guarantee, exactly

1. Within a session a REQUEST is delivered to the handler at most once: repeats are answered by the d = 255 rule and never delivered.
2. The REPLY is an acknowledged message: when it is lost, Link sends the stored reply again; the handler does not run again.
3. Link never sends a REQUEST again in a new session.
4. So the handler runs at most once per call, always. It ran exactly once if the caller received a REPLY. If the caller got DEADLINE_EXCEEDED, CANCELLED or UNAVAILABLE, the handler ran zero or one times and Link cannot say which.
5. This holds across a restart of either peer: a restart is a new session, open calls fail with UNAVAILABLE, and nothing is replayed. An application that retries after UNAVAILABLE can cause a second run; that is the application's decision (the kiln fact aip.idempotent says when it is safe). A deep sleep that loses the RAM and starts the clock again is such a restart: a new session, a new nonce (section 8.1: random, or a counter that survives the restart), and nothing carried over. What the clock must do through a sleep that keeps the RAM, what each platform reads, and what Link's timers do when the clock jumps forward after one, is in api.md section 7.1 (The clock through sleep); no rule of this specification is added for it.
6. The same holds for acknowledged publishes: at most once always; exactly once when the sender sees final ACK OK; unknown when the session is lost first. A best-effort publish arrives zero or one time, except for a copy reordered by 16 or more messages of the same channel (section 5.2).
7. Items. An item (ITEM or RITEM) is an acknowledged message: within a session it is delivered at most once and in order within its stream, and exactly once when its sender sees final ACK OK. One case is the exception: an item that reaches a receiver whose call has ended is answered OK and not delivered (section 5.4 step 8); its sender learns of the end from the REPLY, the CANCEL, the deadline or the loss of the session. Every RITEM that is delivered is delivered before the REPLY. When the session is lost, the application cannot know whether the last item without a final ACK was delivered, and nothing is replayed in the next session (section 7.7).

Conditions: the stale-copy bound of section 5.2 holds (it covers DATA and ACK copies); on a CRC binding, no packet of an older session passes the CRC by the collision of section 4.3; both peers follow this specification; no attacker injects packets (section 10).

### 7.7 Streaming calls

A streaming call is a call (section 7.4) in which a side also sends items. The ITEMs of the caller, closed by one END, are the request stream; the RITEMs of the callee are the reply stream. The kinds and their headers are in section 7.1. Every call, streaming or not, begins with one REQUEST and ends with one REPLY, a CANCEL, its deadline or the loss of the session. The core does not know method classes: a unary call is a call in which nobody sends an item.

**Window.** W is the stream_window of a side (HELLO capabilities, section 3.4), 0..15. 0: this side has no streaming. 1..15: the number of items of one stream that this side accepts beyond those it has consumed. The peer's W is one of the peer sizes of section 8.1 and is frozen at ESTABLISHED. Streaming is usable in a session when both sides sent W >= 1. When it is not usable, a local send of an ITEM, an END or an RITEM is rejected UNSUPPORTED (section 6.7) and nothing is sent; a typed layer refuses a call to a streaming method in the same way before it sends the REQUEST (the core cannot: it does not know method classes). A side with W = 0 treats the kinds 4 to 8 as unknown kinds: it answers them UNSUPPORTED (section 5.4 step 4), and a best-effort one, which the ACKREQ rule of step 2 does not look at, gets no ACK and is counted REFUSED_UNSUPPORTED; a sender that ignored W sees that answer as a failure (below). HELLO and SETUP get no new byte. A window above 15 would need a SETUP TLV, which adds 3 bytes to a SETUP that fills one 20-byte packet already; 15 items are enough, because each item may be as large as max_message.

**Credit.** Each stream direction of a call has a sender and a receiver. For the request stream the sender is the caller and the limit travels in GRANT (callee to caller); for the reply stream the sender is the callee and the limit travels in RGRANT (caller to callee). The call entry of each side keeps the counters of the end it plays. All counters are u8, modulo 256.

| End | Counter | Meaning | Starts at |
|---|---|---|---|
| sender | sent | items accepted by send calls | 0 |
| sender | limit | the count that sent may reach | the receiver's W (known from its HELLO) |
| receiver | received | items delivered and answered OK | 0 |
| receiver | consumed | items the application has taken | 0 |
| receiver | granted | the limit of the last grant built, or the initial limit | the receiver's own W |

1. A sender may send an item only while sent != limit; an accepted item adds 1 to sent. With no credit the send call returns WOULD_BLOCK (section 6.7). END, GRANT, RGRANT, CANCEL and REPLY need no credit.
2. An item is consumed only when the application says so, by the API call consume(call, n); the core never consumes at delivery, not even when the item handler returns OK. A typed layer above the core MAY call consume() for the application (for example when a collector has taken the item). The receiver's current limit is (consumed + W) mod 256, with its own W. consume() returns, in this order: INVALID_ARGUMENT when n is 0; NOT_FOUND ("no such call", section 7.4) when the call is not open at this side, an entry in Replied, Cancelling or REPLYING counting as not open as for cancel() (nothing changes and no grant is built: the rows "no effect" of sections 14.4 and 14.5); INVALID_ARGUMENT when n is larger than received - consumed; otherwise OK, and consumed is raised by n.
3. Each time consumed changes, the receiver tests: when (current limit - granted) mod 256 >= ceil(W / 2), a grant is pending for the call.
4. A pending grant is built when it is taken, from the call entry. It carries the current limit of that moment, and granted becomes that value. So newer credit replaces a grant that is not yet taken, as a pending ACK is replaced (section 5.3).
5. On receipt of a GRANT (at the caller) or an RGRANT (at the callee) with the value v: when (v - sent) mod 256 <= 15 (the largest W), limit = v; any other value is ignored (a value in range that is below the limit lowers it; a correct receiver never sends one, because its limit only grows). Both cases are answered OK. A grant raises the limit when (v - sent) mod 256 is larger than (limit - sent) mod 256 before it is applied; a raise is one of the events of section 6.7 that report CAN_SEND when the flag of that section is set, and a grant that does not raise the limit (a repeat, or a value that is ignored) reports nothing.
6. An ITEM or RITEM that reaches admission when received == granted is outside the window: MALFORMED (section 5.4 step 8), nothing stored. A correct sender never sends one.

A grant is an acknowledged message, so none is lost or duplicated inside a session, and a cumulative value makes a repeat harmless. Rejected: (a) no credit, only BUSY and the resend of section 6.6: no cost while the receiver keeps up, but a slow receiver costs a full resend of every item at 100 to 3200 ms steps and the stream dies at the 9th send; Link never defers a final ACK (section 5.4), so there is no other way to hold a sender back. (b) Additive grants: they need a running delta and merge less easily than "the newest limit". (c) Credit in bytes: the cost of the receiver is a slot of max_message, so the item is the unit.

**END and the entry-built messages.** END closes the request stream. It is sent once, after the last ITEM: it waits for the channel's position behind the ITEM, so it is never ahead of it. An ITEM or a second END sent after END is an invalid argument at its sender, and at its receiver it is MALFORMED (section 5.4 step 8). END, GRANT and RGRANT are built from the call entry when they are taken and need no transmit slot, like a CANCEL. They take the channel's in-flight position for acknowledged messages when it is free and reserve it when another message holds it; the rules of section 7.4 for a CANCEL apply, with "the message of the call that holds the position" (a REQUEST, ITEM, RITEM, END, GRANT or RGRANT) where they say "the REQUEST". So an END or a grant that is queued while the position is free is returned by the next call that asks for bytes, exactly as a CANCEL is (pending ACKs go first, section 5.5); the call does not answer "nothing to send" while it waits. While such a message waits for a channel, an acknowledged send of the application on that channel returns WOULD_BLOCK. The order among those that wait is in section 5.5: a CANCEL, then the grants, then an END. An ITEM or RITEM is an ordinary message in a transmit slot; so is the REPLY.

Grants, END, CANCEL and REPLY never need credit, so the protocol cannot wait on credit for ever. Two applications that each wait to send before they consume can still block each other; this holds for any windowed stream. A stream holds its channel's in-flight position while an item is in flight, so other acknowledged messages of that channel wait (WOULD_BLOCK): a long stream SHOULD have a channel of its own.

**Queued sends and credit.** The core queues no refused send (section 6.7); a layer above it that does MUST NOT hold a send of another call behind a send that waits for stream credit: only the later sends of the same call (its ITEMs and END, or its RITEMs and REPLY) wait for it. A send that was refused for the channel or for a slot may hold the channel. Why (informative): with one stream in each direction on one channel, an ITEM that waited for credit held an RITEM of the other call, which had credit, and each end held a send that the other end waited for, so both waited for ever with nothing in flight and no timer.

**Convention for typed layers and generated code (MUST, so that two generators agree).**

| Method | REQUEST payload | Messages after the REQUEST | REPLY |
|---|---|---|---|
| single request, single reply | the request | none; no END | the response |
| request stream, single reply | none | every request message as an ITEM, then END | the response |
| single request, reply stream | the request | every reply message as an RITEM; no END | no payload when its status is 0 |
| request stream, reply stream | none | every request message as an ITEM, then END; every reply message as an RITEM | no payload when its status is 0 |

**Failure of a stream message at its sender.** A final status other than OK for an ITEM, END, RITEM, GRANT or RGRANT (a BUSY only after the 9th send, section 6.6):

- At the caller (ITEM, END, RGRANT): the call completes with the status of the table of section 7.5 and is cancelled as section 7.4 says (a CANCEL is sent when section 7.4 says one is needed).
- At the callee (RITEM, GRANT): the application is told STREAM_FAILED (arguments: the call id and the status of section 7.5). The entry stays HANDLING and the application decides, normally with a reply() that carries that status. Link sends no REPLY of its own.

Only the sender acts; the side that gave the refusal does nothing more. A side with W = 0 gives UNSUPPORTED to the kinds 4 to 8, so a sender that ignored W ends its call with UNIMPLEMENTED.

**Cancel and deadline.** Cancel is section 7.4, with these additions. The messages of the call that are queued with no packet taken (at the caller: an ITEM in its transmit slot, an END, a pending RGRANT) are dropped and their seq is given back (section 5.2). A stream message in flight ends by its final ACK of any status (a BUSY is not answered by a resend, because the call is cancelled), and then the CANCEL goes. A message of the call that waits for a BUSY resend is dropped too; it holds no seq. At the callee a CANCEL frees the entry (CALL_CANCELLED, section 7.3); its RITEMs with no packet taken or waiting for a BUSY resend and its pending GRANT are dropped in the same way, and an RITEM or GRANT in flight ends by its final ACK of any status with no report and no resend. The deadline_ms of the REQUEST covers the whole call with its streams, at both ends, exactly as for a call without streams (section 7.4): at expiry the messages are dropped as for a cancel. The limit of 2097151 ms stays, because a larger value would need a 4-byte varint, which today's receivers answer MALFORMED. A longer job is several calls.

**REPLY.** The REPLY is the final status of the call, as before. When it arrives, the caller completes the call and drops its ITEM, END and RGRANT with no packet taken as on a cancel; when one of its messages has a packet in flight, the entry becomes Replied (section 7.4) until that message has its final ACK. A REPLY with status 0 and no payload ends a reply stream (the convention above); a REPLY with another status ends the call with that status, and the items that were delivered stay delivered. At the callee, once reply() was accepted the entry is REPLYING and the request stream is over for it (section 7.3).

**Session lost** (section 8.7): every open call fails with UNAVAILABLE at the caller and is freed at the callee, its streams with it. Link resumes nothing in the next session: the counters of a stream exist only in a call, and a call exists only in a session. The guarantee for items is section 7.6.

**Memory.** A receiver holds at most W unconsumed items of one stream, W <= 15, each at most max_message bytes. Where they are held is the business of the application or of the typed layer: the C core hands each item to a callback and stores none, so streaming adds no buffer to the core, only the counters in the call entries (section 13).

**Events** (section 8.7): REQUEST_END (the call id), STREAM_FAILED (the call id and the status of section 7.5), and CAN_SEND when a grant raises a limit (section 6.7).

**An update (informative).** Nothing in Link is specific to an update. An updater sends chunks as the ITEMs of a request-stream call, each chunk carrying its own offset in the application message. The device consumes a chunk when it is written, so the grant follows the write and the host never outruns the flash. A lost session ends the call with UNAVAILABLE; the updater asks the device for its stored offset and starts a new call there. A call lasts 2097151 ms at most; a longer transfer is several calls.

## 8. Session

### 8.1 State

| Variable | Meaning |
|---|---|
| state | CLOSED, HELLO, ESTABLISHED, OPEN |
| my_nonce | u32 from the caller, never 0, new for every session attempt; the rules are below the table |
| peer_nonce | u32 or unknown |
| peer sizes | max_packet, max_message, frag_window, RELIABLE, SECURE, stream_window, names_count of the peer's last valid HELLO; frozen at the moment the state becomes ESTABLISHED |
| setup_acked, setup_rcvd | my SETUP has final ACK OK; the peer's SETUP was processed OK (setup_rcvd makes this side receive-ready, section 5.4) |
| setup_refused | my SETUP was answered UNSUPPORTED, MALFORMED or TOO_LARGE, or this side answered the peer's SETUP with one of these three (section 8.6) |
| agreed | version, codec per direction, agreed id count m, names_ok, schema_ok (section 9); streaming usable (both stream_window values are at least 1, section 3.4) |
| mode | off or required: local configuration that does not change during a session; a build without security is off (section 10.2) |
| keyed | this side holds its two cipher keys, its send counter and its replay window (section 3.7); set at Split, cleared when the session is lost and when secure_refused is set (section 8.6) |
| secure_refused | a SECURE message was answered UNSUPPORTED, UNKNOWN_ID, MALFORMED, AUTH or TOO_LARGE, this side answered the peer's SECURE message with one of these, or the unit floor, the own key or the crypto interface of section 10.3 failed (section 8.6); it does not stop setup_timeout; a side with it is not keyed, and it answers every later SECURE message UNSUPPORTED (sections 8.6 and 10.3) |

**Choosing my_nonce.** The first nonce comes with transport up and is the caller's. A new my_nonce MUST differ from the nonce this side used in its previous attempt and from the peer nonce last seen, when one is held. The peer nonce last seen is the one the core holds at that moment: a nonce picked by a session loss or by step 2(a) meets the peer nonce of the session that ends (the entry into state HELLO then clears it); in state HELLO it is the peer nonce recorded since the entry; when none is held (before a peer HELLO is recorded, or at transport up from CLOSED) there is nothing to compare with, and only the other two rules apply. Random if the platform can; a platform without a random source MUST use a counter that survives a restart. For a later attempt the core asks its nonce source once. When the source gives 0, the previous own nonce, or the peer nonce last seen, the core uses the previous own nonce plus 1 and adds 1 again while the value is still one of those three. The addition is on u32: FFFFFFFF + 1 wraps to 0, which is forbidden, so 1 follows.

There are four states. "closing" is not a fifth: it is the short time between a local close and the moment the CLOSE is taken; the state reported is CLOSED and the only packet that can be returned is that CLOSE (section 8.5).

A device that repeats its nonce after a restart is not detected as restarted by HELLO: the peer takes its HELLO for a repeat (section 8.2 step 4) and keeps its old sequence numbers, slots and calls, and old packets pass the CRC. The two sides then disagree until SETUP_TIMEOUT or RETRIES ends the session; the next attempt uses a new nonce.

### 8.2 HELLO rules (symmetric; there is no initiator)

- Transport up (state CLOSED): pick my_nonce, peer_nonce = unknown, state HELLO, send a HELLO now, then again after 500 ms, 1000, 2000, 4000, 4000, ... for as long as the state is HELLO. The interval counts from the moment the HELLO is taken. While a schedule-driven HELLO is pending and not yet taken, the repeat timer has no deadline; the next interval starts when that HELLO is taken. A HELLO that only the reply rule or the stray rule asked for leaves the repeat timer and its deadline as they are, while it is pending and after it is taken.
- The repeat schedule restarts (HELLO sent now, next after 500 ms) on every entry into state HELLO. Every entry into state HELLO also sets peer_nonce to unknown, after a session loss too, so the next HELLO has echo_nonce 0 until step 3 records a peer nonce. Only timer-driven sends double the interval. A HELLO sent on entering ESTABLISHED does not touch the schedule, and neither does one of the reply rule or the stray rule (previous item) or the replacement of the nonce in state HELLO (step 1).
- A HELLO is built at the moment it is taken: E = 1 if the state is ESTABLISHED or OPEN, else 0; echo_nonce = peer_nonce if known, else 0. At most one HELLO is pending; "send a HELLO" sets that flag. The one HELLO that is taken counts for every cause that asked for it while it was pending (repeat schedule, reply rule, stray rule). A stray packet that arrives while a HELLO is already pending asks for it as well when the stray limit allows; the HELLO then taken is also the last stray-caused HELLO for the 100 ms limit.
- HELLO contents. A HELLO is built when it is taken, but only E and echo_nonce come from state: bytes 1 and 10 to 17 are the same in every HELLO of one nonce (section 3.4), which is what lets the handshake of section 10.3 bind them.
- HELLO rate. On entering ESTABLISHED a side always sends one HELLO (E = 1), whatever the E of the HELLO that got it there. In ESTABLISHED and OPEN, after that HELLO, a HELLO asked for by the reply rule or by step 2(b) is sent only if at least 100 ms have passed since the last HELLO was taken; otherwise it is not sent (not delayed). In state HELLO, replies are not limited; stray-caused sends keep their own limit (section 6.5). So a flood of HELLOs costs at most one HELLO per 100 ms in a session.
- On a valid HELLO (and not in CLOSED), steps 1 to 5 run in this order (step 1 applies in every state):
  1. Own nonce: if the HELLO's my_nonce equals my own my_nonce, drop it (BAD_HELLO) and send nothing for it; this test runs before the restart test of step 2. In state HELLO the nonce is also replaced (section 8.1); the new one is carried by the next timer-driven HELLO: no HELLO is sent at once. A reflecting or loop-back link must not sustain itself: a HELLO sent for a reflected HELLO would be reflected again. Stop.
  2. Restart test: if the state is ESTABLISHED or OPEN and the HELLO's my_nonce differs from peer_nonce:
     (a) its echo_nonce equals my_nonce: the peer restarted. Lose the session (section 8.7: everything in flight fails), pick a new my_nonce, peer_nonce = unknown, state HELLO. Continue with step 3 as in state HELLO.
     (b) otherwise (a stale HELLO of an older attempt, or a peer that has not seen my nonce yet): keep the session, record nothing, send a HELLO (it carries E = 1, my nonce and the echo of the current peer_nonce), subject to the HELLO rate above. Stop.
     A peer that really restarted answers that HELLO with one that echoes my nonce (its reply rule), which is case (a): one more round trip. A HELLO that does not echo my nonce never resets a session. A reordered old HELLO that already echoes my current nonce cannot be told from a restart and does reset the session; this needs an unordered binding and a peer that restarted its handshake while this side kept its nonce; the cost is one handshake.
  3. If the state is HELLO: version check: agreed = min(my highest, peer highest). If agreed < max(my lowest, peer lowest), the peers are incompatible: record that peer nonce as incompatible (one value, the latest, is enough; it is forgotten at every entry into state HELLO; peer_nonce is not set by it, so the echo is 0 unless a compatible nonce is held), tell the application once per such nonce, send one HELLO in reply only the first time this nonce is seen, and never become ESTABLISHED with it. That single reply is an ordinary HELLO built when taken; it is not counted by any 100 ms limit and the repeat schedule is not changed; later HELLOs with the same nonce get no reply. Stop. Otherwise record peer_nonce and the peer sizes; a HELLO with another nonce simply overwrites peer_nonce (the real peer's next HELLO overwrites it again). If echo_nonce equals my nonce: state ESTABLISHED, freeze sizes, start setup_timeout (section 8.6), queue what opens the session, and send one HELLO (E = 1). A side that is not required queues its SETUP (section 8.5). A required side checks the unit floor and runs the handshake of section 10.3 instead: the side with the larger my_nonce (the initiator) queues its SECURE message 1, the other side queues nothing yet, and each side queues its SETUP only when it is keyed. A required side whose peer's SECURE bit is 0 reports SECURITY_DIFFERS once here (a hint only: the HELLOs are not authenticated yet, section 10.2); an off side reports nothing, whatever the peer's bit is. A side that was established by a stale HELLO is then corrected by the real peer through step 2. If the correcting HELLO is lost, or is not sent because of the 100 ms limit, the wrongly established side is not corrected: it does not become OPEN and ends by setup_timeout (section 8.6).
  4. If the state was already ESTABLISHED or OPEN with the same peer nonce: record nothing (every field of this and of any later HELLO is ignored, max_packet included); apply the reply rule only.
  5. Reply rule: if the received HELLO has E = 0, or its echo_nonce is not my nonce, send a HELLO (the HELLO of step 3 is that HELLO when it is pending). If it has E = 1 and echoes my nonce, send nothing more.
- Stray packets: a DATA, ACK or SEALED packet received in state HELLO is dropped silently (NOT_ESTABLISHED) and a HELLO is sent at once, at most one per 100 ms (section 6.5). A SEALED packet at an off side is not one of them: it is BAD_TYPE at step 2 of section 3.5 (section 10.2). This tells a peer that still believes in a session that this side restarted. A packet that failed parsing never causes one (section 3.5).
- HELLO received in state CLOSED, an invalid HELLO, or a HELLO with another format: dropped silently; nothing is sent.
- Simultaneous start, a lost HELLO at any step and a repeated HELLO all converge by these rules (section 15). The handshake takes four HELLOs when the second side's first HELLO is taken after the first side's HELLO arrived (X3 in section 16); when both sides start at once, or the first HELLOs cross, it takes up to six HELLOs in total (section 15).

### 8.3 Every packet type in every state

| Received | CLOSED | HELLO | ESTABLISHED | OPEN |
|---|---|---|---|---|
| valid HELLO | drop (NOT_ESTABLISHED) | step 1 (my own nonce: drop, replace the nonce, send nothing), else steps 3 to 5 of section 8.2; may become ESTABLISHED, then one HELLO (E = 1); an incompatible one is recorded and answered once | steps 1, 2, 4 and 5 of section 8.2 (my own nonce: drop (BAD_HELLO), nothing sent; same nonce: reply rule only; other nonce, step 2: if it echoes my nonce the session is lost, then as state HELLO, otherwise the session is kept and a HELLO is sent); the HELLO rate applies | same as ESTABLISHED |
| invalid HELLO | drop (BAD_HELLO) | drop (BAD_HELLO) | drop (BAD_HELLO) | drop (BAD_HELLO) |
| DATA, channel 0 | drop (NOT_ESTABLISHED) | drop (NOT_ESTABLISHED), stray rule | process: SETUP, PING, CLOSE, SECURE (8.5) | process |
| DATA, channels 1..15 | drop (NOT_ESTABLISHED) | drop (NOT_ESTABLISHED), stray rule | receive-ready (peer's SETUP processed OK): process (section 5); otherwise, for a whole message or a first fragment, ACKREQ: answer NOT_OPEN; best effort: drop (NOT_OPEN) (a continuation: section 5.4) | process (section 5) |
| DATA, a channel this side does not have | drop (NOT_ESTABLISHED) | drop, stray rule | ACKREQ: answer UNSUPPORTED; best effort: drop (NO_CHANNEL) | same as ESTABLISHED |
| ACK | drop (NOT_ESTABLISHED) | drop (NOT_ESTABLISHED), stray rule | section 6.3; absent channel: drop (NO_CHANNEL) | same as ESTABLISHED |
| SEALED (required side) | drop (NOT_ESTABLISHED) | drop (NOT_ESTABLISHED), stray rule | not keyed (secure_refused included): drop (NO_KEYS); keyed: section 3.7 | same as ESTABLISHED |
| SEALED (off side) | drop (BAD_TYPE) | drop (BAD_TYPE), no stray rule | drop (BAD_TYPE) | drop (BAD_TYPE) |
| transport down | - | CLOSED at once; nothing is reported (no session existed, section 8.7) | CLOSED at once (session lost, cause TRANSPORT_DOWN) | same |
| local close | nothing (section 8.5) | CLOSED at once, nothing sent, nothing reported | CLOSE queued and returned next; the state reported is CLOSED (cause LOCAL_CLOSE; section 8.5) | same as ESTABLISHED |
| setup_timeout | - | - | session lost (SETUP_TIMEOUT), then HELLO; stopped by a refused SETUP, not by a refused SECURE message (section 8.6) | not running |
| transport up | HELLO | ignored | ignored | ignored |

At a required side a plain DATA or ACK packet in ESTABLISHED or OPEN is first judged by the PLAIN rule of section 3.7 and is dropped (PLAIN) unless it belongs to the handshake; the DATA and ACK rows above then describe the packet that came inside a SEALED packet.

### 8.4 Versions

v1 sends versions = `11`. Peers run the highest common version. A new peer and an old peer therefore run the old version. Later versions extend SETUP, not HELLO (section 3.4). After HELLO the agreed version governs: a peer that agreed v1 sends only what v1 defines or says is skipped, within v1 limits (SETUP at most 64 bytes). A critical TLV (type 0x80 or above) is the one exception to skipping (section 8.5): a feature that an old peer must not ignore uses it; the old peer answers UNSUPPORTED and the session is not opened (section 8.6).

### 8.5 Channel 0: control opcodes and SETUP

Channel 0 carries messages with no message header; the kind nibble is the opcode. All use the same sequence spaces and ACK rules as other channels, with the 64-byte buffers of section 6.2.

| Opcode | Name | ACKREQ | Payload | Receiver |
|---|---|---|---|---|
| 0 | SETUP | MUST | TLV list, at most 64 bytes | below |
| 1 | PING | MUST | 0..8 bytes, ignored | final ACK OK is the answer; longer than 8 bytes: MALFORMED. A non-OK final ACK maps by section 7.5; PING has no timer of its own |
| 2 | CLOSE | MUST NOT | reason u8: 0 normal, 1 protocol error, 2 incompatible, others reserved but accepted | honoured (the first byte, if present, is the reason, otherwise 0; in a protected session it arrives sealed, section 3.7): loses the session without retries; if the transport is still up, starts again at HELLO with a new nonce. The size limit of 64 bytes applies: a longer CLOSE is dropped (REFUSED_TOO_LARGE counter) |
| 3 | SECURE | MUST | suite u8, key_id u8, then the handshake message; 50 bytes in suite 1 (section 10.3) | a required side: section 10.3. An off side, and a build without security: answer UNSUPPORTED. A SECURE message that the role or the state does not expect (a second one in a session included; section 10.3 says which): UNSUPPORTED from a side that is not keyed (a side with secure_refused answers every later SECURE message so, a valid one too, and does not process it) and from a keyed side when it arrives sealed; that answer is no refusal (section 10.3); a keyed side drops it when it arrives plain with d other than 255 (PLAIN, section 10.3) |
| 4..15 | reserved (names kept: ALIAS, SUBSCRIBE, UNSUBSCRIBE) | | | answer UNSUPPORTED |

The drop and answer rules of channel 0 (the ACKREQ column, no best-effort fragment, the limit of 64 bytes, the order of the checks) are section 5.4 steps 2 and 7 and the completion.

SETUP, SECURE and CLOSE have no completion callback, also when the session is lost with a SETUP or SECURE message in flight, and also when the 9th send of a SETUP or SECURE message is answered BUSY (section 6.6): the entry is freed, nothing is reported, and the session stays ESTABLISHED until setup_timeout (a BUSY is no refusal, section 8.6). A refused SECURE message is reported as section 8.6 says; it does not stop setup_timeout. A PING is an ordinary acknowledged message of channel 0: it is retransmitted by the timers of section 6.4, and because channel 0 has one acknowledged message in flight at a time, a ping while a SETUP or another PING is in flight returns WOULD_BLOCK.

Local close: close(reason), default 0; it returns OK in every state.

- In CLOSED it does nothing (no second CLOSE while one is queued).
- In HELLO the state becomes CLOSED at once and nothing is sent.
- From ESTABLISHED or OPEN the CLOSE is queued and is the next packet returned; the state reported is CLOSED (section 8.1). A required side that is not keyed (a side with secure_refused, for example, also a responder that held keys when its message 2 was refused) has no key to seal it and sends no CLOSE (section 3.7); the state is CLOSED all the same. Everything received until the CLOSE is taken is dropped (NOT_ESTABLISHED). close() runs the session-lost procedure (section 8.7, cause LOCAL_CLOSE) at once: everything is cleared, and open calls and messages in flight fail; no SESSION_LOST event is reported, because the application asked.
- With the transport down the state also becomes CLOSED at once and no CLOSE is sent (cause TRANSPORT_DOWN). Transport up, like transport down, discards a queued CLOSE that was not taken.
- CLOSED drops everything and sends nothing until the application starts the link again.
- CLOSE stays best effort on purpose: it has no ACK and is not repeated, so a lost CLOSE is found by the peer through retries (RETRIES) or setup_timeout.
- The receiver of a CLOSE restarts at HELLO and keeps offering a session at the 4000 ms rate until the transport goes down or its application stops the link: this is intended.

SETUP is the first acknowledged message each side sends on channel 0 (seq 0 unless a BUSY resend moved it) and follows the ordinary sequence rules (section 5.2). In a protected session the first acknowledged message of each side on channel 0 is its SECURE message (seq 0) and the SETUP follows it with seq 1 (again unless a BUSY resend moved it), sealed (section 3.7). After a SETUP was processed with OK or refused (section 8.6), another SETUP in the session is answered UNSUPPORTED and is not processed; that answer is no refusal in the sense of section 8.6: no event, and setup_timeout is not stopped by it. A SETUP that does not fit one packet is fragmented like any acknowledged message and uses the channel 0 slot (example X7); its only BUSY cause is the missing-slot rule of section 6.2. A SETUP answered BUSY is sent again by section 6.6; it was not processed, so a later SETUP is processed as the first one. The payload is a list of TLVs: type u8, length u8 (0..255), value.

| Type | Name | Length | Value |
|---|---|---|---|
| 0x01 | NAMES | 6 | k u16, digest u32: "the digest of the first k entries of my table" |
| 0x02 | SCHEMA | 4 | digest u32 of this side's payload schemas; 0 when it has none |
| 0x03 | CODECS | 1..8 | codec ids this side can decode and encode, most preferred first |
| 0x04 | ALIAS | | reserved; v1 does not define it, so it is skipped |
| 0x05 | CHANNEL_CODEC | | reserved; skipped by v1 |
| 0x06 | MESSAGE_WINDOW | | reserved; skipped by v1 |
| 0x86 | (no name) | | reserved, critical: answered UNSUPPORTED; not earmarked for any feature |

The TLVs are scanned left to right at completion and the first failure decides. Types 0x01, 0x02 and 0x03 MUST each appear exactly once and in that relative order; other types may appear anywhere. For each TLV in turn: if fewer than 2 bytes remain, or its length runs past the end: answer MALFORMED; otherwise by type: a v1 type (0x01, 0x02, 0x03) with the wrong length, repeated or out of order: MALFORMED; any other type below 0x80 (0x04, 0x05 and 0x06 included): skipped; any other type 0x80 or above (0x86 included): answer UNSUPPORTED, and the session is then not opened (section 8.6). At the end, a missing v1 type: MALFORMED. CODECS may contain duplicates and reserved ids; they are harmless. The sender uses k = min(own n, peer n) when it has a digest for that k, otherwise k = own n; every table holds d(0) = 0 (section 9.3), so a peer n of 0 gives k = 0 with digest 0. A SETUP with one codec is 17 payload bytes and fits one 20-byte packet (3 header bytes); with two codecs it is 18 payload bytes and is fragmented in 20-byte packets (X7).

### 8.6 OPEN

On ESTABLISHED a side that is not required queues its SETUP and starts setup_timeout. A required side starts setup_timeout and the handshake of section 10.3 and queues its SETUP when it is keyed (seq 1, sealed); a plain SETUP is never accepted at a required side (section 3.7). A side becomes OPEN when its SETUP has final ACK OK and it has processed the peer's SETUP OK. In a protected session both SETUPs travel sealed, so OPEN means that each side has opened a packet of the other: this is the key confirmation of section 10.3. Receiving and sending of application messages: section 5.4 step 3. If its SETUP is answered UNSUPPORTED, MALFORMED or TOO_LARGE, or it answered the peer's SETUP with one of these, the session stays ESTABLISHED and is never OPEN; the refusal stops setup_timeout, so there is no timeout; the application is told the status and decides (for example close(2)); the session is not closed by Link. A BUSY is no refusal (the refusals are exactly these three statuses for a SETUP, and the five statuses below for a SECURE message): it follows section 6.6.

A refused handshake is handled differently, so that an unattended device is not stranded. A required side whose SECURE message is answered UNSUPPORTED, UNKNOWN_ID, MALFORMED, AUTH or TOO_LARGE, that answered the peer's SECURE message with one of these, or that does not start for the unit floor, for a missing own key or for a failure of the crypto interface (section 10.3), sets secure_refused: the application is told SECURITY_REFUSED with the status at once (TOO_LARGE for the unit floor, UNKNOWN_ID for a missing own key, UNSUPPORTED for a failure of the crypto interface; when several fail, the first of these three) instead of ESTABLISHED-not-OPEN; a side that did not start (the unit floor, a missing own key, a failure of the crypto interface) also answers a SECURE message of its peer with that same status (section 10.3). SECURITY_REFUSED is reported once in a session, for the first refusal; a second refusal in the same session reports nothing. The session stays ESTABLISHED and is never OPEN, and the side with secure_refused queues no SETUP (one that is queued is dropped). A side that sets secure_refused is not keyed for the rest of that session: if it holds keys at that moment (a responder whose message 2 was refused in its final ACK), it clears them then, so it seals nothing, drops a SEALED packet (NO_KEYS) and meets a plain packet with the PLAIN rule of a side that is not keyed (section 3.7). Every SECURE message that reaches a side with secure_refused later is answered UNSUPPORTED and is not processed, also a valid message 2 that arrives after the own message 1 was refused; the exception stays that a side that did not start answers with the status it reported, and a d = 255 copy of a SECURE message already answered gets its final ACK again, plain (section 10.3). setup_timeout is NOT stopped by this refusal: when it ends, the session is lost (cause SETUP_TIMEOUT) and the side starts again at HELLO with a new nonce, as for any session that did not open, and the next session runs a new handshake with fresh ephemeral keys (section 8.7). The application may call close() before that; Link does not close the session earlier. A side with secure_refused is not keyed, so its close() sends no CLOSE (section 8.5). So a forged packet costs one attempt, and a wrong key gives one quiet retry per setup_timeout (each session reports SECURITY_REFUSED once, then SESSION_LOST). A refused SETUP is different and stays as it is: it stops setup_timeout (above). An off side that answers a SECURE message UNSUPPORTED changes nothing and reports nothing: its SETUP is not acknowledged by a required peer, and the session ends by setup_timeout or RETRIES at both sides; the application of the required side learns the cause from SECURITY_DIFFERS (section 8.2 step 3) or from SECURITY_REFUSED. A side that became ESTABLISHED and is not OPEN after setup_timeout (default 10000 ms, local), and whose SETUP was not refused, loses the session (cause SETUP_TIMEOUT) and starts again at HELLO with a new nonce; this holds for a refused SECURE message too. When the peer's SETUP is processed, the agreement of section 9 is computed (the codec result included) and the application is told of every difference, in this order: NAMES_DIFFER, then SCHEMAS_DIFFER, then NO_COMMON_CODEC, then OPEN if that same step makes the side OPEN.

### 8.7 Session lost

Causes: RETRIES (retries exhausted), CLOSE_RECEIVED, PEER_RESTART (a HELLO with a changed nonce that echoes my nonce, section 8.2 step 2), SETUP_TIMEOUT, MTU (the unit became smaller than the packet size of a message that uses the old size, section 4.2), SECURITY (the sender's counter was used up, section 3.7, or the crypto interface failed when a packet was sealed, section 10.3), LOCAL_CLOSE (local close), TRANSPORT_DOWN (transport down). Then: every message in flight and every open call fails with "session lost" (calls: UNAVAILABLE, a stream included); all sequence numbers, slots, pending ACKs, call tables and the stream state of every call are cleared; the handshake state, the cipher keys, the counters and the replay window of section 10 are cleared too, and the next session runs a new handshake with fresh ephemeral keys; the application is told: first the completions of the messages and calls in flight, in no specified order, then SESSION_LOST with the cause (none for LOCAL_CLOSE). A best-effort publish in flight gets no completion, because it never reports one: only acknowledged publishes, pings and calls have completions. When the completions and SESSION_LOST are reported, the state has already changed (HELLO or CLOSED) and every table above is already cleared, before the first completion: a publish, call or ping made from such a callback is refused with NOT_OPEN, and reply() returns NOT_FOUND. SESSION_LOST is reported, and SESSIONS_LOST counted, only when a session existed (the state was ESTABLISHED or OPEN): leaving state HELLO for CLOSED (transport down, local close) reports nothing. If the transport is still up, state HELLO with a new nonce and peer_nonce unknown (section 8.2); on transport down and on local close, state CLOSED (section 8.5). This holds on every binding, also one without connection events.

Events the core reports to the application:

- OPEN (it carries the agreed id count).
- ESTABLISHED-not-OPEN with the status.
- INCOMPATIBLE_VERSION (once per peer nonce).
- SESSION_LOST with the cause (events of a flood of HELLOs may be coalesced).
- NAMES_DIFFER, SCHEMAS_DIFFER.
- NO_COMMON_CODEC (one event, no argument, section 9.2).
- CAN_SEND (no argument, section 6.7).
- CALL_CANCELLED (argument: the call id) when a CANCEL arrives for a call being handled.
- CALL_EXPIRED (argument: the call id) when its deadline passes (on a session loss the served calls are freed with no event of their own; SESSION_LOST tells the application).
- REQUEST_END (argument: the call id) when the END of a request stream arrives for a call being handled (section 7.7). Only a build with streaming has it.
- STREAM_FAILED (arguments: the call id and the status of section 7.5) when an RITEM or GRANT of a call being handled got a final status other than OK at this side as the sender; the entry stays and the application decides (section 7.7). Only a build with streaming has it.
- SECURITY_REFUSED (argument: the status) once in a session, at once when the handshake is refused (section 8.6); the session is lost later by setup_timeout unless the application closes it. Only a required side reports it.
- SECURITY_DIFFERS (no argument) once, at ESTABLISHED, when this side is required and the peer's SECURE bit is 0 (section 8.2 step 3). Only a required side reports it.
- The delivery of messages, requests, replies and call completions.

## 9. Payload, codec ids, names and schema

### 9.1 Codec ids

Link never looks inside a payload. Codec id, u8: 0 raw (application-defined bytes), 1 protobuf, 2 FlatBuffers, 3 Cap'n Proto, 4 CBOR, 5 JSON, 6..127 reserved, 128..255 private. No codec byte travels per message.

### 9.2 Choosing a codec

Each side's CODECS list holds the ids it can both decode and encode, most preferred first. The codec of a direction (sender to receiver) is the first id in the sender's list that is also in the receiver's list. Both sides compute the same two answers, when the peer's SETUP is processed. The set of common codec ids is the same in both directions, so either both directions have a codec or neither; the codec may still differ per direction. The receiver never checks codecs; only the sender rejects. None in common: application messages with a non-empty payload are rejected locally (NO_CODEC), the application is told once (NO_COMMON_CODEC: one event, no argument), and the session still opens. A CANCEL and any message with an empty payload (an error REPLY, for one) are exempt.

### 9.3 Names

Each side has a table of n ids and a 32-bit digest for each prefix of it (positions 1..n, ids 32..31+n). After both HELLOs each side knows both n. The agreed count is m = min(n_A, n_B); the usable ids are 32..31+m. NAMES agree only if both NAMES TLVs carry k = m and equal digests. Otherwise the agreed count is 0: the session opens, control works, every application message is rejected locally by its sender (UNKNOWN_ID, section 6.7) and one that arrives anyway is answered UNKNOWN_ID and never reaches a decoder, and both applications are told NAMES_DIFFER. With m = 0 there is no NAMES_DIFFER event; the OPEN event carries the agreed count. Every table holds d(0) = 0, a hand-written one too, so with m = 0 every table sends k = 0 with digest 0. Also rejected locally, and answered UNKNOWN_ID when received: every id outside 32..31+m (this covers ids 1..31 and 12288..16383, reserved for aliases) and ids a side has retired. A received message with id 0 is MALFORMED (section 5.4 step 5); sending id 0 is rejected locally (section 6.7). "Retired" is a local mark, never on the wire: a retired entry stays in the table and in the digests, and only its own side answers UNKNOWN_ID for it. An older table is a prefix of a newer one (ids are never reused), so its ids keep working; a diverged table disables all ids.

| Case | Tables | Each side sends (k, digest) | Result |
|---|---|---|---|
| Equal tables | A and B have n = 3, same entries | A: k = 3, d(3); B: k = 3, d(3) | m = 3, digests equal: ids 32, 33, 34 usable |
| One a prefix of the other | A has n = 2; B has n = 3 and its first two entries are A's | A: k = 2, d_A(2); B: k = 2, d_B(2), its prefix digest | m = 2, digests equal: ids 32, 33 usable; id 34 is rejected locally by B and answered UNKNOWN_ID by A if it arrives |
| Diverged | A and B have n = 3 and differ in entry 3 | both send k = 3 with different digests | agreed count 0; NAMES_DIFFER at both; every id is rejected locally by the sender (UNKNOWN_ID) and answered UNKNOWN_ID when it arrives anyway. Tables that share a prefix and then diverge are not searched for a common prefix |
| Hand-written, one digest D for the whole table | A has n = 3; B has n = 5 and no digest for k = 3 | A: k = 3, D; B: k = 5, D (it uses k = own n) | k = 5 is not m = 3: agreed count 0, NAMES_DIFFER. With n = 3 on both sides, both send k = 3 and D: ids usable |

Digests are compared as opaque u32 numbers; a runtime needs no hash function. Informative construction (used by the table generator): entry hash = first 4 bytes of SHA-256 of the UTF-8 text "id|kind|full name|input|output" at creation; d(0) = 0; d(k) = first 4 bytes of SHA-256 of d(k-1) as 4 little-endian bytes followed by the entry's 4 hash bytes; each read as a little-endian u32. A hand-written table may use one constant digest for the whole table and no digest for other prefixes (d(0) = 0 holds all the same).

### 9.4 Schema id

The SCHEMA digest of section 8.5 (the digest of this side's payload schemas) is the schema id. Equal: identical schemas. Different: the application is told SCHEMAS_DIFFER and decides; Link continues, because the codec's own rules (for protobuf: unknown fields) may make the difference harmless. Digests are for accidents, not for security. How the digest is computed is outside this specification (the canonical form of the descriptors is the generator's business).

## 10. Security

Link's own protection is optional at compile time and, in a build that has it, a local mode (section 10.2). A session that uses it is a protected session (section 1). Without it Link has no confidentiality, no authentication and no replay protection and relies on the transport (section 10.7). Sections 10.1 to 10.7 are normative; sections 10.8 to 10.10 are informative.

**This design needs an independent review before a product relies on it.** It is built from published parts; what is Link's own is the way it combines them: the prologue, the SEALED packet, the replay window and the plain packets of the handshake.

### 10.1 The protocol and its references

| Item | Value | Reference |
|---|---|---|
| Framework | the Noise Protocol Framework, revision 34, referred to as "Noise" | noiseprotocol.org/noise.html (public domain) |
| Protocol name, suite 1 | `Noise_NNpsk0_25519_ChaChaPoly_SHA256` (36 ASCII bytes) | Noise section 8 |
| Pattern | `-> psk, e` then `<- e, ee`; both handshake payloads are empty | Noise sections 7 and 9 |
| Key agreement | X25519 | RFC 7748; Noise section 12.1 |
| AEAD | ChaCha20-Poly1305, nonce = 4 zero bytes, then n as 64 bits little-endian | RFC 8439; Noise section 12.3 |
| Hash, key derivation | SHA-256; HMAC-SHA-256 inside Noise's HKDF | Noise sections 4.3 and 12.5 |
| Pre-shared key | 32 bytes, chosen by key_id (section 10.4) | Noise section 9 |
| Replay window | the highest counter accepted and the 64 below it | RFC 4303 section 3.4.3; RFC 6479 |

Both handshake messages are 48 bytes (e 32, tag 16). The suite number of the SECURE message is 1.

Link writes no cryptography. Every primitive (X25519, ChaCha20-Poly1305, SHA-256, HMAC-SHA-256, random bytes) comes from a maintained library through a crypto interface that the caller supplies: PSA Crypto or Mbed TLS on devices, the JCA on the JVM and Android. Link's own code is the Noise state machine (MixHash, MixKey, MixKeyAndHash, EncryptAndHash, DecryptAndHash, Split), written from the Noise specification and checked with the Noise test vectors (the Noise wiki format; the cacophony and snow files) before it is used. Every runtime runs the vectors of exactly the protocol name above, the cacophony entry in vectors/noise/ (data of another project, never edited), before Link's handshake is used.

### 10.2 Modes and negotiation

There are two local modes, off and required, set by local configuration only and never negotiated. There is no opportunistic mode. A build without security is an off side.

- A required side never sends or accepts a plain SETUP, application message, PING or CLOSE (section 3.7). A plain session with it cannot open.
- An off side behaves in every byte, counter and event exactly like a build without security: it answers a SECURE message UNSUPPORTED (section 8.5) and drops a SEALED packet at step 2 of section 3.5 as BAD_TYPE, in every state, before the CRC and without a stray HELLO; it counts none of PLAIN, NO_KEYS, REPLAY and AUTH and reports neither SECURITY_REFUSED nor SECURITY_DIFFERS. NO_KEYS belongs to a required side that is not keyed (section 3.7).
- HELLO capabilities bit 1 SECURE (section 3.4) is 1 when this side is required. It is a hint for diagnostics and decides nothing. At ESTABLISHED a required side whose peer's bit is 0 reports SECURITY_DIFFERS once (section 8.2 step 3); a required side whose peer's bit is 1, and an off side, report nothing. The comparison is a hint because the HELLOs are not authenticated at that moment.
- A required side needs a source of random bytes that suits cryptography (section 10.4); a build or a platform without one MUST refuse to enable security. A source that fails at run time is another case: section 10.3.

### 10.3 The handshake

The handshake is two SECURE messages on channel 0 (opcode 3, ACKREQ MUST, section 8.5):

| Offset | Field | Width | Meaning |
|---|---|---|---|
| 0 | suite | u8 | 1 in this specification; others are reserved |
| 1 | key_id | u8 | chosen by the initiator's application; names the pre-shared key (section 10.4); message 2 repeats it |
| 2 | handshake message | 48 in suite 1 | Noise handshake message: e (32 bytes), then the tag (16 bytes) |

A SECURE message has 50 payload bytes in suite 1, so its packet is 53 bytes, plain (section 3.7).

**Roles.** The side whose my_nonce is numerically larger is the Noise initiator; the other side is the responder. The two nonces of a session are never equal (section 8.2 step 1). Each side knows the roles at ESTABLISHED.

**Prologue**, 36 bytes, byte for byte the same at both sides. The two HELLO parts are copied from the HELLO of that side as it sent it (the peer's part from the HELLO that was frozen at ESTABLISHED), so a HELLO field altered on the way makes the handshake fail instead of being used.

| Offset | Bytes | Content |
|---|---|---|
| 0 | 8 | the ASCII bytes `tpp.link` (`74 70 70 2E 6C 69 6E 6B`) |
| 8 | 1 | suite |
| 9 | 1 | key_id |
| 10 | 4 | initiator: my_nonce, as on the wire (u32 little-endian) |
| 14 | 1 | initiator: HELLO byte 1, versions |
| 15 | 2 | initiator: HELLO bytes 10-11, max_packet |
| 17 | 2 | initiator: HELLO bytes 12-13, max_message |
| 19 | 1 | initiator: HELLO byte 14, frag_window |
| 20 | 1 | initiator: HELLO byte 15, capabilities |
| 21 | 2 | initiator: HELLO bytes 16-17, names_count |
| 23 | 4 | responder: my_nonce |
| 27 | 9 | responder: HELLO bytes 1 and 10 to 17, in the same order |

**Steps** (Noise sections 5 and 9; what a receiver answers is in the flow below):

| Step | Initiator | Responder |
|---|---|---|
| start | h = SHA-256 of the protocol name (36 bytes is more than 32, so the name is hashed, not padded); ck = h; MixHash(prologue) | the same |
| message 1 | MixKeyAndHash(pre-shared key); generate e; send e.public; MixHash(e.public); MixKey(e.public); EncryptAndHash(empty) gives the 16-byte tag | MixKeyAndHash(pre-shared key); read re; MixHash(re); MixKey(re); DecryptAndHash(tag) |
| message 2 | read re; MixHash(re); MixKey(re); MixKey(DH(e, re)); DecryptAndHash(tag) | generate e; send e.public; MixHash(e.public); MixKey(e.public); MixKey(DH(e, re)); EncryptAndHash(empty) gives the tag |
| Split | k1, k2 = HKDF(ck, empty, 2); send with k1, receive with k2 | the same Split; send with k2, receive with k1 |

Every counter starts at 0 after Split (section 3.7). In a SECURE message the Noise write is run once: a SECURE message that is sent again (retransmission or BUSY resend) is the same bytes.

**X25519.** When the library rejects the peer's public value, or when DH(e, re) is 32 zero bytes, the handshake fails and the SECURE message that carried the value is answered AUTH. A runtime MUST make the zero check itself where its library does not. Noise section 12.1 allows both behaviours (to detect the all-zero output and abort, or to go on), and libraries differ, so this specification fixes one. The responder generates its e and computes DH(e, re) before it answers message 1, so a bad value in message 1 is answered AUTH and no message 2 is built; the initiator makes the same check on message 2.

**Failure of the crypto interface.** The crypto interface (section 10.1) can fail for a reason that is neither a failed tag nor a rejected X25519 value: the random source gives no bytes, or the library reports an internal error. This is a fault of the platform at run time. It is not the refusal to enable security of sections 10.2 and 10.4 (that one is at build or start), and it is not AUTH, because nothing is known to be wrong with the peer. Each side does all the crypto of the message it reads, the Split included, before it builds its answer, so that the answer can still be a refusal. Then:

- At the responder, in step 2 (the key pair, the DH, the tag of message 2 or the Split fails): message 1 is answered UNSUPPORTED, as by a side that cannot do the suite, and no message 2 is built.
- At the initiator when it builds message 1 (the key pair or the tag fails): the side does not start, like the unit floor and the own key below. It sends no SECURE message and answers a SECURE message of its peer UNSUPPORTED. The unit floor and the own key come first (the key pair is not asked for then, section 10.4), so with either of them the status stays TOO_LARGE or UNKNOWN_ID.
- At the initiator on message 2 (the DH, the Noise read or the Split fails): message 2 is answered UNSUPPORTED.
- When a packet is sealed: no packet is taken for it, and the session is lost inside the call that would have taken it, with the cause SECURITY (section 8.7), in the same way as when the counter is used up (section 3.7); the next session runs a new handshake.
- When a SEALED packet is opened: a failure that is not a failed tag is dropped as AUTH (check 6 of section 3.7). The counter is not marked and nothing of the packet is used. A failure that goes on ends the session by RETRIES of the peer or by setup_timeout.

In the first three cases the side sets secure_refused and the application is told SECURITY_REFUSED with UNSUPPORTED (section 8.6): unlike the answer UNSUPPORTED to a SECURE message that is not expected, this one is a refusal. Nothing is ever sent plain because of such a failure.

These rules are tested by each runtime's own tests until the shared vectors cover them: vectors.md defines a step `crypto_fail` that makes a named call of the crypto interface fail, but no runner implements it yet and `security.linkvec` has no case that uses it.

**Flow**, for a required side; it replaces "queue my SETUP" at ESTABLISHED (section 8.2 step 3). setup_timeout starts at ESTABLISHED as for any session and covers the handshake; a refusal does not stop it (section 8.6).

1. Initiator: queue SECURE message 1, its first acknowledged message on channel 0 (seq 0).
2. Responder, on message 1 at completion (d = 0; a payload above 64 bytes is TOO_LARGE already at admission, section 5.4 step 7), checks in this order: fewer than 2 bytes: MALFORMED; suite unknown: UNSUPPORTED; no key for key_id: UNKNOWN_ID; payload not 50 bytes: MALFORMED; the Noise read fails (wrong key, or an altered HELLO field or message), or the X25519 rule below fails: AUTH (status 8). Otherwise it builds message 2 (once, seq 0 of its channel 0) and Splits, answers OK, and queues message 2 and then its SETUP (seq 1); a failure of the crypto interface in this work is answered UNSUPPORTED (below).
3. Initiator, on message 2: the same checks, and suite and key_id must be those of message 1 (a different one is answered like an unknown one: UNSUPPORTED, UNKNOWN_ID). It Splits before it answers; on OK it queues its SETUP (seq 1). Its SETUP waits for the final ACK of message 1 (window 1 per channel, section 6.1); the responder keeps the plain final ACK available for a repeat of message 1 (section 3.7).
4. From Split on, each side seals everything but the handshake packets (section 3.7).

A SECURE message that is not the one expected is not processed. A side that is not keyed expects one SECURE message: the responder its message 1 (the first SECURE message it gets), the initiator its message 2, and only after it has taken its message 1. Every other SECURE message at a side that is not keyed is answered UNSUPPORTED and is not processed: one that reaches the initiator before it has taken message 1, and any one that comes after a refusal. A side with secure_refused is not keyed (section 8.6) and answers every SECURE message that arrives later UNSUPPORTED, also a valid message 2 that reaches an initiator whose message 1 was refused: nothing is processed, no Split, no event, and setup_timeout runs on. The exception stays: a side that did not start (the unit floor and the own key below) answers with the status it reported. A d = 255 copy of a SECURE message that was answered already (section 5.2) still gets its final ACK again, plain (section 3.7). The answer UNSUPPORTED is not a refusal in the sense of section 8.6: no event, and setup_timeout is not stopped, as with a second SETUP (section 8.5). A keyed side drops a SECURE message that arrives plain with d other than 255 (PLAIN, nothing sent; the PLAIN rule of section 3.7 stops it before the checks of section 5.4), for example a second SECURE message in a session (d = 0 after the handshake); it answers UNSUPPORTED only a SECURE message that arrives sealed, which a correct peer never sends. A refusal of a SECURE message, given or received (the answers of the checks above, the unit floor, a missing own key, and a final ACK of the own SECURE message with one of the five statuses), is handled by section 8.6, not like a refused SETUP: the application is told SECURITY_REFUSED once with the status at once, the session stays ESTABLISHED and is never OPEN, no SETUP is sent, keys that the side holds are cleared (section 8.6), and setup_timeout is not stopped: at its end the session is lost (cause SETUP_TIMEOUT) and the side starts again at HELLO with a new nonce. The application may close() before that.

**Unit floor.** A SEALED packet adds 21 bytes and the inner packet must still be at least 20, so a protected session needs a usable size of at least 41. A required side whose min(local usable size, peer max_packet) is below 41 at ESTABLISHED does not start: it sends no SECURE message, reports SECURITY_REFUSED with TOO_LARGE, and answers a SECURE message of its peer with that status, TOO_LARGE (section 8.6); the session stays ESTABLISHED until close() or setup_timeout (section 8.6). So a protected session never runs on the 20-byte BLE units of the default ATT_MTU; there BLE link encryption remains the choice (section 4.6). When a binding should report transport up for a required side is in section 4.6. At a usable size of 41 to 52 a SECURE message, a packet of 53 bytes, does not fit one packet: it is fragmented like any acknowledged message of channel 0 and uses the channel 0 slot (section 6.2); its ACKs, progress ACKs included where they are in use, are plain (section 3.7).

**Own key.** An initiator whose application has no key for its own key_id (the key_id of its configuration) does not start either: it sends no SECURE message, sets secure_refused (section 8.6), reports SECURITY_REFUSED with UNKNOWN_ID and answers a SECURE message of its peer with that status, UNKNOWN_ID, like the unit floor; the session stays ESTABLISHED until close() or setup_timeout (section 8.6). When the unit floor and the own key both fail, the unit floor is the one reported and the one answered: TOO_LARGE. A responder has no own key_id: its missing key for the key_id of message 1 is the answer UNKNOWN_ID of step 2.

**Key confirmation.** Message 2 proves to the initiator that the responder holds the key. The initiator is proven to the responder by its first SEALED packet, and a side becomes OPEN only after it has opened the peer's sealed SETUP and the peer has opened its own (section 8.6).

### 10.4 Keys

The application supplies the keys: a function from key_id (u8) to a 32-byte key. Link creates and stores none and never logs one. Link needs the platform's cryptographic random generator for the ephemeral keys; a build or a platform without one MUST refuse to enable security. The key pair of each handshake comes from the crypto interface that the caller supplies (section 10.1), and a test harness returns fixed key pairs through it. It is asked for once per handshake: by the initiator when it builds message 1 at ESTABLISHED (not at all when the unit floor of section 10.3 fails, nor when the application has no key for its own key_id), and by the responder when message 1 has passed the Noise read of step 2 (a message 1 refused before that, or sent again, asks for none). Every handshake uses fresh ephemeral keys, so no nonce is reused after a restart and no counter has to survive one. Protection of the key at rest is the platform's job.

How far a key should be shared is in section 10.5.

### 10.5 What it gives and what it does not

After the handshake a protected session gives:

- confidentiality and integrity of every DATA and ACK packet: SETUP with its names and digests, messages, calls, items, PING and CLOSE;
- proof that the peer holds the pre-shared key;
- no replay inside a session (counter and replay window) and none from an older session (fresh ephemeral keys);
- keys of past sessions that stay safe if the pre-shared key leaks later, against an attacker who only recorded them.

It does not give:

- availability: a forged HELLO that echoes the current nonce still resets a session (a restarted peer has no keys to prove itself), and anyone on the path can drop packets. The ACKs of a SECURE message are plain (section 3.7), so three more cases deny service: a forged OK stops the repeats of a SECURE message that may not have arrived, and the handshake then ends by setup_timeout; a forged refusal status is taken as a refusal (SECURITY_REFUSED at once, and the session stays ESTABLISHED until the application closes it or setup_timeout loses it and the side starts again at HELLO, section 8.6); and a forged or damaged SECURE message 1 is answered AUTH, with the same effect. Each of them costs one attempt, at most one setup_timeout, and none gives a plain session or a key;
- hiding of lengths, timing, packet counts, the nonces and key_id;
- protection from a peer that holds the key: every holder can pose as either side, so one key per pair of devices SHOULD be used, and a key shared by a fleet lets one opened device pose as any other;
- protection of the key at rest;
- resistance to a quantum computer.

### 10.6 Downgrade

The mode is local, a required side opens nothing plain, and the HELLO fields are bound into the handshake. An attacker who clears the SECURE bit of a HELLO, or removes a SECURE message, can stop a session from opening; it cannot make a required side take a plain session.

### 10.7 Sessions that are not protected

Without protection Link has no confidentiality, no authentication and no replay protection. It relies on the transport: BLE LE Secure Connections pairing with an encrypted link and characteristics that require encryption (section 4.6); TLS for TCP and MQTT (for MQTT it protects each connection to the broker and not the data from the broker: section 4.7); DTLS for UDP; CAN has no protection at all (section 4.8). Nonces travel in clear. The CRC and the digests detect accidents and do NOT protect against an attacker: anyone can compute them.

What a peer that can send packets can do without authentication: publish false readings; call any method; reset the session at will with a CLOSE, or with a HELLO that echoes the current nonce (a peer needs to know the current nonce to reset the session, and any peer on the path can read it; sections 8.2 and 8.7 limit the cost of a flood of HELLOs); hold every reassembly slot for the reassembly timeout by starting fragmented messages, and for longer by repeating a fragment of each one (section 6.2); fill the call table with requests; make the receiver compute a CRC and copy at most one packet per packet received.

In a protected session a peer without the key can publish nothing, call nothing, send no CLOSE, and hold no slot or call entry, because its packets fail the PLAIN rule or the tag (section 3.7). It can still reset the session with a forged HELLO, drop or delay packets, and make the receiver pay for one CRC and one failed tag check per packet.

What it cannot do in either case: make the core write outside its buffers (every length from the wire is checked before use: packet length against each header, varint length and range, total_len against max_message, offset + length against total_len, TLV length against the message); make it allocate; make it loop longer than the packet is long. Link's own reply to one received packet is bounded (section 5.3), so Link itself does not amplify. A REPLY is the application's answer, not Link's own reply, and may be larger than the REQUEST. Whole messages need no slot and channel 0 has its own (section 6.2), so they keep working while the pool is held.

A peer that cannot inject packets cannot cause a handler to run twice (section 7.6). A peer that can inject packets into a session that is not protected can make it lose messages or replay copies within the stale-copy bound only.

### 10.8 Alternatives compared (informative)

| Alternative | Why it was not chosen |
|---|---|
| TLS 1.3 with an external pre-shared key | SunJSSE (JDK 21, checked) and Android's Conscrypt offer no external-PSK TLS 1.3; the handshake is several hundred bytes; the record overhead is 22 bytes; it needs tens of KB of code and KB of buffers on a device; and it would run as a tunnel over Link's messages, leaving HELLO, ACKs and sequence numbers outside it |
| DTLS 1.3 | not in Mbed TLS (4.1.1, checked); the same gap on the JVM |
| EDHOC (RFC 9528, traces in RFC 9529) | small messages and official traces, but it needs CBOR and COSE, its PSK method is still a draft, and no maintained JVM library exists |
| Noise KK (known static keys; two messages of 48 bytes as well) | fits the same frame; not specified now, and the suite byte leaves room for it (section 11) |
| Noise XX and XXpsk3 | the second message is 96 bytes, above the 64 bytes of channel 0 |
| Flag bit 3 on DATA and ACK, with the header as associated data | leaves channel, kind and seq in clear and departs from Noise's rule for transport messages |
| An implicit counter on bindings that are RELIABLE | saves 4 bytes of 244 and costs a second wire format, a second set of vectors and a session that dies when two counters drift |

### 10.9 Cost (informative; the size of the code is measured, the other figures are estimates)

- On the wire: 21 bytes a packet; the handshake is 2 messages of 53 bytes plus their ACKs.
- Work: two X25519 operations per side per session.
- Code: Link's own code, measured 2026-12-28 in the C core: 4,210 bytes of text on Cortex-M4 at -Os with streaming and counters on (3,604 in the library files and 606 in the hooks of the core), plus the library's X25519, ChaCha20-Poly1305, SHA-256 and HMAC (roughly 8 to 14 KB of Mbed TLS when not linked already; the ChaCha20-Poly1305 option of ESP-IDF's Mbed TLS is off by default).
- State: about 230 bytes more per link (two keys, counters, the replay window, and for the handshake the hash, the chaining key and the ephemeral key). The library's stack use during X25519 is outside the stack figure of the core (section 13). A SEALED packet is decrypted before its inner packet is read, and a receiver whose input is read-only (the C entry point `tpp_link_receive` takes a const input) must decrypt into a buffer of its own: the inner packet is at most own max_packet - 21 bytes (223 for 244, at most 65514, sections 3.7 and 4.2). That buffer is memory that the caller gives, like every other (section 13), and the 230 bytes do not include it. A runtime whose receive buffer is its own may decrypt in place and needs none.
- A build without the feature pays nothing.
- Stack: the deepest entry point of the C core with the option measured 576 bytes on Cortex-M4 (532 without it), 2026-12-28, by the method of section 13. No budget is set for it.
- Status, 2026-12-28: the C, Kotlin, Go and Rust cores pass `vectors/security.linkvec` (196 cases), `vectors/security_streaming.linkvec` (2) and the Noise entry of `vectors/noise/`; the interop harness of runtime-cpp (docs/interop.md section 10) runs protected process pairs for all twelve pairings of the C, Go, Rust and Kotlin peers. **Nothing has had an independent review**, and the warning at the head of section 10 stands: the design needs one before a product relies on it.

### 10.10 Worked layout of the handshake (informative)

The layout follows X3 (section 16): A is the phone, B is the device, both required, both RELIABLE, no streaming, so capabilities = `03` (bit 0 RELIABLE, bit 1 SECURE). B has the larger nonce (0xA1B2C3D4 against 0x11223344), so B is the initiator. Values that need X25519 or ChaCha20-Poly1305 are in vectors/security.linkvec; none is written here.

| Input | Value |
|---|---|
| pre-shared key | `00 01 02 ... 1F` (32 bytes) |
| key_id, suite | 1, 1 |
| initiator, responder | B, A |
| ephemeral key pairs, e of each side | in vectors/security.linkvec |

The four HELLOs are those of X3 with byte 15 = `03`:

1. A to B: `00 11 44 33 22 11 00 00 00 00 F4 00 00 04 08 03 03 00`
2. B to A: `00 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 03 03 00`
3. A to B: `01 11 44 33 22 11 D4 C3 B2 A1 F4 00 00 04 08 03 03 00`
4. B to A: `01 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 03 03 00`

Prologue (36 bytes; initiator B first, then responder A):

`74 70 70 2E 6C 69 6E 6B 01 01 | D4 C3 B2 A1 11 F4 00 00 01 04 03 03 00 | 44 33 22 11 11 F4 00 00 04 08 03 03 00`

Values that need no X25519 or ChaCha20-Poly1305:

| Item | Value |
|---|---|
| h after the start (SHA-256 of the protocol name) | `F0B890826FB8E6584AF6948D227169C381C9ED6A4C1C90DF4B9FF454FA947F7B` |
| h after MixHash(prologue) | `2AA6B7A2C15B43942859F591D077668D96558FAC1D25036770DC00D58C954DFA` |

Everything after this point (ck and the keys, e, the tags, the ciphertexts) is in vectors/security.linkvec.

| Step | Direction | Packet | Bytes |
|---|---|---|---|
| 5 | B to A | SECURE message 1, plain: control `12`, channel 0 kind 3 `03`, seq `00`, suite `01`, key_id `01`, e of B (32), tag (16) | 53 |
| 6 | A to B | final ACK, plain: `20 00 00`. A is keyed. With a wrong key A answers `20 08 00` (status 8, AUTH) and no message 2 follows | 3 |
| 7 | A to B | SECURE message 2, plain: `12 03 00 01 01`, e of A (32), tag (16) | 53 |
| 8 | B to A | final ACK, plain: `20 00 00`. B is keyed | 3 |
| 9 | B to A | SETUP, sealed: `30 00 00 00 00`, then the ciphertext of `12 00 01 01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03 01 01` (20 bytes; the SETUP of X3 with seq 1), then the tag (16) | 41 |
| 10 | A to B | SETUP, sealed, the same shape with the key of A to B; counter `00 00 00 00` | 41 |
| 11 | each way | final ACK for the SETUP, sealed: `30 01 00 00 00`, the ciphertext of `20 00 01` (3 bytes), the tag (16) | 24 |

The SETUP packet of step 9 has the smallest size of a SEALED packet that carries a one-codec SETUP: 41 bytes, the unit floor of section 10.3. Each sender's counters are its own: steps 9 and 10 are each side's first sealed packet, and the ACKs of step 11 are the second. When the SETUPs cross in the other order, each side's counters follow its own sending order, not the table.

## 11. Room for later work (nothing here is built in v1; informative)

None of these needs a new packet format. A v1 peer that meets one answers as shown.

| Feature | Where it fits | What a v1 peer does |
|---|---|---|
| Session aliases (short ids announced at session start) | ids 1..31 (one byte) and 12288..16383; ALIAS TLV 0x04 or a control opcode 4..15 | skips the TLV; answers UNKNOWN_ID to an alias id, so the sender falls back to static ids |
| Codec per channel | CHANNEL_CODEC TLV 0x05 over the codec of section 9.2 | skips the TLV; the session codec applies |
| Bound publish (channel tied to one alias, no id byte: 3 header bytes, 17 payload bytes in 20) | a reserved kind (9..15) | answers UNSUPPORTED |
| Sensor data model | topics and aliases above; the header is 4 bytes, so a short reading fits 20 bytes | not applicable |
| Larger message window | MESSAGE_WINDOW TLV 0x06 (v1 window is 1) | skips the TLV; window stays 1 |
| Subscribe, unsubscribe | control opcodes 4..15 | answers UNSUPPORTED |
| TCP | transport binding only (section 4.5) | not applicable |
| Firmware update | a large acknowledged transfer on a low-priority channel, or chunks as the items of a client-stream call (section 7.7) that a new call resumes at the stored offset; Link knows nothing update-specific | ordinary acknowledged messages; a peer without streaming answers the stream kinds UNSUPPORTED |
| Another security suite (for example Noise KK with known static keys: two messages of 48 bytes fit the same frame) | the suite byte of the SECURE message (section 10.3) | answers UNSUPPORTED (unknown suite); the session is not OPEN |
| A feature that needs a flag or a critical TLV | DATA and ACK flag bit 3 (free), SETUP TLV 0x86 (reserved, critical) | RESERVED_FLAG; UNSUPPORTED and the session is not OPEN |
| A new packet format | the 2-bit format field (section 3.1) | drops it (BAD_FORMAT) |
| Other runtimes (Rust, Swift, Go, Dart) | this text and the test vectors are language-neutral; the C core has a stable ABI | not applicable |

Sketches (informative):

- ALIAS (TLV 0x04): entries of an alias id (u8, 1..31) and the static id (varint) or the resource name it stands for; the sender then publishes with the one-byte alias.
- CHANNEL_CODEC (TLV 0x05): a list of (channel u8, codec u8) pairs; each pair overrides the session codec of section 9.2 on that channel.
- MQTT: a normative binding in section 4.7.
- CAN: a normative binding in section 4.8 (ISO-TP in Link's own engine; classic and FD frames).

## 12. The existing stream frame (informative)

Recommendation: map it at the gateway. Link does not carry the stream frame, and does not replace it on brokers. The frame is defined in the server runtimes at streams/core/envelope.go (Go) and streams/src/provider/envelope.rs (Rust): marker 0xB7, version 0x01 or 0x02, length-prefixed codec name and message id, optional sorted headers in version 2, payload to the end; no length and no checksum of its own. With the codec "protobuf" and a 26-character ULID as id the header is 38 bytes (1 marker + 1 version + 1 + 8 for "protobuf" + 1 + 26 for the ULID), so it does not fit a 20-byte packet.

The gateway turns a Link publish into a broker message in the stream frame:

| Frame part | Source at the gateway |
|---|---|
| codec name | from the codec id of the direction (section 9.1) |
| subject | from the resource pattern of the table entry and the device identity (proposal 0024) |
| message id | minted by the gateway |
| payload | the Link payload, unchanged |
| headers (in a version-2 frame) | MAY carry both nonces (the device's, then the gateway's), channel and seq, so that a consumer can drop repeats |

A REQUEST maps to a call on the broker side by call_id and the reply back by the same id (call_id to correlation, status to response status, codec id to content type). Before the mapping is made normative, the two server decoders must agree on an unknown codec name and on non-UTF-8 text: the Go decoder accepts both, the Rust decoder refuses both. This specification does not settle that.

## 13. Limits and size budget

Every size has a compile-time maximum. Three limits are kept apart:

| Limit | Value | Set by |
|---|---|---|
| Packet | at least 20; the upper limit is in section 4.2 | the transport and the peer |
| Message | min(peer max_message, own transmit slot size): max_message defaults to 1024, is at most 65535 in v1 and at least 1; own compile-time maximum | HELLO |
| Payload's own limit | the codec's and the schema's | not Link's business; a generator checks that a bounded message fits max_message |

| Other limit | Default | Maximum |
|---|---|---|
| channels | 4 (0..3) | 16 |
| reassembly slots (one pool for channels 1..15; channel 0 has its own) | 2 | compile-time |
| transmit slots (one pool for channels 1..15; channel 0 has its own) | 2 | compile-time |
| open calls per table (two tables) | 4 | compile-time |
| channel 0 message and its buffers (receive slot, transmit) | 64 bytes | 64 |
| CODECS entries | 8 | 8 |
| name table entries | 0 | 12256 |
| frag_window | 8 | 255 |
| stream_window (HELLO capabilities bits 7-4) | 4 with streaming, 0 without; part of the configuration given when the link is created: 0 to the compile-time maximum of the build, a larger value is an invalid argument | 15 |
| usable size of a protected session | at least 41 (20 + the 21 of a SEALED packet) | section 4.2 |
| pre-shared key, key_id | 32 bytes, 0..255 | fixed in v1 |
| replay window | the highest counter accepted and the 64 counters below it | fixed in v1 |
| best-effort stale window (BE_STALE_WINDOW) | 16 | fixed in v1 |
| call deadline | | 2097151 ms |
| CAN binding unit size (trailer included; section 4.8) | 244 | 65535 (4096 and more uses the escape of the first frame) |
| CAN binding: ISO-TP timeouts N_As, N_Ar, N_Bs, N_Cr; sender WFTmax | 1000 ms each; 3 | fixed in v1 |

All memory is given by the caller at init; nothing grows at run time.

**Size budget (informative).** The C core is held to **24,576 bytes (24 KB) of code (text) on Cortex-M4 at -Os, with streaming on**. The budget is a decision of the project. Security is not part of it: the C core with the option has been measured (25,705 bytes of text and 576 bytes of stack on Cortex-M4, against 21,495 and 532 without it, 2026-12-28), but the project has set no budget for it (see the table of features below). The check is `tools/size_report.sh` of the runtime-cpp repository, which fails when the text of the core is over the budget; the budgets are in `link/checks.conf` there, and CI runs the same script for every config in the table.

Measured on 2026-12-27 at commit ae96e81a8170204c3271582d21f3535778d19e4b of runtime-cpp (the repository that holds the C core), with `BAZEL_FLAGS=--//link:streaming=false tools/size_report.sh link CONFIG` for the streaming-off column and `tools/size_report.sh link CONFIG` for the other, for each CONFIG of the table. The script runs `bazelisk build --config=CONFIG //link //link:io //link:session //link:data //link:packet //link:frame //link:events` and adds the text of every object of the libraries with the `size -B` of the toolchain. The flags are those of `.bazelrc` for an embedded config: `-Os -ffreestanding -ffunction-sections -fdata-sections`, the machine flags of `tools/bazel/defs.bzl` (`-mcpu=cortex-m4 -mthumb -mfloat-abi=soft`, and for each of the others the flags of its name; `-march=rv32imc` or `-march=rv32imac` with `-mabi=ilp32`) and `-Werror`; counters on (the default). The compilers are arm-none-eabi-gcc 13.2.1 (Arm GNU Toolchain 13.2.rel1) and riscv-none-elf-gcc 13.2.0 (xPack GNU RISC-V Embedded GCC). Text is code and read-only data. The core has no .data and no .bss on any config.

| Config | Text, streaming on | Text, streaming off | Budget (text) | Headroom (streaming on) |
|---|---|---|---|---|
| Cortex-M4 (the decision) | 21,495 | 18,555 | 24,576 | 3,081 (14.3%) |
| Cortex-M4F | 21,487 | 18,545 | 24,576 | 3,089 |
| Cortex-M33 | 21,489 | 18,555 | 24,576 | 3,087 |
| Cortex-M0+ | 21,893 | 18,931 | 24,576 | 2,683 |
| rv32imc (proposal) | 28,545 | 24,207 | 32,768 | 4,223 (14.8%) |
| rv32imac (proposal) | 28,545 | 24,207 | 32,768 | 4,223 (14.8%) |

The Cortex-M4 budget is the decision. The other Arm configs are within 400 bytes of it and use the same number. **RISC-V is larger, and the 24 KB budget is not met there**: the core is 28,545 bytes on rv32imc and rv32imac, 33% more than on Cortex-M4 (the two are equal because the core uses no atomic instruction). The usual reason is code density: the Thumb-2 instruction set of Cortex-M has load and store of several registers, push and pop with a register list, scaled and post-indexed addressing and a 4-byte call, where rv32imc has none of these (its compressed forms reach only eight registers and short offsets) and a call is 8 bytes (auipc and jalr). This was not analysed instruction by instruction. The RISC-V budget of **32,768 bytes (32 KB) is a proposal**, not a decision: it is the measured value plus the same relative headroom as Cortex-M4 (about 14%, 4,223 bytes), rounded up to a round number; the project may replace it. The frame and packet codec (COBS, CRC-32, packet encode and decode, proposal 0028) has its own budget of 4,096 bytes on every config; it is 2,244 bytes on Cortex-M4 and 2,858 on rv32imc.

The earlier proposal of 8 KB for the whole core, and the budgets of its parts (packet, fragments, session, messages), are withdrawn: the measured core is 21,495 bytes, and only the whole core and the codec are held.

**Stack below any entry point.** The stack of the deepest public entry point (`tpp_link_receive`), streaming and counters on, measured on 2026-12-27 at the same commit with `tools/stack_report.sh --cross CONFIG link`: it compiles every source of the core with the GCC of the config at -Os -ffunction-sections -fstack-usage, takes the frame of each function from the .su files (pushed registers and the return address included), reads the call graph from the relocations of the objects, and sums the frames along the deepest path (a tail call does not add its caller's frame; the graph has no cycle, so there is no recursion). The budget is the measured value plus a margin of at least 32 bytes, rounded up to a multiple of 64; the check is the same script with the budget of `link/checks.conf`.

| Config | Measured | Margin | Budget |
|---|---|---|---|
| Cortex-M4, M4F, M33 | 532 | 44 | 576 |
| Cortex-M0+ | 596 | 44 | 640 |
| rv32imc, rv32imac | 608 | 32 | 640 |

The figure covers the library's own frames. It does not cover the application's callbacks (calls through function pointers are not relocations; the frame of the function that calls the callback is included), memcpy and memset (counted as 0 bytes), the interrupt frame, an RTOS context, or a crypto library. It is a static sum along the worst path, not a run: no program that paints the stack was run (nothing in the repository reports it), so for the library's own frames it is an upper bound, not an observation. The earlier proposal of 256 bytes was not met (532 measured) and is replaced. With security, the same script measured 576 bytes on Cortex-M4 on 2026-12-28 (532 without it). That equals the budget of the table, which was set for a build without security; no budget is set for a build with it, and the margin of the table does not apply to it.

The two features add the following. The streaming figure is what the C core measured; the code figure of security is measured (so is its stack, below) and the state and library figures are estimates; security has no budget yet. The C, Kotlin, Go and Rust cores pass the security vectors (section 10.9 has the status), and no part of the design has had an independent review:

| Feature | Code | Notes |
|---|---|---|
| Streaming (measured) | 2,940 bytes of text on Cortex-M4 (21,495 against 18,555), 4,338 on rv32imc (28,545 against 24,207); the earlier estimate was 1.2 to 1.8 KB. A build without streaming still holds the public streaming functions, which answer UNSUPPORTED | no new buffer; state below |
| Security, Link's own code | measured 2026-12-28 in the C core: 4,210 bytes of text on Cortex-M4 at -Os with streaming and counters on (25,705 with the option against 21,495 without it; 3,604 in the library files and 606 in the hooks of the core); 0 without it. Security has its own budget when the project sets one | state: about 230 bytes more per link |
| Security, the library (X25519, ChaCha20-Poly1305, SHA-256, HMAC) | roughly 8 to 14 KB of Mbed TLS when not linked already | the library's stack use during X25519 is outside the stack figure of the core |

**State budget (informative), computed from the layout of the C core's state for a 32-bit target (armv7m, clang record layout; not a built binary); the C core holds itself to it with a compile-time check of the state size for a 32-bit target.** The layout holds the fields of this design (a core may lay them out differently but MUST stay inside the budget). Timers are stored as u32 milliseconds (wrapping; every timer of this specification is below 2^31 ms), although the API passes u64 now_ms. A stored time (for example the time the last HELLO was taken) that is 2^31 ms or more in the past must be treated as long past, not as in the future. When 2^31 ms or more pass between two entry points, every running timer counts as due. Sizes are for a 32-bit target with 4-byte pointers; a part is padded at its end to a multiple of 4. The session is 76 bytes because it keeps the last now (u64), since the next-deadline query takes no time argument, and it also holds the can-send flag, the time the last frame was taken and 16-bit codec ids; the reassembly slot is 16 bytes because it keeps the message id.

| Part | Bytes each (32-bit) | Count with the defaults | Bytes |
|---|---|---|---|
| Session (once) | 76 | 1 | 76 |
| Configuration kept (once) | 64 | 1 | 64 |
| Stream decoder (once) | 8 | 1 | 8 |
| Per channel, C | 28 | 4 channels | 112 |
| Per reassembly slot, R (rx_slots + 1) | 16 | 2 + 1 | 48 |
| Per transmit slot, T (tx_slots + 1) | 24 | 2 + 1 | 72 |
| Per issued call, I | 20 | 4 | 80 |
| Per served call, S | 8 | 4 | 32 |
| Sum without counters | | | 492 |
| Counters (35 x u32) | 140 | 1 | 140 |
| Sum with counters | | | 632 |

These are the figures of a build without streaming and security.

state = fixed + channels x C + (rx_slots + 1) x R + (tx_slots + 1) x T + max_calls x (I + S) [+ counters], with fixed = 76 + 64 + 8 = 148.

The budgets are fixed numbers (the last two columns of the table below).

| Case | Sum without counters | Sum with counters | Budget without counters | Budget with counters |
|---|---|---|---|---|
| Defaults (4 channels, 2 + 1 and 2 + 1 slots, 4 + 4 calls) | 492 | 632 | 512 | 652 |
| Small device (2 channels, 1 + 1 and 1 + 1 slots, 2 + 2 calls) | 340 | 480 | 352 | 492 |

**With streaming (measured by the C core, 32-bit target).** An issued call entry is 20 to 28 bytes (I: 20 without streaming, 28 with it), a served call entry 8 to 16 bytes (S: 8 without, 16 with), and the kept block (the configuration kept) 64 to 72 bytes (72 with streaming, because it holds the two item handlers). Each entry keeps 8 more bytes (sent, limit, received, consumed, granted, flags, padding), so max_calls x (I + S) uses 44 bytes a call pair. Nothing else grows, and no buffer is added. The defaults (4 + 4 calls) add 64 bytes for the entries and 8 for the kept block, the small device 32 and 8. The sums below apply the formula above to these sizes; the budgets are the ones the C core holds itself to.

| Case, with streaming | Sum without counters | Sum with counters | Budget without counters | Budget with counters |
|---|---|---|---|---|
| Defaults (4 channels, 2 + 1 and 2 + 1 slots, 4 + 4 calls) | 564 | 704 | 576 | 716 |
| Small device (2 channels, 1 + 1 and 1 + 1 slots, 2 + 2 calls) | 380 | 520 | 384 | 524 |

**With security (estimate, not measured).** About 230 bytes more per link: two 32-byte keys, the two counters, the replay window (the highest counter and a 64-bit map), and for the handshake the hash, the chaining key and the ephemeral key of 32 bytes each, and a few flags. A build with security also keeps 4 more counters (39 x u32 = 156 bytes, 16 more). Both are added to a figure above for a build that has the feature. The inner packet of a SEALED packet needs a buffer of up to own max_packet - 21 bytes where the receiver cannot decrypt in place (section 10.9); it is not in the 230 bytes, and the RAM sum below does not include it.

RAM per connection = state budget + reassembly slots x max_message + transmit slots x max_message + 64 (channel 0 receive) + 64 (channel 0 transmit). Defaults (2 + 2 slots of 1024): 512 + 2048 + 2048 + 128 = 4736 bytes, or 4876 with counters (652 + 4224). A small device with 1 + 1 slots of 256: 352 + 256 + 256 + 128 = 992 bytes, under 1 KB, or 1132 with counters (492 + 640). A runtime MAY be built without counters (they are local); a conformance run needs them. A stream binding (boundaries false) adds its frame buffer of Fmax bytes (section 4.4), which these sums do not include. The sums use the state budget of a build without streaming and security; a build with a feature uses the figures above.

## 14. State machines

The tables are the complete definition. The diagrams show the main paths only: every edge has a cell in the table that follows it, but not every cell is drawn as an edge. In every table, "drop" means drop silently and count the reason unless a send is named.

### 14.1 Session

<p align="center">
  <img src="assets/session.svg" alt="A session opens in three steps; a lost session goes back to HELLO, and a lost transport or a close goes back to CLOSED." width="900">
</p>

The diagram shows how a session opens and how it ends; what each HELLO and SETUP does inside a state is in the table. It shows a session that is not protected: on a required side the handshake of section 10.3 runs between ESTABLISHED and OPEN, and the rows below give it.

| From | Event | To | Action |
|---|---|---|---|
| CLOSED | transport up | HELLO | new nonce, peer_nonce unknown, send HELLO (section 8.2) |
| HELLO | valid HELLO whose echo is not my nonce | HELLO | record peer_nonce and sizes; reply rule (steps 3 and 5) |
| HELLO | valid HELLO of another nonce than the recorded one | HELLO | overwrite peer_nonce (step 3) |
| HELLO | HELLO with my own nonce | HELLO | drop (BAD_HELLO), replace the nonce, send nothing (step 1) |
| HELLO | incompatible HELLO | HELLO | record the nonce as incompatible, tell the application, one reply per nonce (step 3) |
| HELLO | valid HELLO that echoes my nonce | ESTABLISHED | freeze sizes, start setup_timeout, send one HELLO with E = 1, queue SETUP; a required side starts the handshake instead (step 3, section 10.3) |
| ESTABLISHED, required, not keyed | the handshake gives this side its keys (Split) | ESTABLISHED, keyed | queue SETUP with seq 1, sealed (section 10.3) |
| ESTABLISHED | my SETUP acked OK and the peer's SETUP processed | OPEN | section 8.6 |
| ESTABLISHED, OPEN | HELLO of another nonce that does not echo mine | same | keep the session, send a HELLO subject to the HELLO rate (step 2(b)) |
| ESTABLISHED, OPEN | HELLO with my own nonce | same | drop (BAD_HELLO), nothing sent (step 1) |
| ESTABLISHED | SETUP refused | ESTABLISHED | stop setup_timeout, tell the application, it decides (section 8.6) |
| ESTABLISHED, required | SECURE message refused (given or received), the unit floor of 41, the own key or the crypto interface fails | ESTABLISHED, secure_refused | SECURITY_REFUSED at once, once with the status, queue no SETUP; a side that holds keys clears them (not keyed from now on); setup_timeout keeps running; never OPEN (sections 8.6 and 10.3) |
| ESTABLISHED, required, secure_refused | a SECURE message arrives | same | answer UNSUPPORTED, process nothing, no event (the status it reported, for a side that did not start); a d = 255 copy gets its final ACK again, plain (section 10.3) |
| ESTABLISHED, required, secure_refused | a SEALED packet arrives | same | drop (NO_KEYS) (section 3.7) |
| ESTABLISHED, required, secure_refused | setup_timeout ends | HELLO | session lost (SETUP_TIMEOUT), new nonce, a new handshake in the next session (sections 8.6 and 8.7) |
| ESTABLISHED, OPEN | session lost, transport up | HELLO | section 8.7, new nonce; keys and replay window cleared |
| HELLO | transport down, or local close | CLOSED | at once; nothing sent or reported (sections 8.5 and 8.7) |
| ESTABLISHED, OPEN | transport down | CLOSED | at once, session lost (TRANSPORT_DOWN) |
| ESTABLISHED, OPEN | local close | CLOSED | the CLOSE is queued and is the next packet returned; a required side that is not keyed (secure_refused included) sends none (section 8.5) |

Session lost is caused by RETRIES, CLOSE_RECEIVED, SETUP_TIMEOUT, MTU, SECURITY (a counter used up, section 3.7, or a failed seal, section 10.3), or PEER_RESTART, a peer restart proven by an echo of my nonce (section 8.2 step 2, case (a)); LOCAL_CLOSE and TRANSPORT_DOWN are also session losses, but end in CLOSED. The packet-by-state table is section 8.3; HELLO transitions are section 8.2. In every table of this section an event whose cell says only drop, ignore, none or n/a is not a transition.

### 14.2 Sender of one acknowledged message (per channel)

<p align="center">
  <img src="assets/sender.svg" alt="A message goes from Idle through Sending and Waiting back to Idle; a BUSY peer delays it, a timer resends it, and without retries left the session is lost." width="900">
</p>

The diagram shows the way of one message. A BUSY, an "any but BUSY" status and the last retry can also come while the state is still Sending. The 9th BUSY, progress ACKs and a lost session are in the table.

| Event | Idle | Sending | Waiting | BusyWait |
|---|---|---|---|---|
| send call | accept; go to Sending, unless a WOULD_BLOCK condition of section 6.7 holds (then WOULD_BLOCK and the state is unchanged) | WOULD_BLOCK (section 6.7) | WOULD_BLOCK (section 6.7) | WOULD_BLOCK (section 6.7) |
| matching final ACK OK | drop (UNSOLICITED_ACK) | complete, Idle | complete, Idle | drop (UNSOLICITED_ACK) |
| matching final ACK BUSY | drop | BusyWait; for the 9th send: Idle, completion by section 6.6 | same | drop |
| matching final ACK other | drop | report status, Idle | report status, Idle | drop |
| progress ACK | drop | section 6.3 (only advances; a repeat or stale offset is ignored) | same, state unchanged | drop |
| ACK with another seq | drop | drop | drop | drop |
| HELLO, DATA | not for this machine | | | |
| timer expiry | none | retransmit (state Sending) or Lost | retransmit (state Sending) or Lost | n/a (BUSY timer instead) |
| BUSY timer | n/a | n/a | n/a | resend as new message, Sending (the slot was kept) |
| last packet taken | n/a | Waiting | n/a | n/a |
| session lost | none | report "session lost", Idle | same | same |

"Matching" is section 6.3: the seq equals that of the message in flight and a packet of it was taken. A message that was accepted but has no packet taken yet (state Sending before its first packet is taken), and a message in BusyWait, match no final ACK: it is dropped (UNSOLICITED_ACK). A BUSY for the 9th send ends the message as section 6.6 says: a SETUP, a REPLY and a CANCEL have no completion, so nothing is reported for them.

### 14.3 Receiver slot (per channel and ACKREQ space)

<p align="center">
  <img src="assets/receiver.svg" alt="The first fragment takes a slot, each next fragment fills it, and the slot is free again when the message is complete, given up or the session is lost." width="900">
</p>

The diagram shows a message that needs a slot; one that fits in a single packet takes none. What counts as "given up" is in the table.

| Packet | Free | Filling |
|---|---|---|
| whole message | no slot (section 6.2) | a current whole message of the same key frees the slot and is processed as whole |
| first fragment, current message | complete in one packet: no slot (section 6.2). Otherwise take a slot (TOO_LARGE, BUSY, MALFORMED and UNKNOWN_ID answers need none) | with the seq of the slot: the paragraph below the table. Best effort: an accepted newer seq frees the old slot, then as Free; a stale seq is dropped (STALE_SEQ, section 5.2) before the slot is looked at |
| continuation fragment | acknowledged (d = 0): final ACK BUSY (section 6.2); best effort: drop (NO_SLOT) | at next_offset: copy, restart the timer; every other case (duplicate, gap, length past total_len) is a row of the table in section 6.2 |
| copy of the finished message (d = 255) | repeat the final ACK; count STALE_SEQ (section 5.2) | repeat the final ACK; count STALE_SEQ |
| ACK, HELLO | not for this machine | |
| timer | none | restart and expiry: section 6.2 (free silently after 3000 ms without a fragment) |
| session lost | none | free |

A first fragment with the seq of the slot (acknowledged) runs steps 1 to 6 of section 5.4 like any first fragment. An unknown kind is answered UNSUPPORTED and a header error MALFORMED; the answer ends the message of that seq, frees the slot and the reserved callee entry, and no progress ACK is sent. A payload longer than total_len is dropped (BAD_FRAGMENT) and the slot stays. A payload equal to total_len is a whole message (row "whole message"). A shorter payload is a repeat, whatever its total_len and its bytes: drop (STALE_SEQ), progress ACK if in use, slot unchanged.

A packet whose seq differs from the slot's seq is treated as having no slot (section 6.2). The timer restart of a duplicate or a gap is not a transition.

### 14.4 Caller side of a call

<p align="center">
  <img src="assets/caller.svg" alt="A call waits for its REPLY, may send and receive stream items meanwhile; the REPLY may come before the REQUEST's ACK, and a deadline, a cancel or a failed stream message ends the call early." width="900">
</p>

The diagram shows the main streaming paths as one dashed loop; "done" is the end, not a state, and the table is the complete definition. A lost session ends every state; that and the BUSY cases are in the table.

Replied is not visible to the application: the call is complete (section 7.4, which also gives the results of cancel()). The rows from "ITEM, END or RGRANT final ACK OK" down are for streaming calls (section 7.7). "In flight" means that a packet of the message was taken and it has no final ACK.

| Event | Issued | Waiting | Replied | Cancelling |
|---|---|---|---|---|
| REQUEST final ACK OK | Waiting | n/a | free | send the CANCEL |
| REQUEST final ACK BUSY | resend as new message (section 6.6) | n/a | free; no resend | do not resend; free the entry; send no CANCEL |
| REQUEST final ACK other (8..15: INTERNAL) | complete with the status of section 7.5; free; no CANCEL | n/a | free | do not resend; free the entry; send no CANCEL |
| ITEM, END or RGRANT final ACK OK | n/a | nothing more; the next message of the call may take the position | free | send the CANCEL |
| ITEM, END or RGRANT final ACK BUSY | n/a | resend as new message (section 6.6; an END or an RGRANT is built again when taken); the 9th send answered BUSY: complete with RESOURCE_EXHAUSTED, then as for "other" | free; no resend | do not resend; send the CANCEL |
| ITEM, END or RGRANT final ACK other | n/a | complete with the status of section 7.5; Cancelling, and the CANCEL goes (section 7.4) | free | do not resend; send the CANCEL |
| REPLY received (acknowledged) | complete with its status; Replied | complete; free (Replied when a message of the call is in flight) | drop; answer OK | drop; answer OK |
| RITEM received | deliver (section 7.3); outside the window: MALFORMED | same | drop; answer OK | drop; answer OK |
| GRANT received | limit = the value (section 7.7); answer OK | same | drop; answer OK | drop; answer OK |
| application: send ITEM or END | WOULD_BLOCK (the REQUEST holds the position) | accept (section 7.7), or WOULD_BLOCK, or a rejection of section 6.7 | "no such call" | "no such call" |
| application: reply stream item consumed | grant pending when due (section 7.7) | same | no effect | no effect |
| deadline expiry | complete DEADLINE_EXCEEDED; Cancelling (if the REQUEST waits for a BUSY resend: free, no resend, no CANCEL) | same | none | none |
| cancel() | complete CANCELLED; Cancelling (if the REQUEST waits for a BUSY resend: free, no resend, no CANCEL; if it is still queued: next row) | same | none; returns "no such call" | returns OK, no effect |
| REQUEST still queued, not yet taken: cancel or deadline | complete CANCELLED or DEADLINE_EXCEEDED; the REQUEST is dropped, the entry is freed, no CANCEL; its seq is given back (next_ack set back, section 5.2) | n/a | n/a | n/a |
| CANCEL final ACK, any status but BUSY | n/a | n/a | n/a | free |
| CANCEL final ACK BUSY | n/a | n/a | n/a | resend by section 6.6 (as a new message, next seq); free when the 9th send is answered BUSY |
| session lost | complete UNAVAILABLE; free | same | free | free |

On cancel(), on a deadline expiry and on a REPLY, the messages of the call that are queued with no packet taken (an ITEM in its transmit slot, an END, a pending RGRANT) are dropped and their seq is given back (section 5.2); an ITEM, an END or an RGRANT that waits for a BUSY resend is dropped too (section 6.6; it holds no seq). The CANCEL goes when section 7.4 says so.

### 14.5 Callee side of a call

<p align="center">
  <img src="assets/callee.svg" alt="A REQUEST is delivered and handled once, the handler may exchange stream items meanwhile, and the call ends with a REPLY; it ends early when it is refused, times out, is cancelled or expires." width="900">
</p>

The diagram shows how a call is served, with the main streaming paths as one dashed loop; "done" is the end, not a state, and the table is the complete definition. A lost session ends every state; that and the BUSY cases are in the table. The rows from "ITEM admitted" down are for streaming calls (section 7.7).

| Event | Reserved | Handling | Replying |
|---|---|---|---|
| REQUEST admitted (entry reserved) | the entry is reserved at once (section 5.4 step 8); this event creates Reserved | n/a (a call_id already open: MALFORMED) | n/a (same) |
| REQUEST completes (delivered) | Handling; the deadline starts; OK | n/a | n/a |
| handler returns, and reply() for this call was accepted inside it | n/a | n/a | the result is ignored: the final status is OK; a result other than OK is counted as HANDLER_BAD_RESULT (section 7.3) |
| REQUEST completes with an error answer, or its slot times out | free | n/a | n/a |
| reply() by the handler | n/a | accept into a transmit slot; Replying. The local results are those of section 6.7: NOT_OPEN while this side is not OPEN (section 7.3; the entry stays Handling), WOULD_BLOCK if the channel has an acknowledged message in flight (a stream message or an entry-built message that waits included) or no slot is free | already replied: fails locally with "no such call" |
| ITEM admitted | OK; deliver nothing (the entry is not Handling) | after END, or outside the window: MALFORMED; otherwise deliver (section 7.3); the delivery result is the final status; received + 1 when it is OK | drop; answer OK |
| END admitted | OK; deliver nothing | after END: MALFORMED; otherwise REQUEST_END (the call id) to the handler; OK | drop; answer OK |
| RGRANT admitted | OK; deliver nothing | limit = the value (section 7.7); OK | drop; answer OK |
| application: send RITEM | n/a | accept (section 7.7), or WOULD_BLOCK, or a rejection of section 6.7 | fails locally with "no such call" |
| application: request stream item consumed | n/a | grant pending when due (section 7.7) | no effect |
| RITEM or GRANT final ACK OK | n/a | nothing more | n/a |
| RITEM or GRANT final ACK BUSY | n/a | sent again as a new message (section 6.6; a GRANT is built again when taken); the 9th send answered BUSY: STREAM_FAILED (the call id, RESOURCE_EXHAUSTED) | n/a |
| RITEM or GRANT final ACK other | n/a | STREAM_FAILED (the call id, the status of section 7.5); the entry stays Handling | n/a |
| CANCEL received | n/a | tell the handler (CALL_CANCELLED, section 8.7); free; send no REPLY; drop the RITEMs and the GRANT with no packet taken (seq given back) or waiting for a BUSY resend; answer OK | no effect; answer OK |
| copy of the REQUEST (d = 255) | repeat the final ACK; deliver nothing; count STALE_SEQ (section 5.2) | same | same |
| deadline expiry | n/a (the deadline starts at delivery) | tell the handler (CALL_EXPIRED, section 8.7); free; drop the RITEMs and the GRANT with no packet taken or waiting for a BUSY resend; a later reply() fails locally with "no such call" | no effect (section 7.4) |
| REPLY final ACK OK or any other status but BUSY | n/a | n/a | free |
| REPLY final ACK BUSY | n/a | n/a | sent again as a new message (section 6.6); free when the 9th send is answered BUSY |
| session lost | free | free; no event of its own (section 8.7) | free |

## 15. Walk-throughs

Nonces: a for A, b for B. "HELLO(E, echo)" shows the E flag and echo_nonce; my_nonce is the sender's.

**Simultaneous HELLO.** Both sides come up at once. A sends HELLO(0, 0); B sends HELLO(0, 0). A receives B's: it records b; the echo is 0, not a, so A stays in HELLO; the HELLO has E = 0, so A replies HELLO(0, b). B does the same and replies HELLO(0, a). A receives HELLO(0, a) from B: the echo is a, so A is ESTABLISHED and sends its one HELLO of that moment, HELLO(1, b) (it is also the reply to E = 0). B likewise becomes ESTABLISHED and sends HELLO(1, a). Each receives a HELLO with E = 1 that echoes its own nonce and sends nothing more. At most three HELLOs per side, up to six in total. If the packets cross in another order, each side still only needs to see its own nonce echoed once.

**Lost final HELLO.** A is ESTABLISHED and its HELLO(1, b) is lost; B is still in HELLO. A queues SETUP and sends it. B drops it (NOT_ESTABLISHED) and sends HELLO(0, a) at once (stray rule, section 8.2). A receives E = 0 and replies HELLO(1, b) unless the HELLO rate of section 8.2 forbids it; then B's next repeat finds it ready. B becomes ESTABLISHED on receiving HELLO(1, b) and sends its own HELLO(1, a), which A answers with nothing. If the reply is lost too, B repeats HELLO(0, a) after 500, 1000, 2000, 4000 ms, counted from the moment each timer-driven HELLO is taken, and A answers every one that the HELLO rate allows; A's SETUP is resent after 400 ms, 800, ... If nothing gets through for setup_timeout (10000 ms), A loses the session (cause SETUP_TIMEOUT), picks a new nonce and starts again at HELLO; B in state HELLO takes the new nonce of A from its next HELLO. The retry time of the SETUP is longer (section 6.5), so with the default timers SETUP_TIMEOUT ends the session first.

**Peer restart in the middle of a message.** A is sending a fragmented acknowledged message to B; B has accepted three fragments and reboots. A is OPEN and knows b1.

1. B comes up with nonce b2 and sends HELLO(0, 0). A sees a valid HELLO whose nonce differs, but its echo is 0, not a1: case (b). A keeps the session and sends HELLO(1, b1) (A's last HELLO was taken long before, so the 100 ms limit allows it).
2. B (state HELLO) records a1 and A's sizes; the echo b1 is not b2, so B stays in HELLO; E = 1 but no echo of b2, so by the reply rule B sends HELLO(0, a1).
3. A sees a HELLO with the nonce b2 that echoes a1, its own nonce: case (a), the peer restarted. A loses the session (the message completes with "session lost", all slots and sequence state are cleared), picks a2, state HELLO, records b2 and B's sizes. The echo a1 is not a2, so A stays in HELLO and, E being 0, replies HELLO(0, b2).
4. B sees its nonce b2 echoed: B is ESTABLISHED and sends HELLO(1, a2).
5. A sees a2 echoed: A is ESTABLISHED and sends HELLO(1, b2); B receives it with E = 1 echoing its own nonce and sends nothing. SETUP follows on both sides.

Fragments of the old session that arrive at B before it is ESTABLISHED are dropped (NOT_ESTABLISHED) and answered with a HELLO (stray rule, section 8.2); on a CRC binding fragments that arrive later fail the CRC because the prefix changed with the nonces (section 4.3). Link does not send the message again; the application decides. If B had been the sender, A's slot is freed at step 3 and nothing is delivered. The proof of step 3 costs one round trip.

**Repeated old HELLO.** A and B are OPEN with nonces a and b. On a binding that does not keep order, a late copy of an old HELLO of B (nonce b0 of an earlier attempt, echo 0) reaches A. A sees a valid HELLO whose nonce differs from b and whose echo is not a: case (b). A keeps the session, records nothing and sends HELLO(1, b) if the HELLO rate allows it, otherwise nothing. B receives it with the same peer nonce, E = 1 and its own nonce echoed: B sends nothing. The session is untouched and the cost is at most one HELLO. The same happens for a HELLO from a peer that has not seen a yet.

An old HELLO can also establish a side wrongly. A is in state HELLO with nonce a, and a late copy of an old HELLO of B (nonce b0 of an earlier attempt) that echoes a reaches it: by step 3 A is ESTABLISHED with peer_nonce b0, queues its SETUP and sends HELLO(1, b0). The real B has another nonce, b1, and corrects A through step 2: its HELLO that echoes a is case (a) and resets A, which starts again at HELLO. If that correcting HELLO is lost, or is not sent because of the HELLO rate, A is not corrected: its SETUP does not get through to a peer that uses b0, and the session ends by setup_timeout (section 8.2 step 3, section 8.6). This needs an unordered binding.

A reordered old HELLO that already echoes my current nonce is different. B has nonce b and is OPEN with A's nonce a1. An earlier attempt of A (nonce a0) had reached ESTABLISHED and sent HELLO(1, b); A then lost that session and started again with a1. A late copy of HELLO(1, b) with nonce a0 reaches B: the nonce differs from a1 and the echo is b, so B takes it for a restart (case (a)) and loses the session. The rule is section 8.2 step 2.

**Duplicate after a reconnect.** The connection drops and both sides start again at HELLO with new nonces. BLE: nothing of the old connection can arrive. A CRC binding: a DATA packet of the old session that arrives after the new session is ESTABLISHED fails the CRC, because the prefix changed with the nonces (counted CRC, nothing sent); one that arrives while this side is still in HELLO is not CRC-checked, is dropped (NOT_ESTABLISHED) and gets a HELLO by the stray rule. An old HELLO that arrives late is answered as in "Repeated old HELLO".

Worked case: session 1 has nonces A = 2, B = 4; session 2 has A = 3, B = 5. In session 1, B sent the X1 packet `10 10 07 20 08 CC 21 10 90 1C` (section 16). With the prefix B then A of session 1, `04 00 00 00 02 00 00 00`, its CRC is 0x62951533 (trailer `33 15 95 62`). A copy of it arrives in session 2, where A checks it with the prefix `05 00 00 00 03 00 00 00`, and the CRC is 0x10C842A4. The two differ, so the old packet is dropped (CRC).

**Reflected packet.** On a CRC binding, a DATA packet that A sent comes back to A. A checks it with the prefix (B nonce, A nonce), not the (A nonce, B nonce) it was built with, and drops it (CRC). With the X1 nonces (A = 0x11223344, B = 0xA1B2C3D4) and the X2 REQUEST packet `12 21 00 21 01 00 88 27 08 D0 0F`: built with the prefix `44 33 22 11 D4 C3 B2 A1`, its CRC is 0xE3474C81; checked with the prefix `D4 C3 B2 A1 44 33 22 11`, it is 0x0E55CEEA. A reflected HELLO is stopped by the own-nonce test (section 8.2 step 1).

**Reply lost.** A calls B as in X2 over BLE (both RELIABLE, ack_timeout 2000 ms). B's handler runs once; the final ACK for the REQUEST arrives; B sends the REPLY and its copy is lost. After 2000 ms B sends the same REPLY bytes again (same seq). A had not seen it, so d = 0: A delivers it, the call completes OK, A sends the final ACK. If instead A's final ACK is lost: B sends the REPLY again after 2000 ms; A's expected seq for that channel moved on, d = 255, so A sends the final ACK again and delivers nothing. The handler never runs twice. If the REPLY is still missing at 5000 ms, A's deadline fires: DEADLINE_EXCEEDED, then CANCEL after the REQUEST transfer has ended; B's entry is in Replying, so the CANCEL changes nothing and is answered OK; B's own deadline expiring in Replying has no effect either (section 7.4). A drops the late REPLY and answers it OK.

**Duplicate after ACK lost.** A sends the acknowledged publish `12 10 FF 20 01` (control 12, channel 1 kind 0, seq 255, id 32, payload byte 01) on channel 1. B delivers it, expected becomes 0, last_status OK, and sends the final ACK `20 10 FF`, which is lost. After ack_timeout A sends the identical packet. B computes d = (255 - 0) mod 256 = 255: it sends `20 10 FF` again and delivers nothing (counted STALE_SEQ). A completes with OK.

**Seq wrap, 255 to 0.** A's next acknowledged message on the channel takes seq 0: `12 10 00 20 02` (id 32, payload byte 02). B has expected = 0, so d = 0 and it is delivered; B answers `20 10 00` and expected becomes 1. A delayed copy of seq 255 arriving now has d = 254: dropped (STALE_SEQ), nothing sent. A copy of seq 0 has d = 255: the final ACK is repeated (counted STALE_SEQ). Best-effort space: with last_be = 255, a message with seq 0 has (255 - 0) mod 256 = 255, which is not below 16: accepted, last_be = 0. A delayed copy of seq 255 now has (0 - 255) mod 256 = 1, below 16: stale, dropped (STALE_SEQ). After a burst of 100 lost messages the next one has a distance of 155 and is accepted at once; the worst case is a burst of 240 lost messages, after which the next 16 messages are stale (distances 15 down to 0) and the 17th is accepted.

**Reassembly timeout against a retransmission.** A sends the acknowledged PUBLISH of X4 (id 35, 40 bytes, packets of 20 bytes) on channel 3 with seq 0 to B. B takes packet 1, `13 30 00 00 28 23 00 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D`, and holds a slot (time t0). A higher-priority channel then starves channel 3, so that A sends no further packet of the message for a while.

*Both sides RELIABLE* (B answers nothing to packet 1; A's ack_timeout is 2000 ms). A's retransmission timer was armed when packet 1 was taken, so it fires 2000 ms after packet 1 was taken (about t0 + 2000 ms), before B's reassembly timeout of 3000 ms. A sets next_offset to acked_offset, which is 0, and repeats the message from offset 0 as soon as the channel is served (section 6.4); the timer is armed again only when that packet is taken. If A resumes before t0 + 3000 ms, B still holds the slot: the repeated packet 1 (offset 0, below next_offset 14) is a duplicate, dropped (STALE_SEQ), and it restarts the reassembly timer; packet 2 (offset 14, equal to next_offset) is accepted, packet 3 is accepted and completes the message. B delivers it once and answers the final ACK `20 30 00`. If A sends nothing for more than 3000 ms (the channel stays starved), B's timer frees the slot silently at t0 + 3000 ms; the seq is not consumed. A packet that arrives at exactly t0 + 3000 ms finds no slot, because every entry point first runs the timers that are due (section 1). A's timer has fired meanwhile, so A resumes with the first fragment, packet 1, which finds no slot and takes a new one (second row of the table in section 6.2); the transfer completes without a BUSY. So with both sides RELIABLE the BUSY answer for a missing slot is not expected here (section 6.2).

*Progress ACKs in use* (B's frag_window 2). B answers packet 1 with `21 30 00 0E` and A's acked_offset is 14. The higher-priority channel starves channel 3 for more than 3000 ms, so that no fragment of the message reaches B (a duplicate or a gap would restart the timer), and B's timer frees the slot silently at t0 + 3000 ms; the seq is not consumed. A's timer (400 ms) has fired meanwhile and set next_offset to the acked_offset 14, so when A goes on it resumes at offset 14. It sends packet 2, `13 30 00 0E 0E 0F 10 11 12 13 14 15 16 17 18 19 1A 1B 1C 1D`, and packet 3, `13 30 00 1E 1E 1F 20 21 22 23 24 25 26 27` (with a window of 2 and acked_offset 14, A may send both at once). Packet 2 has d = 0, offset 14 and finds no slot, so B answers with final ACK BUSY: `20 31 00` (control 20 final ACK; 31 channel 3, status 1 BUSY; 00 seq 0). The seq is consumed (expected 1, last_status BUSY). Packet 3 has d = 255 and repeats the same `20 31 00` (counted STALE_SEQ); there is one pending ACK, so one or two copies leave B. A receives `20 31 00`, which matches seq 0 in flight: it keeps the slot (BusyWait) and, by section 6.6, sends the message again as a new message 100 ms after the BUSY ACK, with the next seq: `13 30 01 00 28 23 00 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D`, `13 30 01 0E 0E 0F 10 11 12 13 14 15 16 17 18 19 1A 1B 1C 1D`, `13 30 01 1E 1E 1F 20 21 22 23 24 25 26 27`. A second copy of `20 31 00` matches nothing in flight and is dropped (UNSOLICITED_ACK). B has d = 0 for seq 1, takes a new slot at the first fragment and delivers the message once: it answers `21 30 01 0E` and `21 30 01 1E` on the way, and the final ACK is `20 30 01`.

**Different name tables.** A has n = 3 and B has n = 3, but the third entries differ: the "Diverged" row of the table in section 9.3. The session opens, both applications are told NAMES_DIFFER and PING works. A PUBLISH with id 32 is rejected locally by its sender (UNKNOWN_ID, nothing is sent), and so is a call to it; one that reaches the peer anyway is answered UNKNOWN_ID, and a call that receives that final ACK completes with UNIMPLEMENTED (section 7.5). If instead B's table only extends A's (A has n = 2), see the row "One a prefix of the other".

**A server stream with W = 2 and a slow consumer.** A, the caller (W = 2), has called a method with a reply stream on channel 3, as in X8. B, the callee, sends the items. In the reply stream B is the sender (sent 0, limit 2: A's W, known from its HELLO) and A the receiver (received 0, consumed 0, granted 2).

1. B sends RITEM 1 and then RITEM 2, one at a time: an item waits for the final ACK of the one before it (window 1, section 6.1). Each is inside the window (received 0, then 1, against granted 2) and is delivered; A answers OK. Now B has sent 2 = limit, and A has received 2, consumed 0, granted 2: it holds two unconsumed items, which is the bound W.
2. B's application offers item 3. B's send call finds sent = limit and returns WOULD_BLOCK (section 6.7), which sets the can-send flag. Nothing is sent: no BUSY, no resend, and no timer runs for the credit.
3. A's application is slow. A's current limit is (0 + 2) = 2, equal to granted: below the threshold ceil(2 / 2) = 1, so A sends nothing. The clock that runs is the deadline of the call, 5000 ms from the REQUEST: it covers the call with its streams, so a consumer that stays slow ends the call with DEADLINE_EXCEEDED at A and CALL_EXPIRED at B (section 7.7).
4. A's application takes item 1: consumed 1, current limit 3, granted 2; 3 - 2 = 1 >= 1, so a grant is pending. A sends its pending final ACK first (section 5.5) and then takes the RGRANT, which carries the current limit, 3; granted becomes 3. B answers OK, finds (3 - 2) mod 256 = 1 <= 15 and sets limit = 3. B reports CAN_SEND, and its application sends item 3 (sent 3 = limit).
5. Item 3 reaches A: received 2 is not granted 3, so it is inside the window; it is delivered and received is 3. A's application then takes items 2 and 3 together: consumed 3, current limit 5, granted 3; 5 - 3 = 2 >= 1. The RGRANT that is taken carries 5. Had a grant for 4 been waiting, the newer limit would have replaced it. B finds (5 - 3) = 2 and sets limit = 5.
6. A faulty sender that sends item 6 when A has received 5 = granted 5 gets MALFORMED at admission; nothing is stored, and the call goes on.

**A CANCEL while an ITEM is in flight.** A, the caller, has called a method with a stream in each direction on channel 3 (REQUEST without payload, call_id 1, deadline 5000 ms; both sides RELIABLE, ack_timeout 2000 ms). B's W is 2, so A starts the request stream with sent 0, limit 2; A's W is 2 as well, so B's reply stream has limit 2 (step 6).

1. The REQUEST (seq 0) has the final ACK OK. A sends ITEM 1 (seq 1; sent 1) and gets the final ACK OK. B delivers it; its application has not consumed it yet, so B sends no grant.
2. A sends ITEM 2 (seq 2; sent 2 = limit). B delivers it, and its final ACK is lost. The ITEM holds the channel's position at A; its retransmission timer runs.
3. A's application calls end(); the END reserves the position behind ITEM 2. Then A's application calls cancel(). The call completes with CANCELLED at once; the entry is Cancelling. The END is dropped (it was queued with no packet taken, so it has no seq to give back). A CANCEL is needed, because the REQUEST had its final ACK OK and no REPLY has come (section 7.4). It reserves the position: ITEM 2 holds it. A send of the application on channel 3 now returns WOULD_BLOCK, and a send of an item or END returns "no such call".
4. After 2000 ms A sends ITEM 2 again, byte for byte. B has d = 255: it sends the final ACK again, delivers nothing and counts STALE_SEQ (section 5.2).
5. The final ACK OK reaches A: the position passes to the CANCEL. A takes it (seq 3): `12 33 03 01 00`. B finds the call HANDLING: it tells its handler CALL_CANCELLED, frees the entry, drops the RITEMs and the GRANT that it had queued, sends no REPLY and answers OK. A frees its entry at that final ACK.
6. An RITEM that B sent before it saw the CANCEL is in flight toward A, and it reaches A in state Cancelling. A answers OK and delivers nothing (section 5.4 step 8). B's entry was freed in step 5, so that RITEM ends by this final ACK and nothing is reported (section 7.7).

B's handler received items 1 and 2 once each, and then CALL_CANCELLED. If the final ACK of ITEM 2 had been BUSY (the handler could not take it now), A would not send it again: the call is cancelled, the position would pass to the CANCEL at once, and item 2 would never be delivered. The same happens for a deadline in place of cancel(), with DEADLINE_EXCEEDED in place of CANCELLED.

## 16. Worked examples

All bytes below were computed by a script from the rules of this specification. Hex is written as bytes separated by spaces. A_nonce = 0x11223344 (A is the phone), B_nonce = 0xA1B2C3D4 (B is the device).

### X1 Temperature reading (best effort publish; BLE and serial)

Values: channel 1, seq 7 (best-effort space), id 32, payload = 6 bytes of a protobuf message (field 1 sint32 value 2150, which is zigzag 4300; field 2 uint32 value 3600).

**BLE.** One notification, or one write, of 10 bytes (overhead 4, payload 6):

| Bytes | Field | Meaning |
|---|---|---|
| 10 | control | format 0, type 1 DATA, flags 0: whole, best effort |
| 10 | channel, kind | channel 1 (high nibble), kind 0 PUBLISH (low nibble) |
| 07 | seq | 7, best-effort space of channel 1 |
| 20 | id | varint 32, table position 1 |
| 08 CC 21 | payload | field 1, wire type 0, sint32 2150: 08 is the tag, CC 21 is varint 4300 |
| 10 90 1C | payload | field 2, wire type 0, uint32 3600: 10 is the tag, 90 1C is varint 3600 |

Packet: `10 10 07 20 08 CC 21 10 90 1C`

**Serial** (boundaries false, integrity false: CRC trailer then COBS frame). B, the device, sends the reading, so the prefix is the sender's nonce B = 0xA1B2C3D4, then the receiver's nonce A = 0x11223344, as little-endian bytes `D4 C3 B2 A1 44 33 22 11`.

| Bytes | Field | Meaning |
|---|---|---|
| D4 C3 B2 A1 44 33 22 11 | CRC input, part 1 | prefix, 8 bytes (not sent) |
| 10 10 07 20 08 CC 21 10 90 1C | CRC input, part 2 | the packet above, 10 bytes |
| 21 D1 C6 21 | CRC trailer | CRC-32/ISO-HDLC of the 18 input bytes = 0x21C6D121, little-endian |

Frame content (packet then trailer, 14 bytes): `10 10 07 20 08 CC 21 10 90 1C 21 D1 C6 21`

| Bytes | Field | Meaning |
|---|---|---|
| 0F 10 10 07 20 08 CC 21 10 90 1C 21 D1 C6 21 | COBS block | code 15, then 14 data byte(s); no zero byte occurs, so this is the only block |
| 00 | delimiter | ends the frame |

On the wire (16 bytes): `0F 10 10 07 20 08 CC 21 10 90 1C 21 D1 C6 21 00`. Overhead of the serial binding for this packet: 4 (CRC) + 1 (COBS) + 1 (delimiter) = 6 bytes. A reading sent once a second follows an idle gap of 100 ms or more, so its unit starts with one more `00` (17 bytes, section 4.4): `00 0F 10 10 07 20 08 CC 21 10 90 1C 21 D1 C6 21 00`.

### X2 Command and reply (request, final ACK, reply, final ACK)

Phone A calls method id 33 (table position 2) on device B: channel 2, call_id 1, deadline 5000 ms, payload = protobuf field 1 uint32 2000 (08 D0 0F). Both directions use sequence 0 of the acknowledged space of channel 2. BLE, no CRC.

**Step 1, A to B, REQUEST** (11 bytes: header 8, payload 3):

| Bytes | Field | Meaning |
|---|---|---|
| 12 | control | type 1 DATA, flags: ACKREQ |
| 21 | channel, kind | channel 2, kind 1 REQUEST |
| 00 | seq | 0, acknowledged space of channel 2, A to B |
| 21 | id | varint 33 |
| 01 00 | call_id | u16 little-endian, 1 |
| 88 27 | deadline_ms | varint 5000 (0x88 = 0x08 with continuation bit, 0x27 = 39; 8 + 39 * 128 = 5000) |
| 08 D0 0F | payload | field 1 uint32 2000 |

Packet: `12 21 00 21 01 00 88 27 08 D0 0F`

**Step 2, B to A, final ACK** (the handler was found and called): `20 20 00` = control 20 (type 2 ACK, final), channel and status 20 (channel 2, status 0 OK), seq 00 (acknowledges seq 0).

**Step 3, B to A, REPLY** (9 bytes: header 6, payload 3). B's own sequence 0 of the acknowledged space of channel 2, B to A:

| Bytes | Field | Meaning |
|---|---|---|
| 12 | control | DATA, ACKREQ |
| 22 | channel, kind | channel 2, kind 2 REPLY |
| 00 | seq | 0, B to A direction |
| 01 00 | call_id | 1, the call of step 1 |
| 00 | status | 0 OK |
| 08 D0 0F | payload | response: field 1 uint32 2000 |

Packet: `12 22 00 01 00 00 08 D0 0F`

**Step 4, A to B, final ACK** of the reply (A completes the call with OK at step 3, before this packet is sent): `20 20 00` = control 20 (final ACK), channel and status 20 (channel 2, status 0 OK), seq 00.

### X3 Handshake on BLE, A starts first, then SETUP

A (phone, nonce 0x11223344) and B (device, nonce 0xA1B2C3D4) on BLE, no CRC. A: max_packet 244, max_message 1024, frag_window 8, RELIABLE, n = 3. B: max_packet 244, max_message 256, frag_window 4, RELIABLE, n = 3. The NAMES digest 0x14BBBE7F (k = 3) and the SCHEMA digest 0xBCA9AFE5 are opaque constants taken from generator.md section 5 (the example table of three entries); a runtime does not compute them. B's own transport-up HELLO has not been sent yet when A's first HELLO arrives (HELLO content is built when it is taken), so B's first HELLO already echoes A.

| A step 1 | B step 2 | A step 3 | B step 4 | Field | Meaning |
|---|---|---|---|---|---|
| 00 | 00 | 01 | 01 | control | bit 0 = E |
| 11 | 11 | 11 | 11 | versions | 0x11: highest 1, lowest 1 |
| 44 33 22 11 | D4 C3 B2 A1 | 44 33 22 11 | D4 C3 B2 A1 | my_nonce | u32 little-endian |
| 00 00 00 00 | 44 33 22 11 | D4 C3 B2 A1 | 44 33 22 11 | echo_nonce | u32 little-endian: the peer nonce last seen, or 0 |
| F4 00 | F4 00 | F4 00 | F4 00 | max_packet | u16: 244 = 0x00F4 |
| 00 04 | 00 01 | 00 04 | 00 01 | max_message | u16: A 1024 = 0x0400, B 256 = 0x0100 |
| 08 | 04 | 08 | 04 | frag_window | u8: A 8, B 4 |
| 01 | 01 | 01 | 01 | capabilities | bit 0 RELIABLE |
| 03 00 | 03 00 | 03 00 | 03 00 | names_count | u16: 3 |

1. A to B, HELLO, E=0, echo 0: `00 11 44 33 22 11 00 00 00 00 F4 00 00 04 08 01 03 00`
2. B to A, HELLO, E=0, echo = A's nonce (B has not seen its own nonce echoed): `00 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 01 03 00`. A sees its nonce echoed: A is ESTABLISHED and sends the HELLO of step 3.
3. A to B, HELLO, E=1, echo = B's nonce: `01 11 44 33 22 11 D4 C3 B2 A1 F4 00 00 04 08 01 03 00`. B sees its nonce echoed: B is ESTABLISHED and, as every side does on entering ESTABLISHED, sends one HELLO with E = 1.
4. B to A, HELLO, E=1, echo = A's nonce: `01 11 D4 C3 B2 A1 44 33 22 11 F4 00 00 01 04 01 03 00`. A received E=1 with its own nonce echoed, so it sends nothing back: the fourth HELLO is answered by nothing.

Byte 15 (capabilities) is the one byte of X3 that differs with streaming or security (X8 below and section 10.10); nothing else in X3 changes.

Both sides now send SETUP (channel 0, kind 0, ACKREQ, seq 0). Both tables are the same (n = 3, same digest), so the two SETUP packets are byte-identical. B to A:

| Bytes | Field | Meaning |
|---|---|---|
| 12 | control | DATA, ACKREQ |
| 00 | channel, kind | channel 0, kind 0 SETUP |
| 00 | seq | 0 |
| 01 06 | TLV NAMES | type 1, length 6 |
| 03 00 | k | u16 3: digest of the first 3 entries |
| 7F BE BB 14 | digest | u32 0x14BBBE7F little-endian |
| 02 04 | TLV SCHEMA | type 2, length 4 |
| E5 AF A9 BC | digest | u32 0xBCA9AFE5 little-endian |
| 03 01 | TLV CODECS | type 3, length 1 |
| 01 | codec | 1 protobuf |

5. B to A, SETUP (20 bytes, fits one packet): `12 00 00 01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03 01 01`
6. A to B, SETUP, the same 20 bytes: `12 00 00 01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03 01 01`
7. A to B, final ACK for B's SETUP (A processed it): `20 00 00` (control 20: final ACK; 00: channel 0, status OK; 00: seq 0)
8. B to A, final ACK for A's SETUP: `20 00 00`. When each side holds the final ACK OK for its own SETUP and has processed the peer's, it is OPEN.

Result of the handshake, as each side computes it:

| Item | Value |
|---|---|
| Version | min(1, 1) = 1; 1 >= max(1, 1): compatible |
| Packet size A to B | min(A transport mtu, 244); B to A: min(B transport mtu, 244) |
| Largest message A to B | 256 (B's max_message); B to A: 1024 (A's) |
| Fragment window | A may have 4 fragments outstanding toward B, B 8 toward A; unused here because both are RELIABLE |
| Names | m = min(3, 3) = 3; both NAMES have k = 3 and equal digests: ids 32, 33, 34 usable |
| Schema | digests equal: no event |
| Codec, both directions | first id of the sender's list that the receiver also lists: 1 protobuf |

### X4 Fragments: an acknowledged publish of 40 bytes in 20-byte packets

Acknowledged PUBLISH on channel 3, seq 0, id 35 (table position 4 of a larger table; X4 does not use the table of X3), payload 40 bytes 00 01 02 ... 27, packets of 20 bytes, both sides RELIABLE (no progress ACKs, no window). Every DATA packet has control 13 (DATA, ACKREQ, FRAG) and channel, kind = 30 (channel 3, kind 0 PUBLISH).

**Packet 1, A to B, offset 0** (20 bytes: header 6, payload 14):

| Bytes | Field | Meaning |
|---|---|---|
| 13 | control | DATA, FRAG, ACKREQ |
| 30 | channel, kind | channel 3, PUBLISH |
| 00 | seq | 0 |
| 00 | offset | varint 0 (first fragment) |
| 28 | total_len | varint 40: payload bytes of the whole message |
| 23 | id | varint 35: the message header, first fragment only |
| 00 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D | payload | payload bytes 0 to 13 |

Packet: `13 30 00 00 28 23 00 01 02 03 04 05 06 07 08 09 0A 0B 0C 0D`

**Packet 2, offset 14** (20 bytes: header 4, payload 16):

| Bytes | Field | Meaning |
|---|---|---|
| 13 | control | same |
| 30 | channel, kind | same; the receiver ignores it here |
| 00 | seq | 0 |
| 0E | offset | varint 14: payload bytes already sent |
| 0E 0F 10 11 12 13 14 15 16 17 18 19 1A 1B 1C 1D | payload | payload bytes 14 to 29 |

Packet: `13 30 00 0E 0E 0F 10 11 12 13 14 15 16 17 18 19 1A 1B 1C 1D`

**Packet 3, offset 30, the last fragment** (14 bytes: header 4, payload 10):

| Bytes | Field | Meaning |
|---|---|---|
| 13 | control | same |
| 30 | channel, kind | same |
| 00 | seq | 0 |
| 1E | offset | varint 30 |
| 1E 1F 20 21 22 23 24 25 26 27 | payload | payload bytes 30 to 39; offset + length = 40 = total_len: complete |

Packet: `13 30 00 1E 1E 1F 20 21 22 23 24 25 26 27`

**Packet 4, B to A, final ACK** (message delivered; ACK sent when the last byte arrived): `20 30 00`: 20 final ACK; 30 channel 3, status 0 OK; 00 seq 0.

**Variant: a link that is not RELIABLE, receiver frag_window 2.** The receiver sends a progress ACK after every ceil(2 / 2) = 1 accepted fragment, except for the last, which gets the final ACK. After packet 1: `21 30 00 0E` (21 progress ACK; 30 channel 3, status 0; 00 seq 0; 0E offset 14). After packet 2: `21 30 00 1E` (offset 30). After packet 3: the final ACK above. If packet 2 is lost, the receiver sees packet 3 at offset 30 while next_offset is 14: a gap. It drops the data and sends `21 30 00 0E` again; the sender, after ack_timeout, sends again from offset 14.

### X5 The CRC check value and a CRC over a HELLO

CRC-32/ISO-HDLC check: the CRC of the 9 ASCII bytes `31 32 33 34 35 36 37 38 39` ("123456789") is 0xCBF43926. A runtime MUST pass this check in its tests.

CRC of the first HELLO of X3 (prefix 00 00 00 00 00 00 00 00, because it is a HELLO): input = `00 00 00 00 00 00 00 00 00 11 44 33 22 11 00 00 00 00 F4 00 00 04 08 01 03 00` (26 bytes); CRC = 0x3CEFF398; trailer (little-endian) `98 F3 EF 3C`. Serial frame of that HELLO: content (18 + 4 = 22 bytes) `00 11 44 33 22 11 00 00 00 00 F4 00 00 04 08 01 03 00 98 F3 EF 3C`.

| Bytes | Field | Meaning |
|---|---|---|
| 01 | COBS block | code 1, then 0 data byte(s); an implied 00 follows unless this is the last block |
| 06 11 44 33 22 11 | COBS block | code 6, then 5 data byte(s); an implied 00 follows unless this is the last block |
| 01 | COBS block | code 1, then 0 data byte(s); an implied 00 follows unless this is the last block |
| 01 | COBS block | code 1, then 0 data byte(s); an implied 00 follows unless this is the last block |
| 01 | COBS block | code 1, then 0 data byte(s); an implied 00 follows unless this is the last block |
| 02 F4 | COBS block | code 2, then 1 data byte(s); an implied 00 follows unless this is the last block |
| 01 | COBS block | code 1, then 0 data byte(s); an implied 00 follows unless this is the last block |
| 05 04 08 01 03 | COBS block | code 5, then 4 data byte(s); an implied 00 follows unless this is the last block |
| 05 98 F3 EF 3C | COBS block | code 5, then 4 data byte(s); an implied 00 follows unless this is the last block |
| 00 | delimiter | end of frame |

On the wire (24 bytes): `01 06 11 44 33 22 11 01 01 01 02 F4 01 05 04 08 01 03 05 98 F3 EF 3C 00`. As the first frame after the transport comes up, the unit starts with one more `00` (25 bytes, section 4.4): `00 01 06 11 44 33 22 11 01 01 01 02 F4 01 05 04 08 01 03 05 98 F3 EF 3C 00`.

### X6 Header arithmetic for a 20-byte packet and the 1024-byte transfer

Header bytes of DATA packets. Columns: header bytes; payload bytes left in a 20-byte packet (BLE). The CRC trailer and the stream frame add bytes as section 4.2 says; a binding with the CRC trailer has packets of 20 bytes too.

| Packet | Header | Payload in 20 | Note |
|---|---|---|---|
| PUBLISH, whole, id 1..127 | 4 | 16 |  |
| PUBLISH, whole, id 128..16383 | 5 | 15 |  |
| REQUEST, id <= 127, deadline <= 127 ms | 7 | 13 |  |
| REQUEST, id <= 127, deadline 128..16383 ms | 8 | 12 |  |
| REQUEST, id <= 127, deadline 16384..2097151 ms | 9 | 11 |  |
| REPLY, whole | 6 | 14 |  |
| CANCEL, whole (no payload) | 5 | - | payload must be empty |
| ITEM or RITEM, whole | 5 | 15 | call_id u16, then one message of the stream (section 7.1) |
| END, whole (no payload) | 5 | - | payload must be empty |
| GRANT or RGRANT, whole (no payload) | 6 | - | call_id u16 and limit u8; payload must be empty |
| Control message on channel 0 (SETUP, PING, CLOSE) | 3 | 17 |  |
| First fragment, id <= 127, total_len <= 127 | 6 | 14 |  |
| First fragment, id <= 127, total_len 128..16383 | 7 | 13 |  |
| First fragment, id <= 127, total_len 16384..65535 | 8 | 12 |  |
| Continuation fragment, offset <= 127 | 4 | 16 |  |
| Continuation fragment, offset 128..16383 | 5 | 15 |  |
| Continuation fragment, offset 16384..65534 | 6 | 14 |  |

A short reading, unfragmented: a PUBLISH with id 1..127 has 4 header bytes and leaves 16 payload bytes in 20, best effort (control 10) and acknowledged (control 12) alike; an acknowledged one also has a separate 3-byte final ACK in the other direction.

A SEALED packet (section 3.7) is the inner packet plus 21 bytes: control 1, counter 4, tag 16. The smallest unit of a protected session is 41 bytes (section 10.3), so the inner packet is at most 20 bytes there, and at most 223 bytes at unit 244 (244 - 21). The header bytes of the inner DATA packet are those of the table above; only the room for payload in a packet changes.

Other packets: final ACK 3 bytes; progress ACK 4 bytes (offset <= 127) or 5 (128..16383); HELLO 18 bytes; SETUP with one codec 3 + 17 = 20 bytes.

A 1024-byte acknowledged PUBLISH on channel 3, id <= 127, both RELIABLE, by packet size (the sender fills every packet but the last):

| Packet size | DATA packets | Header bytes in total | Payload in the first | Payload in the last |
|---|---|---|---|---|
| 20 (BLE default) | 68 | 334 | 13 | 13 |
| 244 | 5 | 27 | 237 | 70 |
| 1396 (UDP unit 1400 minus CRC) | 1 | 4 | 1024 | 1024 |

Each transfer ends with one final ACK of 3 bytes.

At 20 bytes: 1 first fragment (7 header bytes, 13 payload), then 8 fragments at offsets 13, 29, 45, 61, 77, 93, 109, 125 with 4 header bytes and 16 payload bytes (reaching offset 141), then 59 fragments from offset 141 with 5 header bytes (58 of 15 payload bytes and one of 13): 1 + 8 + 59 = 68 packets.

**Readings do not wait behind the transfer.** A 6-byte reading (id 32, the 10-byte packet of X1: 4 header bytes and 6 payload bytes) is published on channel 1 while the 1024-byte transfer runs on channel 3 at 20 bytes. The precondition is a free transmit slot (the transfer holds one of the two default slots). Channel 1 has priority over channel 3 (section 5.5), so the reading is the next DATA packet; the transfer goes on after it. The same reading on channel 3 itself, best effort: the two sequence spaces are independent senders and rule (b) of section 5.5 puts the next packet of the best-effort message before the next first-pass packet of the acknowledged one, so it is the next DATA packet of the channel. With one queue for everything (not the Link design) the reading would wait behind the rest of the transfer, up to 68 packets; as an illustration only, at one packet per 30 ms that is about 2 s (68 x 30 ms = 2040 ms) against 30 ms.

### X7 A fragmented SETUP: two codecs in 20-byte packets

The SETUP of X3 with CODECS [1, 4] (protobuf preferred, CBOR also): the payload is 18 bytes (NAMES 8, SCHEMA 6, CODECS 4: `03 02 01 04`). With the 3-byte header it would be 21 bytes, so it does not fit one 20-byte packet and is fragmented like any acknowledged message; it uses the channel 0 slot, which has 64 bytes. Both sides are RELIABLE, so there are no progress ACKs. Channel 0, kind 0, seq 0. Payload: `01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03 02 01 04`.

**Packet 1, B to A, offset 0** (20 bytes: header 5, payload 15; channel 0 has no message header):

| Bytes | Field | Meaning |
|---|---|---|
| 13 | control | DATA, FRAG, ACKREQ |
| 00 | channel, kind | channel 0, kind 0 SETUP |
| 00 | seq | 0 |
| 00 | offset | varint 0 (first fragment) |
| 12 | total_len | varint 18: payload bytes of the whole SETUP |
| 01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03 | payload | payload bytes 0 to 14 |

Packet: `13 00 00 00 12 01 06 03 00 7F BE BB 14 02 04 E5 AF A9 BC 03`

**Packet 2, B to A, offset 15, the last fragment** (7 bytes: header 4, payload 3):

| Bytes | Field | Meaning |
|---|---|---|
| 13 | control | same |
| 00 | channel, kind | same |
| 00 | seq | 0 |
| 0F | offset | varint 15 |
| 02 01 04 | payload | payload bytes 15 to 17; offset + length = 18 = total_len: complete |

Packet: `13 00 00 0F 02 01 04`

**Packet 3, A to B, final ACK** (SETUP processed with OK): `20 00 00`.

A sends the identical two packets to B, and B answers them with the same final ACK. With the CODECS list of X3 (`03 01 01`) the same SETUP is the single 20-byte packet of X3.

### X8 A server-stream call on BLE: three items, one grant, a reply

The session of X3 (A the phone, B the device, BLE, no CRC, both RELIABLE, ack_timeout 2000 ms), with one change: byte 15 of the HELLOs (capabilities) is `21` for A and `11` for B. Bit 0 is RELIABLE as before; bits 7-4 are stream_window, 2 for A and 1 for B (section 3.4). Both are at least 1, so streaming is usable. The SETUP packets and their final ACKs are those of X3, and the session is OPEN. The tables have n = 3, so id 34 (position 3) is usable.

A calls method 34 on B: channel 3, call_id 1, deadline 5000 ms, request payload `01`. The method has a single request and a reply stream (section 7.7): B answers with three items `A1`, `A2`, `A3` and a REPLY with status 0 and no payload. Both directions of channel 3 start at seq 0 of the acknowledged space. A's application takes item 1 after item 2 was delivered, and items 2 and 3 after the REPLY.

**Step 1, A to B, REQUEST** (9 bytes: header 8, payload 1):

| Bytes | Field | Meaning |
|---|---|---|
| 12 | control | DATA, ACKREQ |
| 31 | channel, kind | channel 3, kind 1 REQUEST |
| 00 | seq | 0, acknowledged space of channel 3, A to B |
| 22 | id | varint 34 |
| 01 00 | call_id | 1 |
| 88 27 | deadline_ms | varint 5000 (as in X2) |
| 01 | payload | the request |

Packet: `12 31 00 22 01 00 88 27 01`

**Step 2, B to A, final ACK** (handler found and called; B's entry is HANDLING): `20 30 00` = control 20 (final ACK), channel 3 and status 0 OK, seq 00.

**Step 3, B to A, RITEM 1** (6 bytes: header 5, payload 1). B's own seq 0 of channel 3. B has sent 1, limit 2 (A's W). A checks the window: received 0, granted 2, so the item is inside it; it is delivered and received is 1.

| Bytes | Field | Meaning |
|---|---|---|
| 12 | control | DATA, ACKREQ |
| 36 | channel, kind | channel 3, kind 6 RITEM |
| 00 | seq | 0, B to A |
| 01 00 | call_id | 1 |
| A1 | payload | item 1 |

Packet: `12 36 00 01 00 A1`

**Step 4, A to B, final ACK** of the item: `20 30 00` (seq 0 of the direction B to A).

**Step 5, B to A, RITEM 2:** B has the final ACK, so the position is free, and sent 1 is not limit 2: seq 1, payload `A2`. B has sent 2 = limit. A: received 1, granted 2: inside the window; received is 2.

| Bytes | Field | Meaning |
|---|---|---|
| 12 | control | DATA, ACKREQ |
| 36 | channel, kind | channel 3, kind 6 RITEM |
| 01 | seq | 1, B to A |
| 01 00 | call_id | 1 |
| A2 | payload | item 2 |

Packet: `12 36 01 01 00 A2`

**Step 6, A to B, final ACK** of item 2: `20 30 01`. Then two things happen. B's application offers item 3: B's send call finds sent = limit and returns WOULD_BLOCK (section 6.7); nothing is sent. A's application takes item 1: consumed 1, current limit (1 + 2) = 3, granted 2; 3 - 2 = 1 >= ceil(2 / 2) = 1, so a grant is pending.

**Step 7, A to B, RGRANT** (6 bytes: header 6, no payload). A built it when it took it: the current limit is 3; granted becomes 3. A's own seq 1 of channel 3 (the REQUEST had seq 0), taken after the pending ACK of step 6 (section 5.5).

| Bytes | Field | Meaning |
|---|---|---|
| 12 | control | DATA, ACKREQ |
| 38 | channel, kind | channel 3, kind 8 RGRANT |
| 01 | seq | 1, A to B |
| 01 00 | call_id | 1 |
| 03 | limit | u8 3: B may send until it has sent 3 |

Packet: `12 38 01 01 00 03`

**Step 8, B to A, final ACK** of the RGRANT: `20 30 01` (seq 1 of the direction A to B). B finds (3 - 2) mod 256 = 1 <= 15 and sets limit = 3. The limit rose, so B reports CAN_SEND.

**Step 9, B to A, RITEM 3:** B's application sends item 3 on CAN_SEND; the pending ACK of step 8 went first (section 5.5). Seq 2, payload `A3`; sent 3 = limit. A: received 2, granted 3: inside the window; received is 3.

| Bytes | Field | Meaning |
|---|---|---|
| 12 | control | DATA, ACKREQ |
| 36 | channel, kind | channel 3, kind 6 RITEM |
| 02 | seq | 2, B to A |
| 01 00 | call_id | 1 |
| A3 | payload | item 3 |

Packet: `12 36 02 01 00 A3`

**Step 10, A to B, final ACK** of item 3: `20 30 02`.

**Step 11, B to A, REPLY** (6 bytes: header 6, no payload). B's application replies with status 0 once item 3 has its final ACK: the channel's position is free. Seq 3.

| Bytes | Field | Meaning |
|---|---|---|
| 12 | control | DATA, ACKREQ |
| 32 | channel, kind | channel 3, kind 2 REPLY |
| 03 | seq | 3, B to A |
| 01 00 | call_id | 1 |
| 00 | status | 0 OK; no payload ends the reply stream |

Packet: `12 32 03 01 00 00`

**Step 12, A to B, final ACK** of the REPLY: `20 30 03`. A completes the call with OK when it receives the REPLY at step 11, before this packet is sent. A's application then takes items 2 and 3: the call is complete, so no grant is built.

The counters after each step (reply stream; B is the sender, A the receiver; steps that change none are left out):

| After step | B: sent, limit | A: received, consumed, granted |
|---|---|---|
| start | 0, 2 | 0, 0, 2 |
| 3 | 1, 2 | 1, 0, 2 |
| 5 | 2, 2 | 2, 0, 2 |
| 6 | 2, 2 | 2, 1, 2 |
| 7 | 2, 2 | 2, 1, 3 |
| 8 | 2, 3 | 2, 1, 3 |
| 9 | 3, 3 | 3, 1, 3 |

The call took 12 packets and 57 bytes: 27 from A to B and 30 from B to A. Each item costs 5 header bytes and one final ACK of 3 bytes; the grant costs 6 and 3.

## 17. Request items and where they are covered

| Item of the request | Section |
|---|---|
| 1. Layers; what each promises | 2, 7.6 |
| 2. The packet, byte by byte; overhead on BLE | 3, 4.3, 16 (X1, X6) |
| 3. Transports; what Link turns on; framing and resync | 4 (4.2 table, 4.4 COBS, 4.6 BLE, 4.7 MQTT, 4.8 CAN) |
| 4. Fragments and reassembly at 20 bytes; loss, duplicates, reorder, peer stops, too large | 5.2, 6.1, 6.2, 6.8, 16 (X4, X6, X7) |
| 5. Reliability per message; window, timeouts, retries, backpressure; sensor readings not behind a transfer | 5.5, 6.1 to 6.7, 14.2, 16 (X6) |
| 6. Messages and calls; correlation id, deadline, cancel, status; topics from resource names; streaming calls | 7, 5.4, 14.4, 14.5 |
| 7. Payload, codec id, schema id; how schema differences are found | 9, 8.5 |
| 8. Starting: handshake, sizes, codecs; old and new peers | 8, 9.3, 14.1, 15, 16 (X3, X7) |
| 9. Security | 10, 3.7, 4.3, 8.5, 8.6 |
| 10. The existing stream frame | 12 (informative) |
| 11. Limits: packet, message, payload; nothing grows | 13, 5.1, 5.5, 6.2 |
| 12. Room for the next job | 11 (informative), 8.5, 8.4, 3.1 |
| State machines as diagrams | 14 |
| Worked example of a reading and of a command with its reply | 16 (X1, X2) |

**Bytes that streaming and security change.** These are all the bytes of this specification that mean something other than in a build without the two features. Nothing else changes: no existing field moves and no existing value changes meaning. A session that uses neither feature sends and accepts exactly the bytes of a build that has neither, and every existing test vector file stays byte-identical.

1. HELLO byte 15 (capabilities): bit 1 SECURE and bits 7-4 stream_window are defined (they were reserved: sent as 0 and ignored). A side with neither feature still sends `00` or `01` (section 3.4).
2. Packet type 3 is SEALED (it was reserved and dropped as BAD_TYPE). A build without security still drops it as BAD_TYPE (section 3.7).
3. DATA kinds 4 ITEM and 5 END are defined on channels 1..15, and 6 RITEM, 7 GRANT and 8 RGRANT are new (they were reserved); 9..15 stay reserved. A build without streaming answers 4..8 UNSUPPORTED, as before (section 7.1).
4. Channel 0 opcode 3 is SECURE (it was reserved). A build without security answers it UNSUPPORTED, as before (section 8.5).
5. The final ACK status 8 is AUTH (it was reserved), but only as the answer to a SECURE message; for every other message a received 8 is still treated as reserved, like 9..15, and completes a call with INTERNAL (sections 3.3 and 7.5).
6. In a protected session only: the SETUP of each side has seq 1, not 0 (seq 0 is its SECURE message), and every DATA and ACK packet but those of the handshake travels inside a SEALED packet (sections 3.7 and 8.5).
7. DATA and ACK flag bit 3 and SETUP TLV 0x86 are no longer earmarked for security: bit 3 is plainly reserved (RESERVED_FLAG) and 0x86 stays a reserved critical type that v1 answers UNSUPPORTED (sections 3.2 and 8.5).

**A rule without a byte change.** Section 3.4 has one new rule that changes no byte of any packet: every HELLO that a side sends with one nonce carries the same bytes 1 and 10 to 17 (versions, max_packet, max_message, frag_window, capabilities, names_count); only the E flag and echo_nonce change between them (sections 3.4 and 8.2). A protected session binds those bytes into its handshake (section 10.3).
