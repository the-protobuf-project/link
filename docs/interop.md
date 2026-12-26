# Link interop test: the linkpeer 1 protocol

Two Link runtimes (one in C, one in Kotlin, or any mix) run in two processes. An orchestrator owns the clock, the bad link and the
traffic; each peer holds one link and does only what a command line tells it. Everything is text on the peer's stdin and stdout, so a
peer can be written from this page alone. There are two profiles: lockstep (sections 1 to 5: the orchestrator owns the clock) and real time over
UDP (section 6: each peer owns its socket and clock). The C side is host/interop in the runtime-cpp repository (api.md sections 2 and 7 give the
API a peer wraps; spec.md section 7.6 gives the checks).

## 1. Lines

- ASCII, one command per line (LF; CR is ignored), words separated by single spaces. stderr is free text and is never parsed.
- Numbers are unsigned decimal (T and SEED: 64 bits, every other number: 32 bits). A signed number (rc, ARG) has an optional '-'.
- HEX is lowercase hex of the bytes (uppercase is accepted); no bytes is written as the single character '-'.
- T is the virtual time in milliseconds. The peer passes it as now_ms and never reads a clock: it is deterministic (lockstep profile; section 6 has real time).
- The peer prints the banner line "linkpeer 1" when it starts, before reading anything. Then it answers each command with one answer.

## 2. Commands

    init ROLE UNIT FLAGS CHANNELS MAX_MESSAGE RX_SLOTS TX_SLOTS MAX_CALLS IDS SEED    (ROLE is A or B)
    up T | down T | close T | restart T | tick T | poll T | deadline | counters | quit
    set_mtu T N                          rx T HEX
    publish T CHANNEL ID ack|be TAG HEX  call T CHANNEL ID DEADLINE_MS TAG HEX
    cancel T TAG                         reply T CALL STATUS HEX         ping T TAG

| command | effect (C function; a Kotlin peer calls its equivalent) |
|---|---|
| init | builds a link in CLOSED, config below; calling it again builds a fresh one (the nonce count starts at 0) |
| up, down | transport_up with the next nonce; transport_down |
| close | tpp_link_close, reason 0 (open results end UNAVAILABLE, no LOST event) |
| restart | a reboot: transport_down (its results and LOST are reported), discard the link, build a new one with the config of the last init, up |
| set_mtu | tpp_link_set_mtu; rx: tpp_link_receive of one unit; tick: tpp_link_tick |
| poll | tpp_link_poll_send once: answers one unit or none (call it again until none) |
| deadline | tpp_link_next_deadline: the answer is a time or none |
| publish | tpp_link_publish, acknowledged (ack) or best effort (be). TAG names the result of an ack publish |
| call | tpp_link_call with a deadline of DEADLINE_MS; TAG names the result. cancel: tpp_link_cancel of the call that TAG started |
| reply | tpp_link_reply of the served call CALL with STATUS and the bytes. ping: tpp_link_ping, TAG names the result |
| counters | the counters of the current link object; quit: answers, then the peer exits with code 0 |

The orchestrator sends, for example, "init A 40 1 4 200 2 3 4 256 17" (unit 40, boundaries, 4 channels, max_message 200, 2 rx and 3 tx slots, 4 calls,
256 ids, seed 17). Config built by init: transport_flags FLAGS (bit 0, BOUNDARIES, is required: datagram bindings only; 2 is INTEGRITY), mtu UNIT, max_packet
UNIT-4 (UNIT when FLAGS has INTEGRITY, because the CRC trailer is then absent), channels CHANNELS (the orchestrator uses 4: channels 1..3
carry traffic), max_message, rx_slots, tx_slots, max_calls, names_count IDS, names_digest 0x50A4C0DE, schema_digest 0x5EED, one codec
(raw, 0), no frag_window or timer settings (all defaults), callbacks as in section 4. The nonce callback and up use the same series: nonce
number k (k = 1, 2, ...) of a peer is the low 32 bits of splitmix64(SEED xor (ROLE_INDEX << 40) xor k), or 1 if that is 0. ROLE_INDEX is 0 for A,
1 for B, and splitmix64(x) takes x += 0x9E3779B97F4A7C15, z = (x ^ x>>30) * 0xBF58476D1CE4E5B9, z = (z ^ z>>27) * 0x94D049BB133111EB, z ^ z>>31.
Any other non-zero series works; this one makes a C peer and a Kotlin peer repeat each other.

## 3. Answers

