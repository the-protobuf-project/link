# Link test vectors: the format "linkvec 1"

One text format, read by the test harness of every runtime (C, C++, Kotlin, later others). A vector drives ONE link under
test through the three entry points of the specification ("bytes arrived", "time is now", "give me bytes to send") and
the application calls, and states what must be observed. Everything is written in terms of the specification
([spec.md](spec.md)), not in the names of one language's API. A runtime passes when every case of every file passes.

Every byte, callback, counter and state in the files comes from the spec text, by a script written from the spec
(`vectors/tools/`, see "Regenerating"). No vector was taken from a runtime. Section numbers are those of spec.md
after the corrections of the sheets S1 to S9, T1 to T19 and E1 to E13 (sheet 8) and of the consistency check of f72367a; what they decided is stated in the sections they
name, and a case checks it.

<p align="center">
  <img src="assets/vectors-flow.svg" alt="The vectors are written by scripts from the spec, and the harness of each runtime reads every file and passes when every case passes." width="900">
</p>

## 1. Files

| File | Cases | What it holds |
|---|---|---|
| `vectors/frame.linkvec` | 47 | Function cases (no link): the CRC cases and the COBS encoder and decoder of 4.3 and 4.4, with their errors. |
| `vectors/examples.linkvec` | 41 | X1 to X7 of section 16 as link cases, each side as the link under test where the example shows both. |
| `vectors/bad_input.linkvec` | 283 | Every drop reason of 3.6 and every step of 3.5; refused statuses; header, SETUP and CLOSE errors. |
| `vectors/handshake.linkvec` | 96 | HELLO and the session rules of 8.1 to 8.4 and 15: schedule, reply and stray rules, nonces, restart, versions, long silences. |
| `vectors/setup.linkvec` | 53 | SETUP, receive-ready, the agreement of 8.5, 8.6 and 9: names, schema, codecs, refusals, BUSY, setup_timeout. |
| `vectors/session.linkvec` | 125 | Sessions lost by every cause (8.3, 8.5, 8.7), CLOSE, PING, the cause MTU, timers due at the next step. |
| `vectors/reliability.linkvec` | 110 | Progress ACKs, retransmission, BUSY, backpressure and the local rejections of 6.3 to 6.8. |
| `vectors/sequence.linkvec` | 49 | The two sequence spaces, d = 0 and 255, wrap, the best-effort window, ACK flags, refused statuses (5.1 to 5.3). |
| `vectors/fragments.linkvec` | 71 | The sender cuts and the receiver reassembles (6.1, 6.2): slots, the reassembly timer, repeats, gaps, duplicates. |
| `vectors/scheduler.linkvec` | 20 | Which packet is returned next, priorities (5.5, X6). |
| `vectors/calls.linkvec` | 133 | Calls as caller and callee, CANCEL, deadlines, BUSY, reply before OPEN (7.1 to 7.6, 14.4, 14.5). |
| `vectors/crc_binding.linkvec` | 39 | Section 4.3 and 15 on a datagram binding with the CRC trailer. |
| `vectors/stream.linkvec` | 41 | The stream binding of 4.4: the extra 00, chunks, resynchronisation, Fmax, the frame 01. |
| `vectors/streaming.linkvec` | 359 | Streaming calls (7.7, 5.4, 6.7, 14.4, 14.5, 15, X8): ITEM, END, RITEM, GRANT, RGRANT, credit, BUSY, admission, failure, cancel, loss. |
| `vectors/security.linkvec` | 196 | The protected session (3.7, 8.6, 10): the handshake byte by byte, every refusal, PLAIN, off against required, SEALED checks, replay, sizes. |
| `vectors/security_streaming.linkvec` | 2 | X8 (a server-stream call) in a protected session, A and B as the link under test: the entry-built RGRANT sealed when taken. |

