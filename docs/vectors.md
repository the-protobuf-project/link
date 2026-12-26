# Link test vectors: the format "linkvec 1"

One text format, read by the test harness of every runtime (C, C++, Kotlin, later others). A vector drives ONE link under
test through the three entry points of the specification ("bytes arrived", "time is now", "give me bytes to send") and
the application calls, and states what must be observed. Everything is written in terms of the specification
([spec.md](spec.md)), not in the names of one language's API. A runtime passes when every case of every file passes.

Every byte, callback, counter and state in the files comes from the spec text, by a script written from the spec
(`vectors/tools/`, see "Regenerating"). No vector was taken from a runtime. Section numbers and line numbers are those of spec.md.

## 1. Files

| File | Cases | What it holds |
|---|---|---|
| `vectors/frame.linkvec` | 42 | Function cases (no link): the CRC check value and the CRC cases of spec 4.3, 15 and 16 (X1 serial, X5, the A=2,B=4 then A=3,B=5 case, the reflected X2 packet); every row of the COBS encoder table of 4.4, the X1 and X5 frames, more runs of 253 and 254 bytes; the decoder (inverse of every encoding, non-canonical input) and its errors. |
| `vectors/examples.linkvec` | 35 | X1 to X7 of section 16 as link cases, each side as the link under test where the example shows both: X1 (BLE send and receive, serial receive), X2 (caller, callee), X3 (A and B handshake), X4 (sender, receiver, the progress-ACK variant with a gap), X5 (framed HELLO), X6 (header arithmetic, the 1024-byte transfer at packet sizes 20, 244 and 1396, readings beside a transfer, CANCEL, PING, CLOSE), X7 (fragmented SETUP). |
| `vectors/bad_input.linkvec` | 208 | At least one case for every drop reason of 3.6 (all 20) and every step of 3.5, in the state where it applies; the refused statuses (counted as REFUSED_*); SETUP errors and differences (8.5, 9); a received CLOSE. Each case checks the counter, that nothing is sent (`tx -`), and the state; most end with a probe that the sequence state is unchanged. |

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
  repeated, the files wrap it at 110 columns; a key not given has the default below), `ignore event NAME` (such callbacks are not
  recorded).

### Configuration keys of `link` (defaults in brackets)

max_packet [244], mtu [20], channels [4], max_message [1024], rx_slots [2], tx_slots [2], max_calls [4], frag_window [8],
ack_timeout [0 = the spec default for the mode], retries [0 = default], reassembly_timeout [3000], setup_timeout [10000],
boundaries [1], integrity [1], ordered [1], reliable [1] (the transport facts of spec 4; connected is given by `up` and `down`),
names [0] (table entries n), digests [-] (d(0)..d(n) as 8-hex-digit values joined by commas), schema [00000000],
codecs [1] (codec ids joined by commas, most preferred first).