Every command is answered by lines in this order, the last of them ending the answer:

    EVENT lines, in the order the callbacks ran during the command (none is also fine)
    one answer line, only for poll, deadline and counters
    rc N        N is the result code of the call (0, or -1..-13 as in api.md section 2); 0 where nothing was called
    ok

| line | meaning |
|---|---|
| message CHANNEL ID ACK HEX | on_message ran; ACK is 1 for an acknowledged publish, else 0. The handler returns OK |
| request CALL CHANNEL ID DEADLINE_MS HEX | on_request ran with call id CALL. The handler returns OK and does not reply: the orchestrator does, later |
| done TAG STATUS | the end of an acknowledged publish or a ping (on_result; STATUS 0..16 as in api.md section 6.1) |
| result TAG STATUS HEX | the end of a call; HEX is the response (or the error detail, or '-') |
| event NAME ARG | on_event: NAME is OPEN, LOST, CAN_SEND, NAMES_DIFFER, SCHEMAS_DIFFER, INCOMPATIBLE, NO_CODEC, NOT_OPEN, CALL_CANCELLED or CALL_EXPIRED (codes 1..10); ARG is the signed number |
| unit HEX / none | answer of poll: the next unit, or none |
| deadline MS / none | answer of deadline |
| counters V1 .. V10 | packets_in packets_out retransmits sessions_opened sessions_lost would_block calls_expired handler_bad_result refused_busy drop_no_slot |

A malformed command (empty line, unknown name, wrong number of words, a number or HEX or word that does not parse, any command but
init and quit before init) is answered by the single line "err REASON" (REASON free text, for example "err bad hex 'zz'" or "err unknown
command 'bogus'"), with no rc, no ok, no event, and no change of state. The peer stays alive. For the orchestrator an err line is a failure.
A command the link refuses is not malformed: it gets "rc -6" (for example NOT_OPEN) and ok.

## 4. What the orchestrator does (host/interop)

1. Starts the two command lines (--a, --b) with posix_spawn, reads the banners, sends init and up (T = 1000) to both.
2. Runs the traffic of host/soak (seeded schedule: bursts, 40 per cent acknowledged publishes, 30 best effort, 30 calls, 1..200 bytes,
   three channels, ids 32 + counter mod 256, first payload byte = counter / 256, a body fixed by the seed so that every byte is checked).
3. Each peer's units go through the bad link of the soak (profile mild, harsh or reorder-heavy: drop, repeat, reorder, delay, corrupt, drawn
   from the seed) and come out as rx commands to the other peer. At each instant it repeats until nothing moves: start due messages, tick a peer
   whose deadline is due, poll until none, ask deadline. Then it jumps to the earliest of: peer deadlines, the bad links, the next item, the next restart.
4. A call arrives as a request event; it answers with reply (status 0, a reply body fixed by the seed) at once, or on the next step after rc -1.
5. With --restarts 1 it sends restart to either peer at times drawn from the seed (every 1.5 to 6 s of virtual time).
6. Checks with the soak ledger: an acknowledged publish or call reported OK was delivered exactly once; any other, at most once; deliveries in
   order per channel and direction inside one session (a session = the span between two OPEN events of the receiver); best effort may repeat only
   after 16 newer ones; every payload intact; a call whose reply arrived ran its handler exactly once; every started acknowledged message and call got
   its result (done or result line) before the virtual-time bound. A rebooted peer's open results end UNAVAILABLE (the ledger asks only for a result).
7. Prints the soak's table row per seed; on failure prints "FAIL seed S profile P messages M mtu U: reason" and "replay (lockstep ...): COMMAND".

Tags: the orchestrator uses TAG = stream * 65536 + counter (the stream is the sender direction, channel and kind); a peer treats it as opaque.

## 5. Running it

    bazel run //host/interop:interop -- --a CMD --b CMD --seeds N --first-seed S --messages M --profile mild|harsh|reorder-heavy|all
        --mtu N --restarts 0|1 --trace FILE --until K [--udp [--rate N] [--bound MS] [--window N]]

CMD is a command line split at white space (no quoting), default: the C peer next to the orchestrator. --mtu is the unit size with the CRC
trailer (24 = 20-byte packets, the smallest; default by seed: 24, 40, 64 or 128). --trace writes every line sent to (>) and received from (<)
each peer with the virtual time: "T A > poll 1000", "T A < unit 00..". --until K starts only the first K items of the schedule (the same schedule and
restarts, cut short) to shrink a failure. The exit code is 0 for all checks passed, 1 for a failed check, 2 for a bad command line.