Total: 16 files, 1665 cases. `vectors/pending/mqtt.linkvec` (117 function cases of the MQTT 5 binding, spec 4.7; link#22) is not one of them: no runner reads that folder yet, and `vectors/pending/README.md` says why and what each runner needs first. `tools/check_vectors.sh` checks its syntax. `vectors/pending/can.linkvec` (385 function cases of the CAN binding, spec 4.8; link#23) is in the same folder for the same reason, with the same check.

### What each file holds

**`frame.linkvec`** (47 cases). Function cases (no link): the CRC check value and the CRC cases of spec 4.3, 15 and 16 (X1 serial, X5, the A=2,B=4 then A=3,B=5 case, the reflected X2 packet); every row of the COBS encoder table of 4.4, the X1 and X5 frames, more runs of 253 and 254 bytes; the decoder (inverse of every encoding, non-canonical input, the empty input, the frame 01, 257 bytes of 01) and its errors (a code 00, a short block, a 00 byte inside a block: `02 00`, `03 11 00`, `03 00 11`, 4.4).

**`examples.linkvec`** (41 cases). X1 to X7 of section 16 as link cases, each side as the link under test where the example shows both: X1 (BLE send and receive, serial receive), X2 (caller, callee; the deadline field when the first packet is taken, a retransmission, a BUSY resend), X3 (A and B handshake, with the counters of a session), X4 (sender, receiver, the progress-ACK variant with a gap), X5 (framed HELLO received, and taken as the first frame after up with its extra 00), X6 (header arithmetic, the 1024-byte transfer at packet sizes 20, 244 and 1396, readings beside a transfer, CANCEL, PING, CLOSE), X7 (fragmented SETUP).

**`bad_input.linkvec`** (283 cases). At least one case for every drop reason of 3.6 (all 20) and every step of 3.5, in the state where it applies (the format check before the type check, HELLO and every other type against own max_packet, units shorter than 5 bytes in every state, stream frames of exactly Fmax and decodes longer than n, the frame 01 and `PACKETS_IN` beside bad frames); the order inside the parse of 3.5 step 5 (reserved flags, fixed part, progress-ACK status nibble, each varint in turn, BAD_FRAGMENT; a varint of maximum length with the continuation bit set at the end of the packet is BAD_VARINT, one cut before it TRUNCATED); the refused statuses (counted as REFUSED_*, best effort too; an absent channel moves NO_CHANNEL only); handler results (7.3: MALFORMED is allowed; a result Link cannot use counts HANDLER_BAD_RESULT and REFUSED_MALFORMED); ACKs that change nothing (6.3); SETUP errors and differences (8.5, 9); a received CLOSE (a CLOSE above 64 bytes: REFUSED_TOO_LARGE); a first fragment on channel 0 with no payload byte after total_len (5.4 step 5: MALFORMED, also above 64, a copy repeats the final ACK and sends no progress ACK); call_id 0 in REQUEST, REPLY and CANCEL (MALFORMED); a first fragment whose header is a CANCEL (MALFORMED, with no payload, with one, and with total_len 1); a header error beside a payload longer than total_len (MALFORMED: 5.4 step 5 decides before the BAD_FRAGMENT of step 6; also best effort). Each case checks the counter, that nothing is sent (`tx -`), and the state; most end with a probe that the sequence state is unchanged.

**`handshake.linkvec`** (96 cases). Section 8.1 to 8.4 and 15: the order of the HELLOs, the repeat schedule, the reply and stray rules (the first stray-caused HELLO of a state HELLO at once, then one per 100 ms), own nonce, the 100 ms limits at 99 and 100 ms, stale and restart HELLOs (a wrong ESTABLISHED that is not corrected), versions, sizes frozen at ESTABLISHED, `set_mtu`, the echo after a session loss; section 13: after a silence of 2^31 ms, 25 days and 2^32 + 50 ms a restarted peer's HELLO is answered and a link in HELLO takes its repeat HELLO at the first step; the RELIABLE bit of HELLO (bit 0 is reliable AND ordered: reliable=1 ordered=0 gives 0, with or without integrity, with the CRC trailer, and progress ACKs with ack_timeout 400 are in use); `deadline` while a schedule-driven HELLO is pending and not taken (`deadline -`) and after the take (take time + interval, also for a repeat taken late); a stray packet while the first HELLO or a due repeat is pending (one HELLO, which is also the last stray-caused HELLO: 50 ms later none, 100 ms later one; a stray blocked by its limit makes the pending HELLO not stray-caused); an incompatible peer nonce reported once per state HELLO (again after down and up, and after a loss); the nonce of a restart (the source gives 0, the previous own nonce or the peer nonce last seen: previous + 1; FFFFFFFF: 1; previous + 1 equal to the peer nonce: add 1 again; the nonce replaced in state HELLO; in a new state HELLO after a loss the old peer nonce is not held, so the source may give it, 8.1). A stray packet at 300 with the repeat due at 600: `deadline 600` while the stray HELLO is pending and after its `tx` (8.2). `frag_window=0` (see 6): the HELLO carries the default 8.

**`setup.linkvec`** (53 cases). Sections 8.5, 8.6 and 9: SETUP and receive-ready, the agreement (names, schema, codecs; events in the order of 8.6), refused SETUPs, BUSY, setup_timeout (also with an unacknowledged SETUP; due at the very time the peer's SETUP arrives, `clock`: SETUP_TIMEOUT first, then the SETUP is a stray packet in state HELLO), resends, fragmented SETUP, ids outside 32..31+m; a table with `names=N` and no `digests` (SETUP carries k = own n with digest 0 when the peer table is shorter, k = 0 with digest 0 when the peer table is empty, 8.5, 9.3); a second SETUP in ESTABLISHED answered UNSUPPORTED (no event, setup_timeout goes on, 8.5); a SETUP of the peer refused (UNSUPPORTED, MALFORMED, TOO_LARGE) and then a valid one with the next seq: answered UNSUPPORTED, not processed, no OPEN, no timeout (8.5, 8.6); the peer's fragmented SETUP answered BUSY (a continuation with no slot) and the next SETUP of the peer, with the next seq, processed with OK and OPEN (8.5, 6.2); the 9th send of my SETUP answered BUSY (nothing reported, SETUP_TIMEOUT later, 6.6, 8.5); `setup_timeout=0` (see 6): SETUP_TIMEOUT at 10000.

**`session.linkvec`** (125 cases). Sections 8.3, 8.5 and 8.7: a session lost by every cause with what is in flight (also a SETUP and a served call), retries, CLOSE received and sent, transport down and up, PING (timers, WOULD_BLOCK, CAN_SEND), a fresh session, the counters SESSIONS_OPENED, SESSIONS_LOST (LOCAL_CLOSE counted, in ESTABLISHED and OPEN, not in HELLO), PACKETS_IN, PACKETS_OUT, RETRANSMITS; the cause MTU (4.2, 8.7): `set_mtu` below the packet size kept for a message in flight (all or one of its packets taken, a REQUEST, the boundary one below the peer-limited size, the CRC trailer, a whole acknowledged message that waits for its final ACK, a best-effort message with packets still to take; the loss is reported by `set_mtu` itself), the cases without a loss (smaller but enough, nothing in flight, a larger unit that a message in flight does not use, a best-effort message whose last packet was taken, a message waiting for its resend after BUSY, a message accepted with no packet made yet, a CANCEL that waits for the position, a REQUEST that waits only for its REPLY); a fragmented best-effort publish with packets still to take when the session is lost by CLOSE received, transport down and a peer restart: no completion for it (8.7), alone and beside an acknowledged publish of another channel that is completed with UNAVAILABLE; timers due at the time of the next step (`clock`): `set_mtu` while a retransmission is due (the packets are made at the kept size; a smaller unit below it: the loss MTU, nothing resent), `set_mtu` at the last retry's timer (RETRIES first, the new size for the next session, no MTU loss), and a DATA packet, the final ACK for the message in flight or a HELLO received at exactly that time (RETRIES and the completion first, then what state HELLO does with the packet; both modes: RELIABLE at 14000 ms, progress ACKs at 12400 ms), and then a stray packet (DATA or a CLOSE of the peer) at that very time: one HELLO taken 20 ms later, the stray limit counts from that take; a local close followed by `up` with a new nonce before any `tx` (ESTABLISHED and OPEN): the next packet is the HELLO of the new attempt, not the CLOSE.

**`reliability.linkvec`** (110 cases). Sections 6.3 to 6.8: progress ACKs, retransmission, BUSY, backpressure, local rejections and their order (6.7: invalid argument, NOT_OPEN, UNKNOWN_ID, TOO_LARGE, NO_CODEC, WOULD_BLOCK; a rejected call sets no CAN_SEND flag); section 13: the message in flight is repeated at the first step after a silence of 2^31 ms or more; a configured `ack_timeout` above the cap of the mode stays (5000 against 3200) and one below it doubles to the cap of the mode (1500 to 8000 when both are RELIABLE, 6.4); a final ACK for a message with no packet taken yet is UNSOLICITED_ACK (6.3); `tx_slots=0`, and `ack_timeout=0` with `retries=0` in both modes (see 6): the default pool of 2 and the default schedules.

**`sequence.linkvec`** (49 cases). Sections 5.1 to 5.3: the two sequence spaces, d = 0/255/ahead/old, wrap, the best-effort window, ACK flags, every refused status and the d = 255 copy of a refused message (STALE_SEQ only).

**`fragments.linkvec`** (71 cases). Sections 6.1 and 6.2: the sender cuts, the receiver reassembles; the reassembly timer due at the time the next fragment arrives (`clock`: the slot is gone first: BUSY in both modes, a repeated first fragment takes a new slot, a best-effort continuation is NO_SLOT); the kind nibble of a continuation is not looked at, and a continuation with no slot before receive-ready is BUSY or NO_SLOT, not NOT_OPEN (5.4); a BAD_FRAGMENT at 2000 does not restart the reassembly timer: the slot goes at 3000 (6.2); a FRAG complete in itself (offset 0, length = total_len) with the seq of an open slot of another total_len is the current message: delivered, slot freed, a later fragment of the old message is a d = 255 copy (6.2 row 1); a whole message refused at admission (a REQUEST refused MALFORMED because its call_id is open, a FRAG complete in itself refused UNKNOWN_ID) while a slot of its key is open: the answer is the refusal, the slot is freed (and the callee entry of the REQUEST in it), so the next first fragment takes it and a new REQUEST is not BUSY (6.2, 5.4); an offset-0 packet whose header cannot be read (a cut id varint: MALFORMED; an unknown kind: UNSUPPORTED; with total_len equal to its length and with 40) while a slot holds its seq: it runs steps 1 to 6 like any first fragment, so the final ACK with that status (no progress ACK) and the REFUSED counter, the slot is freed, a later fragment of the old message is a d = 255 copy (the final ACK again, STALE_SEQ only) and seq 1 is delivered (5.4 after the steps, 6.2); the same packets best effort with the seq of the open slot are STALE_SEQ (5.2): no answer, no REFUSED counter, the slot stays; a readable first fragment longer than total_len with the seq of an open slot is BAD_FRAGMENT (5.4 step 6) and the slot stays; an exact repeat of the first fragment (readable header, shorter than total_len) is STALE_SEQ with the slot kept, also best effort (6.2: `frag_duplicate_first_reliable`, `frag_duplicate_progress_ack`, `frag_be_duplicate_first`); `rx_slots=0` and `reassembly_timeout=0` (see 6): the default pool of 2 and 3000 ms. A repeat of the first fragment with another total_len (50, 15, 2000 above max_message) or other bytes is STALE_SEQ, with progress ACK 14 when they are in use, and the slot keeps its data (5.4, 6.2: `frag_repeat_first_*`). The reassembly timer restarts on a repeat of the first fragment and on a best-effort duplicate continuation, and not on a stale best-effort first fragment (6.2: `frag_reasm_restart_first_repeat`, `frag_reasm_restart_be_duplicate`, `frag_reasm_no_restart_be_stale_*`). A first fragment of the slot's seq refused UNSUPPORTED or MALFORMED, and a slot that times out, free the callee entry of a REQUEST in it (`frag_first_over_slot_*_frees_callee_entry`, `frag_slot_timeout_frees_callee_entry`).

**`scheduler.linkvec`** (20 cases). Sections 5.5 and X6: which packet is returned next, priorities.

**`calls.linkvec`** (133 cases). Sections 7.1 to 7.6, 14.4 and 14.5: calls as caller and callee (a REQUEST cancelled or expired while it waits for a BUSY resend changes no seq; the deadline of a Cancelling call does nothing; handlers that return MALFORMED; call X waits for its CANCEL while call Y of the same channel holds the position in BusyWait or in flight, 7.4; the deadline due at the time its REPLY arrives (`clock`): DEADLINE_EXCEEDED first, then the REPLY is dropped and answered OK, the ACK before the CANCEL, REQUEST acknowledged or not; the local rejections of `reply` in the order of 6.7: a status above 16 is INVALID_ARGUMENT before NOT_FOUND, also after a session loss; NOT_FOUND before TOO_LARGE and WOULD_BLOCK, and none of them sets the CAN_SEND flag; NOT_FOUND before NOT_OPEN is in the `served_lost_*` cases; a waiting CANCEL, after `cancel` or a deadline, takes the freed position of the channel before CAN_SEND is reported: a send on that channel is WOULD_BLOCK again, one on another channel is accepted); a REQUEST served while this side is receive-ready and not yet OPEN (7.3: `reply` is NOT_OPEN, the entry stays and its deadline runs, `reply` after OPEN sends the REPLY; the deadline passes before OPEN: CALL_EXPIRED, then NOT_FOUND); `max_calls=0` (see 6): the default 4 at the caller and at the callee. The REQUEST of a cancelled call answered BUSY sends no CANCEL, reports CAN_SEND and leaves the channel free (7.4: `cancel_issued_request_busy_unblocks_channel`); a REPLY or a CANCEL answered BUSY for its 9th send is freed and nothing is reported (6.6: `callee_reply_ninth_busy_frees_entry`, `cancel_ninth_busy_frees_entry`).

**`crc_binding.linkvec`** (39 cases). Section 4.3 and 15 on a datagram binding with the CRC trailer.

**`stream.linkvec`** (41 cases). Section 4.4: the stream binding, the extra 00, chunks, resynchronisation, Fmax, the frame 01, PACKETS_IN (a frame that fails COBS or is too long is not counted); section 13: the extra 00 in front of the first frame after a silence of 2^31 ms or more.

**`streaming.linkvec`** (359 cases, written by `gen_strm.py` and the modules `gen_strm_*.py`). Section 7.7 and the rows of 14.4, 14.5 for streams; section 15 and X8 as link cases, each side as the link under test (every byte string of X8 and of section 15 is asserted by `lk_strm_check.py` before the file is written): the two walk-throughs of 15 (a slow consumer, a CANCEL while an ITEM is in flight; also with a deadline and with a BUSY), the four method shapes of the convention table, credit rules 1 to 6 (WOULD_BLOCK at the limit and CAN_SEND on a grant, the grant threshold for W = 1, 2, 3, 4 and 15 for both roles, a newer limit that replaces a grant not yet taken, a grant value that is ignored, an item outside the window: MALFORMED and nothing stored, counters past 255 in two streams of 300 items with W = 4, consume() after the call ended and its arguments), the messages built from the call entry (an END behind an ITEM in flight, the order CANCEL, grants, END on one channel, WOULD_BLOCK for the application meanwhile, CAN_SEND as a hint), BUSY (the resend of an ITEM, RITEM, END and of a grant with the limit of that moment, the 9th BUSY of each kind), admission 5.4 step 8 for the five kinds in every state of 14.4 and 14.5 (OK and nothing delivered), ITEM after END, a second END, payload in END, GRANT and RGRANT, a header cut short, call_id 0, a missing ACKREQ (PROTOCOL at a side with `stream_window` 1 or more), a fragmented item (and a fragmented one that is refused at its first fragment), an item above max_message, every result of the item handler, the kinds 9 to 15, NOT_OPEN; `stream_window` 0 on either side (the local sends and the incoming kinds 4 to 8: UNSUPPORTED; a best-effort one is an unknown kind, counted REFUSED_UNSUPPORTED, never PROTOCOL) and the HELLO byte 15 for W = 0 to 15; the local rejection order of 6.7 for item, end and ritem; the failure of a stream message at its sender (every final status; status 8 is AUTH only for a SECURE message, so here it completes with INTERNAL like 9 and 15; caller: the completion of 7.5 and the CANCEL; callee: STREAM_FAILED and a reply()); cancel(), a deadline and a REPLY while stream messages are queued, in flight or waiting for a BUSY resend (the seq given back, Replied, no resend); CAN_SEND at a REPLY (6.7, 7.4, 14.4; `reply_*_in_flight_can_send_at_ack`, `reply_nothing_in_flight_can_send_*`: the flag is set by a send that returned WOULD_BLOCK; a REPLY that finds an ITEM, an END or an RGRANT in flight completes the call and moves the entry to Replied, so no CAN_SEND is reported there; the final ACK of that message frees the entry, the position and the slot and reports it once; with nothing in flight the REPLY frees the entry itself, so got result is followed by CAN_SEND in the same step, for a full table of issued calls and for an ITEM refused for no credit); a session lost during a stream by every cause, and the new session that counts again from 0.

**`security.linkvec`** (196 cases). The protected session of sections 3.7, 8.6 and 10 and X1, X2 sealed (see "Protected sessions" below). Layout of 10.10 with A and with B as the link under test, every byte (4 cases); every refusal of 10.3 at the responder and at the initiator, the refusal status in the final ACK of the own SECURE message, an unexpected SECURE message, BUSY and retransmission of a SECURE message, setup_timeout during the handshake (55 cases; in every case of a refusal the session stays ESTABLISHED until setup_timeout, then SESSION_LOST with the cause SETUP_TIMEOUT, state HELLO and the HELLO of the next nonce, 8.6); after a refusal: `close(2)` before the timeout (a side with secure_refused is not keyed and sends no CLOSE, a responder whose message 2 was refused included, which clears its keys; it then drops a SEALED packet as NO_KEYS), a second refusal in the same session reports nothing, every later SECURE message is answered UNSUPPORTED and not processed (a valid message 2 after the own message 1 was refused, another SECURE message at a responder whose message 2 was refused) while a d = 255 copy of message 1 still gets the plain final ACK again, and the new session after the timeout runs a new handshake with the second ephemeral keys that opens, also after two refused attempts in a row (12 cases); the PLAIN rule of 3.7 for a required side not keyed and keyed, and the d = 255 copy of a SECURE message (30); off against required, both as the link under test (10); the checks 1 to 8 of 3.7 in order, a bad tag, a HELLO or SEALED packet inside, and the replay window (23); sending: the counters of both directions, a packet sent again sealed with a new counter, `send_counter FFFFFFFE` and the loss with the cause SECURITY, the next session (10); unit 41, the unit floor at 40, a peer `max_packet` of 40, `set_mtu` 40 and 41, fragmented SECURE messages and a 40-byte publish at unit 41, an initiator with no key for its own key_id (10.3: UNKNOWN_ID, a SECURE message of its peer answered UNKNOWN_ID, and below the floor TOO_LARGE) (22); the CRC and the stream binding (18); sealed X1, X2, PING and CLOSE (12). The generators are `gen_sec.py` and `gen_sec_*.py`, the helpers `lk_seal*.py` (all crypto only through `lk_noise.py`).

**`security_streaming.linkvec`** (2 cases, written by `gen_sec_strm.py`). X8 of section 16 in a protected session, A and B as the link under test, both required with the stream windows of X8 (3.7, 7.7, 10): the RITEMs, the RGRANT built from the call entry and the REPLY, each sealed with the next counter when it is taken or arrives (`x8_sealed_caller`, `x8_sealed_callee`). The file needs both features, so it is a file of its own: a runtime runs `security_streaming.linkvec` only when it has both security and streaming calls, and skips the whole file otherwise (a runtime skips the file of a feature it lacks, never single cases).

The 16 files hold 1665 cases in all; `tools/check_vectors.sh` prints the count of each file.

Case names are the prefix of what they test (`bad_varint_*`, `stale_seq_*`, `crc_*`, ...); the `ref` line of every case names the
section of the spec that decides it.

## 2. The file format

- ASCII text, extension `.linkvec`, LF line ends, at most 120 columns (exception: see 6). First non-comment line: `linkvec 1`.
- `#` starts a comment to the end of the line. Blank lines and leading spaces mean nothing.
- Tokens are separated by spaces. Arguments are `key=value`. A byte string is an even number of upper-case hex digits with no
  spaces; `-` is the empty byte string. Numbers are decimal unless the key is a nonce, digest or crc (8 hex digits, the u32
  value, not its wire bytes).
- Blocks: `case NAME` ... `end` and `macro NAME` ... `end`. Names: lower case, digits, underscore; unique in the file
  (cases and macros share the namespace). `run NAME` inside a case inserts the steps of a macro of the same file; macros do
  not nest and hold no `link` line.
- Inside a case, before any step: `ref TEXT` (informative), `link key=value ...` (configuration of the link under test; may be
  repeated, the files wrap it at 110 columns; a key not given has the default below; a key given twice in one case, on one line or on
  two, takes the later value, which replaces the earlier one; `tools/check_vectors.sh` neither forbids nor requires it), `ignore event NAME` (such callbacks are not
  recorded). A case ignores an event only when it is not about it and the spec lets it happen; no file of this package uses it,
  so a callback that the spec does not name fails the case.

### Configuration keys of `link` (defaults in brackets)

max_packet [244], mtu [20], channels [4], max_message [1024], rx_slots [2], tx_slots [2], max_calls [4], frag_window [8],
ack_timeout [0 = the spec default for the mode], retries [0 = default], reassembly_timeout [3000], setup_timeout [10000],
boundaries [1], integrity [1], ordered [1], reliable [1] (the transport facts of spec 4; connected is given by `up` and `down`),
names [0] (table entries n), digests [-] (d(0)..d(n) as 8-hex-digit values joined by commas; `names=N` with no `digests` is a table with no digest at all), schema [00000000],
codecs [1] (codec ids joined by commas, most preferred first).

`digests` is the whole table d(0)..d(n), and d(0) is 0 in every table (spec 9.3). HELLO carries no digest, only `names` (names_count);
the digest travels in the NAMES TLV of the SETUP (k and d(k), spec 8.5). A harness whose API has a separate "names digest" gives it
the last value of `digests` (d(n)), and 0 when `digests` is not given (n = 0 or no table).

`max_packet` is the own max_packet of HELLO (the largest packet the link can receive); `mtu` is the transport unit size (for a
stream binding the configured mtu). The packet size for sending is min(usable mtu, the peer's max_packet) (4.2). CRC is on
when integrity or ordered is 0; COBS framing is on when boundaries is 0.

### Steps that enter the core

`now`, `up`, `down`, `set_mtu`, `rx`, `tx`, `publish`, `call`, `cancel`, `reply`, `ping` and `close` call into the link under test; each of them
first runs the timers that are due (spec 1). **The record of callbacks must be empty before each of these steps** (every callback has been
matched by a `got` line) **and at `end`**. A harness fails the case at the first of them that finds a callback not matched.

- `now MS`: the clock becomes MS (absolute, starts at 0, never goes back); the harness then calls "time is now". MS is a u64 in the file
  (every time, `deadline` of a check included): the vectors of spec 13 jump by 2^31 = 2147483648, 25 days = 2160000000 and 2^32 + 50 = 4294967346
  ms, so a harness must read it as a 64-bit number (one of 32 bits would turn 2^32 + 50 into 50). The largest time in the files is
  4294972445, below 2^33, so a harness may hold the clock in a signed 64-bit integer. "No deadline" is written `deadline -`
  (see "Steps that check"): a harness maps its own "no timer" value (UINT64_MAX, Long.MAX_VALUE) to `-`.
- `up NONCE` / `down` / `set_mtu N`: `set_mtu` gives the new transport unit size (for a stream binding the configured mtu). Like `publish`
  or `rx` it is called with the current time of the case (the last `now` or `clock`; 0 before the first). It first runs the timers that are
  due (spec 1; a retransmission due at that time is made first; a session lost by RETRIES at that time is reported with the cause
  RETRIES, and the smaller size then applies to the next session, with no loss of the cause MTU); then, when the new usable packet
  size is smaller than the packet size kept for a message in flight (cause MTU, spec 4.2), the session is lost inside the step: the
  completions, then `got event SESSION_LOST arg=MTU`, state HELLO, are reported by the `set_mtu` step itself, so the expectations
  follow it directly and no `now` is needed between. With `clock T` in front of it a timer due at T (a retransmission, the last retry's) runs
  inside `set_mtu`, before the new size applies (`session.linkvec` has the cases).
- Results. `now`, `up`, `down`, `set_mtu` and `rx` have no result in the file: the harness requires OK (api.md 2) and fails the step
  when the result is anything else. No vector gives an mtu below the minimum or above 65535 (INVALID_ARGUMENT) or calls from inside a callback (BAD_STATE).
- `rx BYTES`: bytes arrive: one transport unit when boundaries=1, any chunk of the stream when boundaries=0.
- `tx BYTES`: ask for bytes to send once; exactly these bytes must come back (one unit; with boundaries=0 one frame with its
  delimiter, and the extra `00` in front of it for the first frame after `up` and for a frame taken 100 ms or more after the
  previous one, spec 4.4). `tx -`: ask once; nothing may come back. A packet that is pending but never asked for is not checked
  and is not counted as taken (PACKETS_OUT).
- The buffer given to `tx` may have any size of at least the wire unit size (api.md 2, `wire_unit_size`, which changes with `set_mtu`); the
  result does not depend on it. A harness may use one fixed buffer that is large enough for every case of the files.
- `publish ch=N id=N ack=0|1 payload=BYTES -> RESULT`
- `call ch=N id=N deadline=MS payload=BYTES -> OK call=N` or `-> RESULT` (`deadline` is relative, in ms: what the application
  gives; the REQUEST carries the time remaining when its first packet is taken, spec 7.4). A call whose result is not OK returns no call id
  (the id is 0): the file writes `call=N` only with OK, and the harness compares the id only then.
- `cancel call=N -> RESULT`, `reply call=N status=N payload=BYTES -> RESULT`, `ping -> RESULT`, `close reason=N -> RESULT`
  (`close` has the result OK in every state, spec 8.5; `ping` is WOULD_BLOCK while channel 0 has a SETUP or a PING in flight)

### Steps that only set something for later

`clock`, `nonce`, `on_message` and `on_request` do not enter the core and record no callback. The record of callbacks need not be empty
before them; a callback that is still unmatched is caught at the next step that enters the core, or at `end`.

- `clock MS`: the clock becomes MS (a u64, not less than the current time) without entering the core: no timer runs and nothing can be
  reported by it. The next step that enters the core uses that time and, like every entry, first runs the timers that are due (spec 1), so a timer due at MS runs before
  that step does its work. `now MS` stays what it is: it sets the time and enters the core with a tick. Nothing but `clock` and `now`
  moves the clock.
- `nonce NONCE`: one more value for the nonce source that the link asks at later handshake restarts (a queue; asking an empty
  queue fails the case).
- `on_message -> RESULT`: what the message handler returns from now on [OK].
- `on_request -> RESULT`: what the request handler returns from now on [OK]. `on_request reply status=N payload=BYTES -> RESULT`:
  the handler first calls reply for that call (it must be accepted), then returns RESULT.

RESULT is one of OK, WOULD_BLOCK, NOT_OPEN, TOO_LARGE, UNKNOWN_ID, NO_CODEC, INVALID_ARGUMENT, NOT_FOUND, BUSY, NO_HANDLER,
UNSUPPORTED (the local results of 6.7, 7.3 and 7.4); for `on_message` and `on_request` also MALFORMED (7.3). A handler may give
OK, BUSY, NO_HANDLER, UNKNOWN_ID, UNSUPPORTED and MALFORMED here; any other result of this list is a result Link cannot use
(answered MALFORMED, counted HANDLER_BAD_RESULT, 7.3). **The handler result MALFORMED is the API value INVALID_ARGUMENT** (api.md 6.1: a handler
returns INVALID_ARGUMENT for "ACK MALFORMED"; in C TPP_LINK_E_INVALID_ARGUMENT, in Kotlin LinkResult.INVALID_ARGUMENT): a harness maps
MALFORMED of `on_message` and `on_request` to it. The file never writes INVALID_ARGUMENT for these two steps, and the other results map
by name. In the vectors the results Link cannot use are represented by WOULD_BLOCK, NOT_OPEN, TOO_LARGE, NO_CODEC and NOT_FOUND.
INVALID_ARGUMENT stays a result of `publish` and `call` (6.7). MALFORMED is not a result of any other step.

### Steps that check

Callbacks are recorded in the order they happen, also those of the handlers that return a refusal. Each `got` line takes the
oldest recorded callback and must match it in every key written. Before the next step that enters the core (`tx`
included) and before `end`, the record must be empty. A step that only sets something (`clock`, `nonce`, `on_message`, `on_request`) enters
nothing and records nothing, so the rule applies to the step after it. The `got`, `state`, `count` and `deadline` lines read; they never enter the core.

- `got message ch=N id=N ack=0|1 payload=BYTES`
- `got request ch=N id=N call=N deadline=MS payload=BYTES` (`deadline`: the relative field of the REQUEST in ms, as it arrived)
- `got result call=N status=N payload=BYTES` (call=0: an acknowledged publish or a ping; status: google.rpc.Code number)
- `got event NAME [arg=VALUE]`. NAME: OPEN (arg: the agreed id count), ESTABLISHED_NOT_OPEN (arg: the status name, e.g.
  MALFORMED), INCOMPATIBLE_VERSION, SESSION_LOST (arg: RETRIES, CLOSE_RECEIVED, PEER_RESTART, SETUP_TIMEOUT, MTU or TRANSPORT_DOWN,
  the causes of 8.7; there is none for LOCAL_CLOSE, which is still counted in SESSIONS_LOST, and none when the state was HELLO), NAMES_DIFFER, SCHEMAS_DIFFER,
  NO_COMMON_CODEC (one event, no argument, 9.2), CAN_SEND (no argument, 6.7), CALL_CANCELLED (arg: call id), CALL_EXPIRED (arg:
  call id). The key of the argument is literally `arg`. Order (8.6, 8.7, 6.7): at the peer's SETUP NAMES_DIFFER, SCHEMAS_DIFFER,
  NO_COMMON_CODEC, then OPEN; at a session loss first the completions of what was in flight, then SESSION_LOST; a completion
  before CAN_SEND. A SETUP and a CLOSE have no completion, and neither has a best-effort publish (8.7: it never reports one, also
  when it is in flight at the loss).
- `state CLOSED|HELLO|ESTABLISHED|OPEN`
- `count NAME=N ...`: the local counter NAME has exactly this value. Counters start at 0 in every case; a session loss does not clear them (8.7 lists what it
  clears). The 35 names of 3.6 (any of them may be written):
  - the 20 drop reasons: BAD_FORMAT, BAD_TYPE, RESERVED_FLAG, TRUNCATED, BAD_VARINT, BAD_FRAGMENT, BAD_HELLO, CRC, COBS,
    FRAME_TOO_LONG, EMPTY_FRAME, OVERSIZE, NOT_ESTABLISHED, STALE_SEQ, GAP, NO_SLOT, NO_CHANNEL, UNSOLICITED_ACK, BAD_ACK, PROTOCOL;
  - the 7 refused counters: REFUSED_NOT_OPEN, REFUSED_UNKNOWN_ID, REFUSED_UNSUPPORTED, REFUSED_NO_HANDLER, REFUSED_MALFORMED,
    REFUSED_TOO_LARGE, REFUSED_BUSY;
  - HANDLER_BAD_RESULT (not a drop reason: a handler result that Link could not use, counted together with REFUSED_MALFORMED, 7.3);
  - the 7 other local counters: PACKETS_IN, PACKETS_OUT, RETRANSMITS, SESSIONS_OPENED, SESSIONS_LOST, WOULD_BLOCK, CALLS_EXPIRED.

  A case that ends with PACKETS_IN and PACKETS_OUT has them from its own `rx` and `tx` steps: PACKETS_OUT is every `tx` that
  returns bytes (retransmissions included). PACKETS_IN is every non-empty `rx` unit on a datagram binding; on a stream binding it
  is every frame that is handed to 3.5 (a CRC or OVERSIZE failure included), not an empty frame, a frame that fails COBS, a
  frame longer than Fmax, or the frame `01` (3.5 step 1, 3.6). SESSIONS_LOST counts every loss of a session (also a LOCAL_CLOSE
  from ESTABLISHED or OPEN, which reports no event; not the end of state HELLO). WOULD_BLOCK counts only the send calls whose
  result is WOULD_BLOCK; CALLS_EXPIRED does not count the deadline of a call in Replied, REPLYING or Cancelling.
- `deadline MS` or `deadline -`: the next time the link needs "time is now" (absolute), or none. Used only where a single
  timer of 6.5 runs (the HELLO repeat in state HELLO). The time is a u64, and "no deadline" is the `-` written here, whatever value the
  runtime uses for "no timer" (see `now`).

### Streaming calls

These additions to "linkvec 1" are used only by `streaming.linkvec` and `security_streaming.linkvec`; a harness that does not stream skips both files.

- Link key `stream_window` [0]: the own W of the HELLO (byte 15, bits 7-4, spec 3.4). The peer's W is in the HELLO of the `open_*` macros.
- `item call=N payload=BYTES -> RESULT` (the caller's send of an ITEM), `end call=N -> RESULT` (the caller's END) and `ritem call=N
  payload=BYTES -> RESULT` (the callee's RITEM). RESULT is one of the local results of 6.7 and 7.7: OK, WOULD_BLOCK, NOT_OPEN, TOO_LARGE,
  NO_CODEC, INVALID_ARGUMENT, NOT_FOUND, UNSUPPORTED. WOULD_BLOCK of these steps is counted in WOULD_BLOCK like that of `publish`.
- `consume side=caller|callee call=N n=N -> RESULT`: the application takes n items of the incoming stream (the RITEMs at the caller, the ITEMs
  at the callee; 7.7 rule 2). RESULT is OK, INVALID_ARGUMENT or NOT_FOUND. **Delivery never consumes: only `consume` does.**
- `on_item -> RESULT`: what the item callback returns from now on [OK], for the ITEMs at the callee and the RITEMs at the caller. Like `on_message`: OK, BUSY,
  NO_HANDLER, UNKNOWN_ID, UNSUPPORTED and MALFORMED (the API value INVALID_ARGUMENT) are used; the results Link cannot use are written as
  WOULD_BLOCK, NOT_OPEN, TOO_LARGE, NO_CODEC and NOT_FOUND (answered MALFORMED, counted HANDLER_BAD_RESULT and REFUSED_MALFORMED, 7.3).
- Checks: `got item call=N payload=BYTES` (an ITEM delivered at the callee), `got ritem call=N payload=BYTES` (an RITEM at the caller),
  `got event REQUEST_END arg=CALL` and `got event STREAM_FAILED arg=CALL status=N` (N: the status of the table of 7.5).
- An END, a GRANT or an RGRANT that is queued while the channel's position is free is returned by the next `tx`, as a CANCEL is (7.7, `calls.linkvec`); `tx -` is written only while the position is held. `gen_strm_lib` refuses a case that expects `tx -` with an END queued at a free position.
- RETRANSMITS counts only the resends of the retransmission timer (3.6): the same DATA bytes taken again after a `now` or `clock` step in the same session. The same bytes in a new session (after a loss) are a new message and count nothing.
- An acknowledged `publish` completes at its final ACK: `got result call=0 status=0 payload=-` follows that `rx` (before CAN_SEND, when flagged).

The helpers are `lk_strm` (the packets, the credit counters and the Pair with a stream_window), `lk_strm_check` (X8 and section 15 asserted)
and `gen_strm_sc`, `gen_strm_sc2` (the script of one call), `gen_strm_lib`; `gen_strm_*` hold the cases.

### Protected sessions

Added for `security.linkvec` and `security_streaming.linkvec`; nothing here changes a file without `security=required`. The crypto of the files is made by `vectors/tools/lk_noise.py`, `lk_noise_run.py`, `lk_x25519.py` and `lk_chacha.py` only; `lk_seal_check.py` checks the prologue and the two hashes printed in 10.10.

- Link keys (`link` line): `security=off|required` [off], `key_id=N` [0] (0 to 255), `keys=ID:KEY,...` [none] (ID decimal 0 to 255, KEY 64 hex digits, no spaces).
  A link without the three keys is a build with security off; it drops SEALED as BAD_TYPE in every state (10.2).
- `ephemeral KEY` (64 hex digits): one more X25519 private key for the key-pair source of the crypto interface (10.4); the keys form a queue and each is
  used once, when the core asks for a key pair. A case fails when the queue is empty at the moment of the request. The step only sets, it enters nothing.
- `send_counter HEX8`: the next SEALED packet this side builds takes this counter (3.7, the sender); legal only while the side is keyed. It only sets. The step needs a test-only hook in the runtime (a call that sets the send counter of the keyed side). A runtime compiles that hook out of its normal builds, so a product cannot set a counter; the test build that runs `security.linkvec` has the hook.
- `crypto_fail CALL [N]` (**defined, no runner implements it yet**; no case of any file uses it): the N-th call of the function CALL of the crypto
  interface (10.1) that the link under test makes after this step returns an error, once; the calls before it and after it work [N = 1, a decimal number from 1].
  CALL is `keypair` (the key-pair source, 10.4), `dh` (X25519: an error result, not a rejected value and not an all-zero result, which are AUTH), `sha256`,
  `hmac`, `seal` or `open` (an error result of the library, not a tag that does not verify, which is AUTH). The step only sets and enters nothing. A case that
  uses it must have its N-th call made, and fails when the link under test never calls it. The result that a case then expects is the one of 10.3,
  "Failure of the crypto interface": at the responder the status UNSUPPORTED in the final ACK of message 1 and `got event SECURITY_REFUSED arg=UNSUPPORTED`;
  at the initiator that builds message 1 no SECURE message (`tx -`) and the same event; at the initiator on message 2 UNSUPPORTED; a failed `seal`
  `got event SESSION_LOST arg=SECURITY`, the cause SECURITY of 8.7; a failed `open` the counter AUTH and nothing else (the counter is not marked). The runner
  needs a test-only wrapper of the provider, like the hook of `send_counter`, compiled out of a normal build.
- Events: `got event SECURITY_REFUSED arg=STATUS` (STATUS: UNSUPPORTED, UNKNOWN_ID, MALFORMED, AUTH, TOO_LARGE; once per session, reported at once and not stopping setup_timeout, 8.6, 10.3),
  `got event SECURITY_DIFFERS` (no argument, 8.2), and `got event SESSION_LOST arg=SECURITY` (the counter FFFFFFFF would be needed, 3.7, 8.7).
- Counters: the four names PLAIN, NO_KEYS, REPLAY and AUTH (3.6) join the 35 above, 39 in all; a build with security off counts none of them.
  The files write them after the handshake of a required link; a counter that is not written is not checked.
- Every sealed `tx` and `rx` is preceded by one comment line `# tx counter N, inner HEX` (or `# rx ...`): the counter as a decimal number and the inner packet
  in hex. The step itself stays `tx HEX` or `rx HEX` (two words), so a harness reads the comment only as a help. Sealed packets are never
  the same twice (a retransmission has a new counter); a case that retransmits sets RETRANSMITS by hand, because it cannot tell them from new packets.
- A handshake macro (`hello_*`, `estab_*`, `keyed_*`, `open_*`) begins with the `ephemeral` steps of its session. Link A is the Noise responder (its nonce is the
  smaller), link B the initiator; the ephemeral keys are those of RFC 7748 6.1 (Alice for the initiator, Bob for the responder) in the first session; the second session uses two keys of `lk_seal.py` (bytes 7i+3 and 11i+5).

### Function cases (no link, for the frame layer)

A function case is a `case` block with its `ref` and one line:

- `crc prefix=BYTES packet=BYTES -> CRC` (CRC-32/ISO-HDLC over prefix then packet, as 8 hex digits, the u32 value)
- `cobs_encode BYTES -> BYTES` (without the delimiter)
- `cobs_decode BYTES -> BYTES` or `-> ERROR`

### Function cases of the MQTT 5 binding (`vectors/pending/mqtt.linkvec`, spec 4.7)

Four more functions, also with no link. A byte string is hex as everywhere (`-` is empty), so a topic name, a prefix and a device_id are
written as the hex of their bytes and the comment under `ref` shows them as text. A direction is the word `from-device` (the unit goes from
the device to the host) or `to-device`. A line of these functions may be longer than 120 columns (a topic name has up to 205 bytes).

- `mqtt_topic prefix=BYTES device=BYTES dir=DIR -> BYTES` or `-> ERROR`: the topic name of a PUBLISH, `<prefix>/<device_id>/<direction>`
  (4.7 Topics). ERROR when the prefix breaks its rules (one or more levels of A-Z, a-z, 0-9, `.`, `_`, `-`, no empty level, at most 128
  bytes, so none that starts with `$`, has a wildcard or is empty) or the device_id breaks its rules (1 to 64 bytes of the same characters
  without `/`).
- `mqtt_parse_topic prefix=BYTES topic=BYTES dir=DIR -> BYTES` or `-> ERROR`: the device_id of a received topic name, compared byte for byte.
  ERROR for any name that is not `<prefix>/<device_id>/<direction>` with that prefix, that direction and a valid device_id: another direction,
  another prefix, an extra or a missing level, an invalid device_id. The prefix given is valid.
- `mqtt_unit_size c=N p=N topic=N props=N -> N`, `-> DOWN` or `-> INVALID_ARGUMENT`: the unit size U of 4.7 Unit size. `c` is C; `p` is the
  Maximum Packet Size of the CONNACK, or `-` when it is absent; `topic` is the length of the topic name (the full name, also with a Topic
  Alias); `props` is the length of the properties field with its own length byte (1 for none, 4 with a Topic Alias). U is the largest
  payload, not above min(65535, C), whose whole PUBLISH packet is not above P: 1 + R + 2 + topic + 2 + props + U bytes, where R is the length
  of the remaining length field of that packet (1 below 128, 2 below 16384, 3 below 2097152). When a packet of P bytes exists this is
  U = P - H with H = 1 + R + 2 + topic + 2 + props; for P = 130 and P = 16387, the size of no packet, it is the U of P - 1. With no P it is
  min(65535, C). `DOWN` when U is below 20: the binding does not report transport up. `INVALID_ARGUMENT` when C is below 20, whatever P is:
  the binding refuses to start.
- `mqtt_inflight rm=N -> N` or `-> PROTOCOL_ERROR`: the in-flight limit N, the smaller of 64 and the Receive Maximum of the CONNACK (`-` when
  absent, 65535). `PROTOCOL_ERROR` for 0: a protocol error of the broker (MQTT 5 section 3.2.2.3.3), the binding sends DISCONNECT with reason
  code 0x82, closes the connection and does not report transport up.

### Function cases of the CAN binding (`vectors/pending/can.linkvec`, spec 4.8)

Thirteen more functions, also with no link. A byte string is hex as everywhere (`-` is empty); a frame is the hex of its data bytes, as put on the bus (a
classic frame is not padded, a CAN FD frame is filled with `CC` to a valid length, 4.8 Frames and Padding). `frame=classic` or `frame=fd` comes first and `txdl=N` second
(TX_DL, the sender's frame data length of a first frame: 8 for classic, 8, 12, 16, 20, 24, 32, 48 or 64 for FD). A line of these functions may be longer
than 120 columns. A number is decimal; an identifier is 8 hex digits (29 bits).

- `can_fd_len n=N -> F`: the smallest frame data length of CAN FD that holds N bytes: N up to 8, else 12, 16, 20, 24, 32, 48 or 64.
- `can_split frame=F txdl=N unit=BYTES -> FRAME FRAME ...`: the frames of one unit, in the order they are sent (the first is an SF or an FF), as 4.8 Frames
  and Sender say: SF `0L` for 1 to 7 bytes, `00 L` for 8 up to F - 2 (FD only); an FF `1H LL` (F - 2 bytes) up to 4095, else `10 00` and the u32 (F - 6
  bytes); CFs `2N` of F - 1 bytes, N from 1 and then modulo 16; the last CF carries what is left; FD frames filled with `CC`. The unit is 1 to 65535 bytes; a unit of 0 bytes (`unit=-`) gives the one word `INVALID_ARGUMENT` in place of frames (4.8 Unit size).
- `can_shape frame=F txdl=N len=N -> first=BYTES f=N n1=N cfs=N lastseq=N|- lastf=N|-`: the same split for a unit of LEN bytes whose bytes are not written:
  `first` the PCI bytes of the first frame (1 byte for an SF of 1 to 7, 2 for the other SF and for an FF, 6 for the escape), `f` its frame data length, `n1` the unit bytes in it,
  `cfs` the number of CFs, `lastseq` the N and `lastf` the frame data length of the last CF (`-` and `-` when there is no CF). A `len` of 0 or above 65535 gives the one word `INVALID_ARGUMENT` (4.8 Unit size).
- `can_rx max_packet=N bs=N stmin=N room=B frames=F,F,... -> ITEM ...`: a receiver that is idle gets the frames of the peer's identifier in this order (`-` is a frame
  of no data byte); `max_packet` is its own, `bs` and `stmin` the values it announces, `room` 0 when the hand-over has no room for a unit (4.8 Receiver). The items, in order:
  `fc:BYTES` an FC it sends (3 bytes; an FC OVFLW is `320000`, 4.8 Frames), `unit:BYTES` a unit it hands over, and as the last
  item `ctr=NAME,NAME` the counters that go up, each name as often as it goes up, compared as a multiset, in any order (`ctr=-` for none). A line with no `ctr=` does not check the counters
  (the format allows it; every `can_rx` line of the file has one). `-` alone: no FC, no unit, no `ctr=` check. The counters are CAN_BAD_FRAME, CAN_UNEXPECTED, CAN_SEQ and CAN_RX_FULL.
  The timeouts are not part of it: no time passes between two frames.
- `can_fc bs=N stmin=N -> BYTES`: the FC CTS that a receiver announces: `30`, BS, STmin (STmin 0 to 127, whole milliseconds).
- `can_fc_parse frame=BYTES -> cts bs=N stmin=MS`, `-> wait`, `-> ovflw`, `-> abort` or `-> bad_frame`: what a sender that waits for an FC takes from one: the flow status 0 CTS with BS and the
  STmin in milliseconds (0 to 127 as it is; 241 to 249 are 100 to 900 microseconds, which the sender rounds up to 1; any other value is 127), 1 WAIT, 2 OVFLW, 3 to 15 abort (the transfer is
  aborted); `bad_frame` for a frame too short for its PCI (an FC has 3 bytes; the BS and STmin of a WAIT or OVFLW are not looked at). Bytes after the third are padding.
- `can_fc_seq frames=F,F,... -> ITEM ...`: the FCs that a sender gets from its peer, in this order, while it waits: after its FF, and after each CTS for the next block (4.8 Sender; the CFs between are not part of it). Each frame is read as `can_fc_parse` reads it. Items, in order: `cts:BS:MS` for each CTS (STmin read as there; the count of WAITs starts again at 0 after it); `abort` when the sender aborts (an OVFLW, a status of 3 to 15 or the 4th WAIT in a row for one block; no case has a frame after it); `waiting` as the last item when the frames end and the sender still waits; and, last, `ctr=NAME,NAME` the counters (CAN_FC_ABORT, CAN_BAD_FRAME), as for `can_rx`. A WAIT has no item. A malformed frame (`bad_frame`) is counted CAN_BAD_FRAME, ignored, and neither a WAIT nor the end of a series.
- `can_id_fixed p=N ta=N sa=N -> ID`: the identifier of a frame of the fixed 29-bit form from node SA to node TA with priority P (0 to 7): (P << 26) | 0xDA0000 | (TA << 8) | SA (4.8 Addressing).
- `can_id_pair own=N peer=N p=N q=N -> tx=ID rx=ID`: the pair of a node with address OWN: tx is `can_id_fixed p=P ta=PEER sa=OWN` (this node's priority), rx is `can_id_fixed p=Q ta=OWN sa=PEER` (the
  peer's priority; the peer's tx_id is this node's rx_id).
- `can_id_accept own=N peer=N id=ID -> yes|no`: whether a node with address OWN and peer address PEER takes a frame of that 29-bit identifier: bits 25 to 0 must be 0xDA, OWN as TA, PEER as SA;
  bits 28 to 26 (the priority) are not looked at.
- `can_id_explicit tx=ID rx=ID bits=11|29 -> ok|INVALID_ARGUMENT`: the explicit pair of identifiers (4.8 Addressing): `ok` when each is within its format (at most 0x7FF, or 0x1FFFFFFF; the identifiers are 8 hex digits in both formats) and the two differ, else `INVALID_ARGUMENT`.
- `can_max_packet u=N -> N`: the default own max_packet of a unit size U: U - 4.
- `can_unit_size u=N peer=N -> N`: the largest unit this node sends: its packet size min(U - 4, the peer's max_packet) (4.2) plus the trailer, so min(U, peer + 4); 4096 and more uses the escape of the first frame.

Where 4.8 refuses a setting out of its range (What a deployment configures), the result is the one word `INVALID_ARGUMENT` in place of the value: `can_fc` (STmin above 127, BS above 255), `can_id_fixed` (P above 7, TA or SA above 255), `can_id_pair` and `can_id_accept` (the same for their numbers, and own address equal to the peer's), `can_max_packet` and `can_unit_size` (U below 24 or above 65535).

A runner of `can.linkvec` needs these thirteen functions and the words above. The state machine of 4.8 (the four timeouts, STmin as a delay, bus-off) needs time and frames
and is not in the file.

## 3. How a harness runs a link case

1. Build the link from the `link` lines; no transport is up (state CLOSED), the clock is 0, the nonce queue and the handler
   results (OK) are the defaults. Ignored events are not recorded.
2. Run the steps in order (`run NAME` is replaced by the steps of the macro). Every step that enters the core (`now`, `up`, `down`,
   `set_mtu`, `rx`, `tx`, `publish`, `call`, `cancel`, `reply`, `ping`, `close`) first runs the timers that are due (spec 1) and needs an empty record
   of callbacks; `now`, `up`, `down`, `set_mtu` and `rx` must return OK. `clock MS` only sets the clock; the timers due at MS run at the next of these.
3. `tx`: ask the core for one packet (into a buffer of at least the wire unit size); with a CRC binding it is the packet plus the trailer, with a stream binding the COBS
   frame plus the `00`. Compare all bytes. `tx -`: nothing may come back.
4. `got`: pop the oldest recorded callback and compare the keys written. The record must be empty before the next step that enters the core.
5. `count`, `state`, `deadline` read the core; they never change it. `clock` does not enter it.

## 4. Conventions of the files

- The link under test is A (nonce 0x11223344, max_message 1024, frag_window 8) or B (nonce 0xA1B2C3D4, max_message 256,
  frag_window 4), as in X3; the peer is the other one. The HELLO bit RELIABLE of a side is its `reliable` AND its `ordered` (spec 3.4):
  both sides are RELIABLE unless `reliable=0` or `ordered=0` is given (the peer's bit can be set by `peer=dict(reliable=1)` in a generator).
- Default table: n = 3, digests 00000000,09E263A3,38EFEE64,14BBBE7F (generator.md 5.3, checked by hashlib in the tool),
  schema BCA9AFE5, codec 1. X4 and X6 use a table of 4 entries; d(4) = CAFE0004 is invented (the spec gives none; digests are
  opaque and both sides use the same).
- Macros of the handshake (steps of X3): `hello_K` (up and the first HELLO, state HELLO), `estab_K` (ESTABLISHED, own SETUP
  taken), `ready_K` (the peer's SETUP processed and acknowledged), `open_K` (OPEN). `K` names the link configuration the macro
  is for; a macro must only be used in a case whose `link` lines are that configuration (its HELLO bytes contain them).
  `open_b_second` is the side that answers first (B in X3).
- Stream (serial) cases: the first frame the link takes after `up`, and a frame taken 100 ms or more after the previous one,
  starts with the extra `00` in the same unit (`tx 00 FRAME`, spec 4.4); a frame taken less than 100 ms after the previous
  one does not. A received `00` in front of a frame is an empty frame, and so is the frame `01` (it decodes to zero bytes): EMPTY_FRAME, not counted in
  PACKETS_IN.
- Payload bytes of the large transfers are `i mod 256`; the packets are cut by the rule of 6.1 (fill every packet but the last).

## 5. Regenerating and checking

```
python3 -I vectors/tools/gen_all.py            # rewrites every vector file (all 16 generators)
python3 -I vectors/tools/gen_all.py --check    # exit 1 if a checked-in file differs
python3 -I vectors/tools/gen_NAME.py [--check] # one file: gen_frame, gen_examples, gen_bad, gen_hs_hello, gen_hs_setup,
                                               # gen_hs_session, gen_rel_*, gen_call, gen_call_crc, gen_stream, gen_strm, gen_sec, gen_sec_strm
tools/check_vectors.sh [FILE...]               # syntax of the .linkvec files against this format (now/clock never go back; a link key twice is accepted)
bazelisk test //tools:check_vectors_test       # the same under Bazel
```

`gen_all.py` first runs `lk_selfcheck`: the helpers must reproduce, byte for byte, the examples of section 16, the CRC values of
4.3 and 15, the COBS table of 4.4 and the digests of generator.md 5.3. A difference stops the run: it is a finding, not
something to adjust. To add a vector file: write `gen_NAME.py` with `build()` returning the text, and add one line to
`GENERATORS` in `gen_all.py`; `--check` of `gen_all.py` covers every file of `vectors/`. Python 3.9 or later, standard
library only; every file is at most 200 lines and every function has a docstring.

### Helpers (in `vectors/tools/`, import them by module name)

| Module | Contents |
|---|---|
| `lk_wire` | `hx`, `unhx`, `varint`, `u16`, `u32`, `crc32`, `crc_with_prefix(prefix, packet)`, `cobs_encode`, `cobs_decode` (raises ValueError) |
| `lk_pkt` | `data`, `frag`, `split(ch, kind, seq, header, payload, size, ack)` (6.1), `ack_final`, `ack_progress`, `hello`, `h_publish`, `h_request`, `h_reply`, `h_cancel`, `tlv`, `setup_payload`, `trailer(sender, receiver, packet)`, `frame`; constants for statuses, kinds and opcodes |
| `lk_pair` | `Pair(key, role, peer, zero=(keys), **link keys)`: the link under test and its peer (`zero`: keys written as 0, see 6); `.link()` lines, `.tx(pkt, lead=False)` / `.rx(pkt, lead=False)` steps with CRC and framing applied (`lead`: the extra 00 of 4.4), `.hello_me`, `.hello_pr`, `.setup_packets`, `.size()`, `.hs(state, second)` handshake steps |
| `lk_out` | `Vec(title, strict=False)` (strict: no case ignores an event) with `.run(pair, state)`, `.case(name, ref, pair, steps, ignore=None, io=False)` (io: end with PACKETS_IN and PACKETS_OUT counted from the steps), `.fn(name, ref, line)`, `.text()`; step builders `count`, `got_msg`, `got_res`, `publish`, `call`, `clock(ms)` (the step `clock MS`) |
| `lk_units` | `stream_units(chunks, max_packet, crc=True)`: the units a 4.4 stream receiver hands to 3.5 (empty frames, COBS errors and FRAME_TOO_LONG left out); `rx_count(steps, pair)`: PACKETS_IN of a list of steps (datagram: non-empty `rx`; stream: framed units) |
| `lk_jumps` | `JUMPS`: the clock jumps of spec 13 (2^31 ms, 25 days, 2^32 + 50 ms) as (name, ms, text) |
| `lk_strm`, `lk_strm_check` | the packets of the five stream kinds, `Sender` and `Receiver` (the credit rules of 7.7), `SPair` (a Pair with a stream_window); `lk_strm_check.run()` asserts X8, section 15 and the HELLO byte 15 (called by `lk_selfcheck`) |
| `gen_strm_sc`, `gen_strm_sc2`, `gen_strm_lib` | `Sc` and `Sx`, the script of one streaming call (seq, credit, CAN_SEND flag), `SVec`, `caller`, `callee`, `pay` |
| `lk_x25519`, `lk_chacha`, `lk_noise`, `lk_noise_run`, `lk_noise_check`, `lk_noise_cmp` | X25519, ChaCha20-Poly1305 and the Noise handshake of 10.3 from RFC 7748, RFC 8439 and Noise revision 34, checked against the RFCs and one cacophony vector (`vectors/third_party/noise/`; the same entry is in `vectors/noise/`, which `tools/check_noise_vectors.sh` guards by hash, see its README); `lk_noise_cmp` also against the `cryptography` package, outside the normal run. For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1). |
| `lk_seal`, `lk_seal_flow`, `lk_seal_pair`, `lk_seal_check` | the protected session (3.7, 10.3): prologue, `Run` of one handshake, `seal`, `Flow` (sealed packets with the counters of both directions), `SPair`, and a check against 10.10. Crypto only through the `lk_noise*` modules. For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1). |
| `gen_bad_lib` | `A` (default link), `Raw`, `pub`, `drop(...)`, `probe_ack`, `probe_be`, `probe_ping` |

## 6. Where this package departs from format.md or fills a silence

- **Width.** A byte string of 32 bytes or more can make a line longer than 120 columns (the 254 and 255 byte COBS rows of 4.4,
  the 1024-byte transfers of X6, the 40-byte publish of X4, and every publish, call, rx, tx or got line with such a payload). The files allow this for such lines and for nothing else
  (`check_vectors.sh` enforces it); the format has no continuation line. Such lines are in every file but crc_binding and sequence.
- **Function cases** sit in `case` ... `end` blocks; the format did not say. The MQTT and CAN functions (above) are lines of hex that may pass 120 columns;
  `check_vectors.sh` lets a line that begins with `mqtt_` or `can_` do so.
- **`clock MS`** (added to "linkvec 1"): sets the time of the case without entering the core, so that a timer can be due at the time
  of the next step (spec 1: every entry runs the timers that are due first). `check_vectors.sh` also checks that `now` and `clock`
  never go back inside a case.
- **`got event ... arg=VALUE`**: the key is literally `arg`.
- **Zero for a default.** The cases `dflt_*` write `rx_slots`, `tx_slots`, `max_calls`, `frag_window`, `ack_timeout`, `retries`, `reassembly_timeout` or `setup_timeout` as 0, which api.md section 2 replaces by the default of spec 6.5 and 13 (every one of these keys has "0 = default" there), so that a harness passes 0 and the core's own default is what the case shows.
- **Hand-written digests.** `digests` lists every d(k); the format cannot say "one constant digest for the whole table" (9.3).
- **`link` wrapping.** `link` lines are repeated to stay inside 120 columns; `ref` texts are kept inside 120 columns too.
- **Streaming (`streaming.linkvec`).** Where spec 7.7 was silent the spec was changed first and a case checks the new rule (the result of
  consume(), a second END, the answer to an END, when a grant raises the limit, a message that waits for a BUSY resend); where the
  walk-through 2 of section 15 gives no W for A, 2 is used (B's is 2); the vectors `grant_equal_and_lower_*` follow the literal text of
  rule 5 (a value between sent and the limit is taken and lowers it; the same value as the limit is a repeat). A WOULD_BLOCK for the application is
  returned while an END or a grant waits for the channel; CAN_SEND follows the flag of 6.7 and is reported when the ITEM's slot
  is freed even when the END or CANCEL takes the position at once. `item` at a callee and `ritem` at a caller name a call of the other table: NOT_FOUND.
- **Counters PACKETS_IN and PACKETS_OUT** are written at the end of a case from its own `rx` and `tx` steps (generator
  option `io`), so they follow from the steps and the definition in 3.6; they are not a second reading of the spec.

## 7. What is still open

Two lists: what spec.md decides and a case checks (for the record), and what no vector covers. Places in spec.md are given by section and
by the name of the paragraph or table, not by line.

Decided and checked:

- PACKETS_IN beside bad frames, HANDLER_BAD_RESULT with REFUSED_MALFORMED, the REFUSED counters of a d = 255 copy, the order of the local
  rejections of 6.7 (that of `reply` too) and the counter of an oversize CLOSE (3.5, 3.6, 5.2, 6.7, 8.5).
- The cause MTU (4.2: what a message in flight is, the kept packet size, BusyWait, a message with no packet made, the loss inside
  `set_mtu`), and that a best-effort publish gets no completion at a loss (8.7).
- CAN_SEND is a hint (6.7); a waiting CANCEL takes the freed position first (7.4: a case checks it). The order of several waiting CANCELs
  is not specified (7.4): no case depends on it.
- CAN_SEND at a REPLY (6.7, 7.4): reported only when something becomes free. A REPLY that finds an ITEM, an END or an RGRANT in flight moves the
  entry to Replied and reports nothing; the final ACK of that message reports it. With nothing in flight the REPLY frees the entry and reports it,
  after the completion (cases `reply_*_in_flight_can_send_at_ack`, `reply_nothing_in_flight_can_send_*`).
- A timer that is due at the time of the next step (spec 1), with the step `clock`: `set_mtu` with a retransmission or the last retry
  due, the last retry's timer with a DATA packet, a final ACK or a HELLO, setup_timeout with the peer's SETUP, a call deadline with its
  REPLY, the reassembly timer with the next fragment. A stray packet in the step that enters state HELLO (6.5, 8.2: the one pending
  HELLO counts for every cause that asked for it).
- Rules that the check of f72367a found open and that both cores follow (5.4, 6.2, 6.6, 7.4): a repeat of the first fragment with another
  total_len or other bytes; what restarts the reassembly timer; the callee entry of a refused first fragment and of a slot that times
  out; the REQUEST of a cancelled call answered BUSY; the 9th BUSY of a REPLY and of a CANCEL.

Not covered by any vector:

- Call ids (7.4, "Call ids"): the counter skips the id of every entry still in the table of issued calls, a Replied entry too. This shows
  only after the counter wrapped, after 65535 calls in one session; the format has no step that sets the counter, and a case would need
  three steps per call (about 6 MB).
- SESSION_LOST events (8.7, "Events the core reports"): those "of a flood of HELLOs may be coalesced"; no rule says how many are
  delivered, so no vector floods a session with HELLOs that reset it.
- Completion order (8.7, "Causes"): with more than one item in flight at a loss the order of the completions is "no specified order";
  every case has one item in flight.
- Opaque digests (9.3, last paragraph, and 16 X4, X6): digests are "opaque u32 numbers", but the 4-entry table of X4 and X6 needs d(4),
  which no example gives (section 4 above).
- Time that goes back (spec 1, api.md 2): the clamp (a time smaller than the last one is taken as the last one, nothing runs again) is
  defined behaviour of every core, but the format forbids such a step (`now` and `clock` never go back, section 2;
  `tools/check_vectors.sh` enforces it).
- The first nonce 0 (`up 00000000`): transport up with nonce 0 returns INVALID_ARGUMENT in both APIs (api.md sections 2 and 5.2) and the
  first nonce is never replaced; the step `up` must return OK.
- State at the callback (8.7): "the state has already changed when the completions and SESSION_LOST are reported". A `state` line is read
  after the whole step, and the format has no step that calls publish, call, ping or reply from a callback (NOT_OPEN; NOT_FOUND for
  reply, because every table is cleared before the first completion). A key `state=` of `got` could record it; this format does not
  define it.
- A send inside a completion callback (7.4, "needs a CANCEL"): a send made inside the CANCELLED or DEADLINE_EXCEEDED callback of a call that
  needs a CANCEL returns WOULD_BLOCK. Only a send from inside the callback shows it (the previous item); after the step the result is
  WOULD_BLOCK either way.
- Defaults with no 0: `channels`, `max_message`, `max_packet` and `mtu` have no 0 in api.md 2 (`max_packet` and `mtu` no default in the
  spec either), so a case can only leave them out, and a harness that fills in the default of section 2 shows nothing of the core's
  default. The format would need "a key not given is not passed to the core", or a 0 for these keys.
- An mtu above 65535 (4.2): INVALID_ARGUMENT in both APIs; no vector gives one (see `set_mtu`).
- Streaming: no vector has a window above 15 (W is 4 bits).
- A failure of the crypto interface at run time (10.3, "Failure of the crypto interface": UNSUPPORTED at the responder, a refusal at the initiator, the cause SECURITY
  for a failed seal, AUTH for a failed open): the step `crypto_fail` (see "Protected sessions") is defined, but no runner implements it and no case uses it, so no
  shared case checks these rules. Each runtime tests them itself (runtime-go: a provider that fails call number N, run for every N over a whole session at each side).
- Format limits (not the spec): a `reply()` result other than those listed cannot be written; the format has no step that reads the
  codec of a direction (tx_codec, rx_codec of 9.2), so only its effects (NO_CODEC, NO_COMMON_CODEC) are checked.