`max_packet` is the own max_packet of HELLO (the largest packet the link can receive); `mtu` is the transport unit size (for a
stream binding the configured mtu). The packet size for sending is min(usable mtu, the peer's max_packet) (4.2). CRC is on
when integrity or ordered is 0; COBS framing is on when boundaries is 0.

### Steps that do something

- `now MS`: the clock becomes MS (absolute, starts at 0, never goes back); the harness then calls "time is now".
- `up NONCE` / `down` / `set_mtu N`
- `nonce NONCE`: one more value for the nonce source that the link asks at later handshake restarts (a queue; asking an empty
  queue fails the case).
- `rx BYTES`: bytes arrive: one transport unit when boundaries=1, any chunk of the stream when boundaries=0.
- `tx BYTES`: ask for bytes to send once; exactly these bytes must come back (one unit; with boundaries=0 one frame with its
  delimiter). `tx -`: ask once; nothing may come back. A packet that is pending but never asked for is not checked.
- `publish ch=N id=N ack=0|1 payload=BYTES -> RESULT`
- `call ch=N id=N deadline=MS payload=BYTES -> OK call=N` or `-> RESULT`
- `cancel call=N -> RESULT`, `reply call=N status=N payload=BYTES -> RESULT`, `ping -> RESULT`, `close reason=N -> RESULT`
- `on_message -> RESULT`: what the message handler returns from now on [OK].
- `on_request -> RESULT`: what the request handler returns from now on [OK]. `on_request reply status=N payload=BYTES -> RESULT`:
  the handler first calls reply for that call (it must be accepted), then returns RESULT.

RESULT is one of OK, WOULD_BLOCK, NOT_OPEN, TOO_LARGE, UNKNOWN_ID, NO_CODEC, INVALID_ARGUMENT, NOT_FOUND, BUSY, NO_HANDLER,
UNSUPPORTED (the local results of 6.7, 7.3 and 7.4).

### Steps that check

Callbacks are recorded in the order they happen, also those of the handlers that return a refusal. Each `got` line takes the
oldest recorded callback and must match it in every key written. Before the next doing step (`tx` included) and before `end`,
the record must be empty.

- `got message ch=N id=N ack=0|1 payload=BYTES`
- `got request ch=N id=N call=N deadline=MS payload=BYTES`
- `got result call=N status=N payload=BYTES` (call=0: an acknowledged publish or a ping; status: google.rpc.Code number)
- `got event NAME [arg=VALUE]`. NAME: OPEN (arg: the agreed id count), ESTABLISHED_NOT_OPEN (arg: the status name, e.g.
  MALFORMED), INCOMPATIBLE_VERSION, SESSION_LOST (arg: cause name of 8.7), NAMES_DIFFER, SCHEMAS_DIFFER, NO_COMMON_CODEC,
  CAN_SEND, CALL_CANCELLED (arg: call id), CALL_EXPIRED (arg: call id). The key of the argument is literally `arg`.
- `state CLOSED|HELLO|ESTABLISHED|OPEN`
- `count NAME=N ...`: the local counter NAME (a drop reason of 3.6, a refused status with the prefix REFUSED_, or
  HANDLER_BAD_RESULT) has exactly this value. Counters start at 0 in every case.
- `deadline MS` or `deadline -`: the next time the link needs "time is now" (absolute), or none. Used only where a single
  timer of 6.5 runs (the HELLO repeat in state HELLO).

### Function cases (no link, for the frame layer)

A function case is a `case` block with its `ref` and one line:

- `crc prefix=BYTES packet=BYTES -> CRC` (CRC-32/ISO-HDLC over prefix then packet, as 8 hex digits, the u32 value)
- `cobs_encode BYTES -> BYTES` (without the delimiter)
- `cobs_decode BYTES -> BYTES` or `-> ERROR`

## 3. How a harness runs a link case

1. Build the link from the `link` lines; no transport is up (state CLOSED), the clock is 0, the nonce queue and the handler
   results (OK) are the defaults. Ignored events are not recorded.
2. Run the steps in order (`run NAME` is replaced by the steps of the macro). Every call that enters the core (`rx`, `tx`, a
   call of the application, `now`) first runs the timers that are due (spec 1).
3. `tx`: ask the core for one packet; with a CRC binding it is the packet plus the trailer, with a stream binding the COBS
   frame plus the `00`. Compare all bytes. `tx -`: nothing may come back.
4. `got`: pop the oldest recorded callback and compare the keys written. The record must be empty before the next doing step.
5. `count`, `state`, `deadline` read the core; they never change it.

## 4. Conventions of the files

- The link under test is A (nonce 0x11223344, max_message 1024, frag_window 8) or B (nonce 0xA1B2C3D4, max_message 256,
  frag_window 4), as in X3; the peer is the other one. Both are RELIABLE unless `reliable=0` is given.
- Default table: n = 3, digests 00000000,09E263A3,38EFEE64,14BBBE7F (generator.md 5.3, checked by hashlib in the tool),
  schema BCA9AFE5, codec 1. X4 and X6 use a table of 4 entries; d(4) = CAFE0004 is invented (the spec gives none; digests are
  opaque and both sides use the same).
- Macros of the handshake (steps of X3): `hello_K` (up and the first HELLO, state HELLO), `estab_K` (ESTABLISHED, own SETUP
  taken), `ready_K` (the peer's SETUP processed and acknowledged), `open_K` (OPEN). `K` names the link configuration the macro
  is for; a macro must only be used in a case whose `link` lines are that configuration (its HELLO bytes contain them).
  `open_b_second` is the side that answers first (B in X3).
- Stream (serial) cases never ask for `tx` after `up`: see the open points. They reach ESTABLISHED by `rx` alone, or stay in CLOSED.
- Payload bytes of the large transfers are `i mod 256`; the packets are cut by the rule of 6.1 (fill every packet but the last).

## 5. Regenerating and checking

```
python3 -I vectors/tools/gen_all.py            # rewrites every vector file
python3 -I vectors/tools/gen_all.py --check    # exit 1 if a checked-in file differs
tools/check_vectors.sh [FILE...]               # syntax of the .linkvec files against this format
bazelisk test //tools:check_vectors_test       # the same under Bazel
```

`gen_all.py` first runs `lk_selfcheck`: the helpers must reproduce, byte for byte, the examples of section 16, the CRC values of
4.3 and 15, the COBS table of 4.4 and the digests of generator.md 5.3. A difference stops the run: it is a finding, not
something to adjust. To add a vector file: write `gen_NAME.py` with `build()` returning the text, and add one line to
`GENERATORS` in `gen_all.py`. Python 3.9 or later, standard library only; every file is at most 200 lines.

### Helpers (in `vectors/tools/`, import them by module name)

| Module | Contents |
|---|---|
| `lk_wire` | `hx`, `unhx`, `varint`, `u16`, `u32`, `crc32`, `crc_with_prefix(prefix, packet)`, `cobs_encode`, `cobs_decode` (raises ValueError) |
| `lk_pkt` | `data`, `frag`, `split(ch, kind, seq, header, payload, size, ack)` (6.1), `ack_final`, `ack_progress`, `hello`, `h_publish`, `h_request`, `h_reply`, `h_cancel`, `tlv`, `setup_payload`, `trailer(sender, receiver, packet)`, `frame`; constants for statuses, kinds and opcodes |
| `lk_pair` | `Pair(key, role, peer, **link keys)`: the link under test and its peer; `.link()` lines, `.tx(pkt)` / `.rx(pkt)` steps with CRC and framing applied, `.hello_me`, `.hello_pr`, `.setup_packets`, `.size()`, `.hs(state, second)` handshake steps |
| `lk_out` | `Vec(title)` with `.run(pair, state)`, `.case(name, ref, pair, steps)`, `.fn(name, ref, line)`, `.text()`; step builders `count`, `got_msg`, `got_res`, `publish`, `call` |
| `gen_bad_lib` | `A` (default link), `Raw`, `pub`, `drop(...)`, `probe_ack`, `probe_be`, `probe_ping` |

## 6. Where this package departs from format.md or fills a silence

- **Width.** A byte string of 32 bytes or more can make a line longer than 120 columns (the 254 and 255 byte COBS rows of 4.4,
  the 1024-byte transfers of X6, the 40-byte publish of X4). The files allow this for such lines and for nothing else
  (`check_vectors.sh` enforces it); the format has no continuation line. 34 lines are affected.
- **Function cases** sit in `case` ... `end` blocks; the format did not say.
- **`got event ... arg=VALUE`**: the key is literally `arg`.
- **Hand-written digests.** `digests` lists every d(k); the format cannot say "one constant digest for the whole table" (9.3).
- **`link` wrapping.** `link` lines are repeated to stay inside 120 columns.

## 7. Open points of the specification that the vectors leave out

These are things the spec does not decide, so no case checks them. Each is listed with its place in spec.md.

- 4.4 line 164: "A sender MUST send one 00 after the transport is up" does not say whether that `00` is a unit of its own or a prefix
  of the first frame. A `tx` on a stream link right after `up` therefore cannot be written; stream vectors only receive.
- 3.5 line 114 (step 2): a control byte with both a wrong format and a wrong type: which counter.
- 4.4 line 168: `cobs_decode` of the empty input (the decoder "repeats to the end").
- 4.4 line 170: whether the overflow flag is set by the byte that fills the buffer or by the one after it (the vectors take the
  Fmax byte frame as legal, because Fmax is the longest legal frame).
- 3.4 line 95 and 3.5 line 116: a HELLO longer than own max_packet ("18 or more bytes is accepted" against the OVERSIZE step 4).
- 8.7 line 551: names of the SESSION_LOST causes for "CLOSE received" and "peer restart" (only RETRIES, SETUP_TIMEOUT,
  LOCAL_CLOSE, TRANSPORT_DOWN are written in capitals); the cases ignore SESSION_LOST.
- 8.7 line 553 and 8.1 line 470 ("codec per direction"): NO_COMMON_CODEC: how many events, which argument; the case ignores it.
- 3.6 line 123 and 13 lines 687 and 692: the spec names fewer counters than the 35 it sizes; RETRANSMITS of this format is not in the spec, so no vector checks it.
  The refused statuses are checked for acknowledged messages too (3.6 says "whether or not an ACK is sent").
- 5.4 line 270 and 7.3 line 413: a handler result that Link cannot use, outside the case "reply accepted, then a result other than OK".
- 9.3 lines 567 and 576: digests are "opaque u32 numbers", but the table of X4 and X6 needs d(4), which no example gives (section 6 above).