With --udp the run is in real time (section 6: the options --rate, --bound and --window, --profile none, the default profile mild). Without it the run is deterministic: the
same seed, options and peers give the same trace byte for byte, and a failure of either mode is replayed with the printed lockstep command.
Tests: lockstep_{mild,harsh,mtu24}_test (C against C, 3 seeds of 2000 messages, restarts), fault_*_test
(a peer started with --fault dup-delivery reports its third delivery twice; --fault drop-done never reports its first done line; the
orchestrator must fail), peer_grammar_test; the real-time tests are in 6.7.

## 6. Real-time mode over UDP: "linkpeer 1, real-time profile"

Sections 1 to 5 are the lockstep profile: the orchestrator owns the clock and moves every unit. This section is the real-time profile: each peer
owns a real UDP socket, a real monotonic clock and its own send loop; the orchestrator owns the traffic and the checks. A peer in any language
can take part, because it does no more than execute commands and print what happens. In eight lines:

1. Start: `CMD --udp LOCAL_PORT PEER_PORT [--bad PROFILE]` (both ports on 127.0.0.1, one process per peer). It prints `linkpeer 1`, then reads stdin.
2. Commands: init, publish, call, cancel, reply, ping, close, counters, quit (not up, down, restart, set_mtu, rx, tick, poll, deadline). T is present and ignored.
3. init has the words of section 2; the peer then opens its socket and brings its transport up by itself (nonce series of section 2).
4. There is no "rc" and no "ok". Every line the peer prints is an event line, written whole and flushed at the moment it happens.
5. Event lines: message, request, done, result, event (section 3), `sent TAG`, `refused TAG RC`, `err REASON`, and at the end `counters ...` and `bye`.
6. A publish, call or ping ends in exactly one of sent (best effort only), done (ack publish, ping), result (call) or refused; WOULD_BLOCK is never shown.
7. The orchestrator writes the traffic against the wall clock, answers each request with a reply, stamps each line with its arrival time, and checks.
8. A restart is the orchestrator killing the process (SIGKILL) and starting the same command line again with a new SEED word in init.

### 6.1 Starting a peer

`CMD --udp LOCAL_PORT PEER_PORT` is the whole command line (the orchestrator adds the words to the command of --a or --b). The peer binds a
non-blocking UDP socket to 127.0.0.1:LOCAL_PORT and sends every unit to 127.0.0.1:PEER_PORT (a datagram from any other address is dropped).
It prints the banner first and may read stdin only after that. An argument it does not understand: exit code 2.

`--bad mild|harsh|reorder-heavy` is optional: the C peer spoils the units it sends with the bad link of the soak (profile as in section 4, a
seed drawn from SEED and ROLE), because loopback UDP loses nothing. The orchestrator adds it unless it was run with `--profile none`. A peer that
does not implement it must exit with 2 when it gets it, and be run with `--profile none` (a plain socket).

### 6.2 Commands

    init ROLE UNIT FLAGS CHANNELS MAX_MESSAGE RX_SLOTS TX_SLOTS MAX_CALLS IDS SEED    (no T word, as in section 2; FLAGS is 1)
    publish T CHANNEL ID ack|be TAG HEX        call T CHANNEL ID DEADLINE_MS TAG HEX
    cancel T TAG        reply T CALL STATUS HEX        ping T TAG        close T        counters        quit

T is a number that the peer parses and ignores (the orchestrator writes 0); the peer passes its own clock to the link. The words and their
syntax are those of sections 1 and 2; a malformed line (including a command of the lockstep profile) is answered by one line `err REASON` and
changes nothing. UNIT is the datagram size: the socket sends and accepts datagrams of at most UNIT bytes (a longer one is dropped, never cut).
A command other than init and quit before a successful init is answered by `err not initialised`.

| command | what the peer does |
|---|---|
| init | builds the link as in section 2, opens the socket, calls transport_up with the next nonce, starts the loop of 6.4 |
| publish, call, ping | calls publish, call or ping of the link; if the link answers WOULD_BLOCK or NOT_OPEN the peer keeps the command and tries again |
| cancel | cancels the call that TAG started; the call ends with its own result line. If the call is still waiting to be taken, the cancel waits too |
| reply | answers the served call; a reply the link refuses for good (the call expired or the session ended) is dropped without a line |
| close | tpp_link_close with reason 0; the open results end UNAVAILABLE as in section 2 |
| counters | prints `counters V1 .. V10` (section 3) |
| quit | prints `counters ...` and then `bye`, and exits with code 0 (the end of stdin does the same) |

### 6.3 Lines the peer prints

Each line is written whole and flushed when it happens (the orchestrator kills the process at any time and reads what was written). The
lines of section 3 keep their words: `message CHANNEL ID ACK HEX`, `request CALL CHANNEL ID DEADLINE_MS HEX`, `done TAG STATUS`,
`result TAG STATUS HEX`, `event NAME ARG`; handlers return OK and reply to nothing. In this profile they have no time in front: the orchestrator
stamps each line with the time at which it read it. New lines:

| line | meaning |
|---|---|
| sent TAG | a best-effort publish was taken by the link (it has no other ending line) |
| refused TAG RC | the link refused the publish, call or ping with RC (-2 .. -13 of api.md section 2) and it is over; not WOULD_BLOCK, not NOT_OPEN |
| err REASON | a malformed command, or an init that failed |
| counters V1 .. V10, bye | on the counters command; at the end, `counters` and then `bye` |

So every publish, call and ping command ends in exactly one of: **sent**, **done**, **result**, **refused**. WOULD_BLOCK is never shown: the peer
keeps the command and tries again when it can send, first come first served, as a suspending API does. NOT_OPEN (the session is not open yet,
or was lost) is treated the same, so that nothing is refused for being early. The order is kept per channel (a command waits behind the earlier
ones of its channel, not behind those of another channel; pings have a queue of their own). The orchestrator treats any refusal as a failure of
the run, except UNSUPPORTED for a call, which it counts as skipped.

### 6.4 The loop of a peer

A peer is one loop with one owner of the link (api.md section 2: one link, one owner thread). It waits for the first of: a line on stdin, a datagram
on the socket, the time of the link's next deadline (tpp_link_next_deadline, and the bad link's if there is one). At each wake it (1) reads the
commands that arrived and offers them to the link, (2) gives every datagram to tpp_link_receive, (3) calls tick when the deadline is due, (4) calls
poll_send until it answers none and sends each unit as one datagram (a unit that the socket refuses with EAGAIN is kept and sent first next time), and (5) offers
the waiting commands again, in order. The time passed to the link is milliseconds on the monotonic clock of the process (any origin that is not 0).

For Kotlin with coroutines: one coroutine owns the link and loops on `select { commands.onReceive; datagrams.onReceive; onTimeout(next_deadline - now) }`;
a reader coroutine turns each stdin line into a command on an unbounded channel (it never calls the link and never blocks on it); a second reader turns each
datagram into a message on `datagrams`; the lines go through one function that writes the whole line plus LF to stdout and flushes (called only
from the owner coroutine, inside the callbacks, so that the order of the lines is the order of the callbacks). A `suspend fun publish` that waits for
the link is a queue per channel in the owner coroutine, offered again after each wake and after the CAN_SEND event; the command line is parsed with
the rules of section 1, and a command can be handled as soon as its line is complete.

### 6.5 What the orchestrator does

`interop --udp --a CMD --b CMD [--seeds N] [--messages M] [--profile mild|harsh|reorder-heavy|none] [--mtu N] [--restarts 0|1] [--rate N] [--bound MS] [--window N] [--trace FILE]`
(--profile defaults to mild here: a real-time run takes as long as the link needs, see below).

1. Takes two free ports, starts both peers (any mix of languages), and writes init (`init A UNIT 1 4 200 2 3 4 256 SEED`) to each without waiting for
   the other; the banner is checked when it arrives.
2. Draws the schedule of the soak (section 4) and writes each item as a publish or call command at its time against the wall clock. The schedule is stretched or squeezed in time
   so that messages come at --rate per second (default 500: 10,000 messages are written in about 20 s, with the same bursts). It does not wait for the peer's answers, up to
   a window: at most --window (default 8) commands per peer and channel are without their ending line; the next item of that channel waits in the orchestrator, as one for a peer
   that is down does. So the peer's queue (WOULD_BLOCK) is short but not empty, every ending line has a meaningful bound, and a run lasts as long as the link needs to
   take and finish the messages: minutes for 10,000 messages (the link takes one acknowledged message at a time per channel and direction), not the 20 s of the schedule.
3. Answers each `request` line with `reply 0 CALL 0 HEX` (status 0, the body fixed by the seed) at once.
4. Feeds the same ledger as the lockstep run, line by line, and prints the same table row (its "v-time" column holds the wall time).
5. `--restarts 1`: the side drawn from the seed is killed with SIGKILL when half the messages have been written, and started again 300 ms later with the
   same command line and a new SEED word (splitmix64(SEED + 1)) in init. What the dead process had open (a command written to it without an ending line) ends
   UNAVAILABLE (14); a best-effort publish without its sent line is forgotten. The other peer is not told. Receiver sessions of the new process are numbered apart.
6. After everything was written and ended, waits 1.5 s (0.3 s with --profile none) for units held by the bad links, writes `quit` to both, reads their
   `counters` and `bye`, and ends. A peer that does not exit within 5 s of quit fails the run.
7. `--mtu N` as in section 5. `--trace FILE` records every line written to (>) and read from (<) each peer: "T A > publish 0 1 32 ack ...", "T A < done ...", T being
   the wall time in ms since the start of the run. `--until K` writes only the first K items.

The checks are those of section 4 item 6 (exactly once when reported OK, at most once otherwise, order per channel and direction within a session, payloads intact,
a call whose reply arrived ran its handler exactly once), and in addition: every command got its one ending line (sent, done, result or refused) within the
wall-clock bound (--bound, default 120 s: a queue of at most the window behind a harsh link, then a call deadline of up to 30 s); the handler of a call id ran at most once within a session
(a session is the span between two OPEN events of the receiver); a peer did not end by itself, print a line outside the grammar, or print a second ending line for one tag.

### 6.6 Not replayable, and how a failure is replayed

This profile is not replayable byte for byte: it runs on real time, the kernel and the scheduler, so the same seed gives other interleavings, other timings and
other counts in the table. What the seed fixes is the traffic (which message, when, how many bytes, which bytes), the bad link's draws and the restart victim.
A failure prints `FAIL seed S profile P messages M mtu U: reason` and the command that replays it in lockstep with the same seed, profile, mtu and restarts
(for --profile none: profile mild); that run is deterministic, and finds a protocol fault by its seed. A fault that needs real timing may not reappear there; then
read the --trace of the real-time run (it has the arrival time of every line) and shrink it with --until and --messages.

### 6.7 Tests

udp_test (C against C, 500 messages, profile mild), udp_restart_test (`--restarts 1`), udp_mtu24_test (`--mtu 24`), udp_fault_dup_delivery_test and
udp_fault_drop_done_test (a peer that reports a delivery twice, or never reports its first done line: the run must fail), peer_rt_grammar_test (the grammar
of 6.2 and 6.3 as one peer answers it). All are tagged local (they use the loopback interface).

## 7. Checklist for a new peer

Lockstep profile (sections 1 to 5):

1. Print "linkpeer 1" first; read lines until EOF or quit; flush stdout after each answer; never print anything else on stdout.
2. Implement the 17 commands of section 2 and the answers of section 3; map your API's results to the codes of api.md section 2 for rc.
3. Collect every callback of a command into event lines, in order, before the answer line; reply to nothing yourself (handlers return OK).
4. Keep one tag table: tag -> result kind (done for ack publish and ping, result for call) and call id (for cancel); drop it at the result.
5. restart: down (results end UNAVAILABLE), forget served calls, new link with the same config, a new nonce, up; the unit you had taken is lost.
6. Do not read a clock or draw random numbers except the nonce; the same commands must give the same answers.
7. Try it: "interop --a 'java -jar peer.jar' --b peer --seeds 3 --messages 500 --profile mild"; start with --restarts 0, then 1, then --mtu 24.

Real-time profile (section 6), in addition to items 1 and 4 (the tag table also tells a best-effort publish, which ends with sent):

8. Accept `--udp LOCAL_PORT PEER_PORT`: bind 127.0.0.1:LOCAL_PORT, send to 127.0.0.1:PEER_PORT, UNIT-byte datagrams; exit 2 for any option you do not know (`--bad`).
9. Implement init, publish, call, cancel, reply, ping, close, counters, quit with the T word parsed and ignored; no rc, no ok, no answer line; `err REASON` for a bad line.
10. After init, bring the transport up yourself with the nonce series of section 2, and run your own loop: socket, timer from next_deadline, tick, receive, poll_send. Read the monotonic clock; never pass 0.
11. Print each event line whole, flushed, at the moment its callback runs: message, request, done, result, event, plus sent TAG and refused TAG RC. One ending line per publish, call and ping.
12. On WOULD_BLOCK or NOT_OPEN keep the command and offer it again (per channel, in order); never block the reader of stdin on the link; drop waiting replies when the session is lost.
13. quit (or the end of stdin): print counters and bye, exit 0. Keep no state between processes: a restart is a kill and a fresh start.
14. Try it: "interop --udp --a 'java -jar peer.jar' --b peer --profile none --seeds 3 --messages 500"; then --restarts 1, then --mtu 24; then --profile mild once your peer implements --bad.
