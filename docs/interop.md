# Link interop test: the linkpeer 1 protocol

Two Link runtimes (one in C, one in Kotlin, one in Go, or any mix) run in two processes. An orchestrator owns the clock, the bad link and the
traffic; each peer holds one link and does only what a command line tells it. Everything is text on the peer's stdin and stdout, so a
peer can be written from this page alone. There are two profiles: lockstep (sections 1 to 5: the orchestrator owns the clock) and real time over
UDP (section 6: each peer owns its socket and clock). The C side is link/tests/interop in the runtime-cpp repository, the Kotlin side link/tests/interop in runtime-kotlin, the Go side link/internal/peer and link/cmd/linkpeer in runtime-go (section 9; api.md sections 2 and 7 give the
API a peer wraps; spec.md section 7.6 gives the checks; section 8 adds streaming calls).

<p align="center">
  <img src="assets/interop-peers.svg" alt="The orchestrator sends each peer commands on stdin and reads answers and units on stdout; it carries each peer's units to the other through a bad link and checks the results." width="900">
</p>

## 1. Lines

- ASCII, one command per line ending in LF. One CR directly before the LF is dropped; any other CR is part of its word. Words are separated by exactly one space: a double space or a space
  at either end of the line makes an empty word, which is err. stderr is free text and is never parsed.
- Numbers are unsigned decimal: digits only, leading zeros allowed, no '+'. T is at most 2^63-1, SEED at most 2^64-1, every other number at most 2^32-1; a larger one is err. A value in range that
  the link refuses (a channel 4294967295, say) is not err but an rc. A signed number (rc, ARG) has an optional '-'.
- HEX is lowercase hex of the bytes (uppercase is accepted); no bytes is written as the single character '-'.
- T is the virtual time in milliseconds. The peer passes it as now_ms and never reads a clock: it is deterministic (lockstep profile; section 6 has real time).
- The peer prints the banner line "linkpeer 1" when it starts, before reading anything. Then it answers each command with one answer.

## 2. Commands

    init ROLE UNIT FLAGS CHANNELS MAX_MESSAGE RX_SLOTS TX_SLOTS MAX_CALLS IDS SEED [STREAM_WINDOW]    (ROLE is A or B; the last word is section 8.1)
    up T | down T | close T | restart T | tick T | poll T | deadline | counters | quit
    set_mtu T N                          rx T HEX
    publish T CHANNEL ID ack|be TAG HEX  call T CHANNEL ID DEADLINE_MS TAG HEX
    cancel T TAG                         reply T CALL STATUS HEX         ping T TAG

| command | effect (C function; a Kotlin peer calls its equivalent) |
|---|---|
| init | builds a link in CLOSED, config below; calling it again builds a fresh one (the nonce count starts at 0); a refused one is described below; a peer started with a key makes the link a required side (section 10.3) |
| up, down | transport_up with the next nonce (also when the link is not CLOSED and the core ignores it); transport_down |
| close | tpp_link_close, reason 0 (open results end UNAVAILABLE, no LOST event) |
| restart | a reboot: transport_down (its results and LOST are reported), discard the link, build a new one with the config of the last init, up. rc is that of the up |
| set_mtu | tpp_link_set_mtu; rx: tpp_link_receive of one unit; tick: tpp_link_tick |
| poll | tpp_link_poll_send once: answers one unit or none (call it again until none); a negative result is answered none, and its code in rc |
| deadline | tpp_link_next_deadline: the answer is a time or none |
| publish | tpp_link_publish, acknowledged (ack) or best effort (be). TAG names the result of an ack publish |
| call | tpp_link_call with a deadline of DEADLINE_MS; TAG names the result. cancel: tpp_link_cancel of the call that TAG started; any other TAG (unknown, finished, of a publish or ping): rc -10, ok |
| reply | tpp_link_reply of the served call CALL with STATUS and the bytes. ping: tpp_link_ping, TAG names the result |
| counters | the counters of the current link object; quit: answers, then the peer exits with code 0 |

The orchestrator sends, for example, "init A 40 1 4 200 2 3 4 256 17" (unit 40, boundaries, 4 channels, max_message 200, 2 rx and 3 tx slots, 4 calls,
256 ids, seed 17). Config built by init: transport_flags FLAGS (bit 0, 1 BOUNDARIES, is required: datagram bindings only; 2 is INTEGRITY, 4 ORDERED, 8 RELIABLE; a FLAGS without bit 0 or
with a bit above 3 is err), mtu UNIT, max_packet UNIT-4 when the CRC trailer is present and UNIT when it is absent (spec.md section 4.2: the trailer is present unless FLAGS has both
INTEGRITY and ORDERED), channels CHANNELS (the orchestrator uses 4: channels 1..3 carry traffic), max_message, rx_slots, tx_slots, max_calls, names_count IDS, names_digest 0x50A4C0DE
(one value for the whole table: a peer whose API takes the prefix digests d(0)..d(n), n = IDS, passes 0 for d(0)..d(n-1) and 0x50A4C0DE for d(n); both sides have the same n in this test),
schema_digest 0x5EED, one codec (raw, 0), no frag_window or timer settings (all defaults), callbacks as in section 4. The nonce callback and up use the same series: nonce
number k (k = 1, 2, ...) of a peer is the low 32 bits of splitmix64(SEED xor (ROLE_INDEX << 40) xor k), or 1 if that is 0. ROLE_INDEX is 0 for A,
1 for B, and splitmix64(x) takes x += 0x9E3779B97F4A7C15, z = (x ^ x>>30) * 0xBF58476D1CE4E5B9, z = (z ^ z>>27) * 0x94D049BB133111EB, z ^ z>>31.
Any other non-zero series works; this one makes a C peer and a Kotlin peer repeat each other. k counts the nonces taken since the last init: one per up command (always, whatever the state of
the link) and one per restart. An init that the runtime refuses (for example a UNIT it cannot use) is not malformed: it prints "rc -2" and ok, no event, and changes nothing (the link, its
open results and tags stay, the nonce count is not reset); before the first good init every other command but quit is still "err not initialised".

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
| event NAME ARG | on_event: NAME is OPEN, LOST, CAN_SEND, NAMES_DIFFER, SCHEMAS_DIFFER, INCOMPATIBLE, NO_CODEC, NOT_OPEN, CALL_CANCELLED, CALL_EXPIRED, REQUEST_END, STREAM_FAILED, SECURITY_REFUSED or SECURITY_DIFFERS (codes 1..14; REQUEST_END and STREAM_FAILED are in section 8.3, the last two in section 10.4); ARG is the signed number |
| unit HEX / none | answer of poll: the next unit, or none (none also when poll_send fails: the rc line then holds its negative code) |
| deadline MS / none | answer of deadline |
| counters V1 .. V10 | packets_in packets_out retransmits sessions_opened sessions_lost would_block calls_expired handler_bad_result refused_busy drop_no_slot |

A malformed command (empty line, unknown name, wrong number of words, an empty word, a number above its maximum, a number or HEX or word that does not parse, an init whose FLAGS lack bit 0
or have a bit above 3, any command but init and quit before init) is answered by the single line "err REASON" (REASON free text, for example "err bad hex 'zz'" or "err unknown
command 'bogus'"), with no rc, no ok, no event, and no change of state. The peer stays alive. For the orchestrator an err line is a failure. A runtime that throws, or fails in a way that is
not a result code, is answered the same: the whole answer is one "err REASON" (the events of that command are dropped) and the peer stays alive.
A command the link refuses is not malformed: it gets "rc -6" (for example NOT_OPEN) and ok.

## 4. What the orchestrator does (link/tests/interop of runtime-cpp)

1. Starts the two command lines (--a, --b) with posix_spawn, reads the banners, sends init and up (T = 1000) to both.
2. Runs the traffic of link/tests/soak of runtime-cpp (seeded schedule: bursts, 40 per cent acknowledged publishes, 30 best effort, 30 calls, 1..200 bytes, three channels, ids 32 + counter mod 256, first payload
   byte = counter / 256, a body fixed by the seed so that every byte is checked).
3. Each peer's units go through the bad link of the soak (profile mild, harsh or reorder-heavy: drop, repeat, reorder, delay, corrupt, drawn from the seed) and come out as rx commands to the
   other peer. At each instant it repeats until nothing moves: start due messages, tick a peer whose deadline is due, poll until none, ask deadline. Then it jumps to the earliest of: peer
   deadlines, the bad links, the next item, the next restart.
4. A call arrives as a request event; it answers with reply (status 0, a reply body fixed by the seed) at once, or on the next step after rc -1.
5. With --restarts 1 it sends restart to either peer at times drawn from the seed (every 1.5 to 6 s of virtual time).
6. Checks with the soak ledger: an acknowledged publish or call reported OK was delivered exactly once; any other, at most once; deliveries in order per channel and direction inside one
   session (a session = the span between two OPEN events of the receiver); best effort may repeat only after 16 newer ones; every payload intact; a call whose reply arrived ran its handler
   exactly once; every started acknowledged message and call got its result (done or result line) before the virtual-time bound. A rebooted peer's open results end UNAVAILABLE.
7. Prints the soak's table row per seed; on failure prints "FAIL seed S profile P messages M mtu U: reason" and "replay (lockstep ...): COMMAND".

Tags: the orchestrator uses TAG = stream * 65536 + counter (the stream is the sender direction, channel and kind); a peer treats it as opaque. The orchestrator never uses a tag again
while its result is open, and a peer need not check.

## 5. Running it

    bazel run //link/tests/interop:interop -- --a CMD --b CMD --seeds N --first-seed S --messages M --profile mild|harsh|reorder-heavy|all
        --mtu N --restarts 0|1 --trace FILE --until K [--udp [--rate N] [--bound MS] [--window N]]

CMD is a command line split at white space (no quoting), default: the C peer next to the orchestrator. --mtu is the unit size with the CRC
trailer (24 = 20-byte packets, the smallest; default by seed: 24, 40, 64 or 128). --trace writes every line sent to (>) and received from (<)
each peer with the virtual time: "T A > poll 1000", "T A < unit 00..". --until K starts only the first K items of the schedule (the same schedule and
restarts, cut short) to shrink a failure. The exit code is 0 for all checks passed, 1 for a failed check, 2 for a bad command line.

With --udp the run is in real time (section 6: the options --rate, --bound and --window, --profile none, the default profile mild). Without it the run is deterministic: the
same seed, options and peers give the same trace byte for byte, and a failure of either mode is replayed with the printed lockstep command.
Tests (C against C): lockstep_{mild,harsh,mtu24}_test (3 seeds of 2000 messages, restarts); fault_*_test (a peer started with --fault dup-delivery reports its third delivery twice,
--fault drop-done never reports its first done line: the orchestrator must fail); peer_grammar_test. With --udp (tagged local: they use the loopback interface): udp_test (500 messages),
udp_restart_test, udp_mtu24_test, udp_fault_dup_delivery_test, udp_fault_drop_done_test (the run must fail) and peer_rt_grammar_test (the grammar of 6.2 and 6.3).

## 6. Real-time mode over UDP: "linkpeer 1, real-time profile"

Sections 1 to 5 are the lockstep profile: the orchestrator owns the clock and moves every unit. This section is the real-time profile: each peer
owns a real UDP socket, a real monotonic clock and its own send loop; the orchestrator owns the traffic and the checks. A peer in any language can take part, because it does no more than execute
commands and print what happens. In short: it starts as `CMD --udp LOCAL_PORT PEER_PORT [--bad PROFILE]` (6.1), reads the commands of 6.2, brings its transport up by itself after init, and prints
event lines (6.3) whole and flushed as they happen. A restart is the orchestrator killing the process (SIGKILL) and starting the same command line again with a new SEED word in init.

### 6.1 Starting a peer

`CMD --udp LOCAL_PORT PEER_PORT` is the whole command line (the orchestrator adds the words to the command of --a or --b). The peer binds a
non-blocking UDP socket to 127.0.0.1:LOCAL_PORT and sends every unit to 127.0.0.1:PEER_PORT (a datagram from any other address is dropped).
It prints the banner first and may read stdin only after that. The command line is exactly `--udp LOCAL_PORT PEER_PORT` (decimal, each 1..65535), optionally followed by `--bad PROFILE`. No argument at all is the lockstep profile (for a peer that has both); anything else (`--bad` alone or first, port 0 or above 65535, a word missing or extra, an unknown profile, `--udp` twice) prints a usage line on stderr, no banner, and exits 2. The C peer also takes the test option `--fault F` before `--udp`; it is not part of the profile.

`--bad mild|harsh|reorder-heavy` is optional: the C peer spoils the units it sends with the bad link of the soak (profile as in section 4, a
seed drawn from SEED and ROLE), because loopback UDP loses nothing. The orchestrator adds it unless it was run with `--profile none`. A peer that
does not implement it must exit with 2 when it gets it, and be run with `--profile none` (a plain socket). When --a and --b are different programs the orchestrator still adds the same words to
both (`--udp LOCAL PEER`, the two ports swapped, and `--bad PROFILE` unless --profile none): each program must accept them.

### 6.2 Commands

    init ROLE UNIT FLAGS CHANNELS MAX_MESSAGE RX_SLOTS TX_SLOTS MAX_CALLS IDS SEED    (no T word, as in section 2; FLAGS is 1)
    publish T CHANNEL ID ack|be TAG HEX        call T CHANNEL ID DEADLINE_MS TAG HEX
    cancel T TAG        reply T CALL STATUS HEX        ping T TAG        close T        counters        quit

T is a number that the peer parses and ignores (the orchestrator writes 0); the peer passes its own clock to the link. The words and their syntax are those of sections 1 and 2; a malformed line
(a command of the lockstep profile too) is answered by one line `err REASON` and changes nothing. UNIT is the datagram size: the socket sends and accepts datagrams of at most UNIT bytes (a longer one
is dropped by the peer, never cut or handed up: wrap a transport that hands it up whole). A command other than init and quit before a successful init is answered by `err not initialised`. An init that fails (the runtime refuses it, or no socket) is answered by
`err REASON` and leaves the peer as it was; a second init after a good one is `err already initialised`, after a close too (a restart is a kill).

| command | what the peer does |
|---|---|
| init | builds the link as in section 2, opens the socket, calls transport_up with the next nonce, starts the loop of 6.4. FLAGS other than 1 is `err REASON` and no link (a UDP socket has boundaries and nothing else). The peer accepts every channel 1..CHANNELS-1 and every id 32..31+IDS (the orchestrator sends 1..3 and 32..287) |
| publish, call, ping | calls publish, call or ping of the link; if the link answers WOULD_BLOCK or NOT_OPEN the peer keeps the command and tries again |
| cancel | cancels the call that TAG started; the call ends with `result TAG 1 -` (CANCELLED). If it is still waiting to be taken, the cancel waits too (or the peer ends the call at once with the same line and never sends it: both allowed). A cancel that names no open call (unknown tag, a publish, a ping, a call that ended) does nothing and prints nothing |
| reply | answers the served call; STATUS is 0..16 (the orchestrator sends only 0; a larger one is outside the profile); a reply the link refuses for good (the call expired or the session ended) is dropped without a line |
| close | tpp_link_close with reason 0; the open results end UNAVAILABLE as in section 2. There is no up here: the link stays closed for good. What waits, and every later publish, call or ping, ends at once: acknowledged publish and ping `done TAG 14`, call `result TAG 14 -`, best-effort publish `refused TAG -6` (the one refusal that is NOT_OPEN). The orchestrator sends no close |
| counters | prints `counters V1 .. V10` (section 3) |
| quit | prints `counters ...` and then `bye`, and exits with code 0 (the end of stdin does the same); before init the counters line is ten zeros |

### 6.3 Lines the peer prints

Each line is written whole and flushed when it happens (the orchestrator kills the process at any time and reads what was written). The lines of section 3 (`message`, `request`, `done`,
`result`, `event`) keep their words; handlers return OK and reply to nothing. In this profile they have no time in front: the orchestrator stamps each line with the time at which it read it. New lines:

| line | meaning |
|---|---|
| sent TAG | a best-effort publish was taken by the link (it has no other ending line) |
| refused TAG RC | the link refused the publish, call or ping with RC (-2 .. -13 of api.md section 2) and it is over; not WOULD_BLOCK, not NOT_OPEN (but see close in 6.2) |
| err REASON | a malformed command, or an init that failed (nothing changed) |
| counters V1 .. V10, bye | on the counters command; at the end, `counters` and then `bye` |

So every publish, call and ping command ends in exactly one of: **sent**, **done**, **result**, **refused**. WOULD_BLOCK is never shown: the peer keeps the command and tries again when it can
send, first come first served, as a suspending API does. NOT_OPEN (the session is not open yet, or was lost) is treated the same, so that nothing is refused for being early. The order is kept per
channel (a command waits behind the earlier ones of its channel, not behind those of another channel; pings have a queue of their own). The orchestrator treats any refusal as a failure of the
run, except UNSUPPORTED for a call, which it counts as skipped.

Rules for the queue (both ways below are allowed; the ledger decides):

- Behind: until the link has taken the earlier command (the C peer), or until it has ended (the Kotlin peer; it gives up pipelining calls). The ledger needs this: acknowledged publishes and calls of one channel and direction are delivered in command order within a session (best effort is a stream of its own, pings are none), so a later command must never be taken before an earlier one of its channel.
- Again: after every wake of the loop and after CAN_SEND, at the latest every 5 ms; a ping needs only ESTABLISHED or OPEN. DEADLINE_MS of a call counts from the moment the link takes it (C) or from the command (Kotlin: what is left goes to the link, DEADLINE_EXCEEDED 4 when nothing is left); the bound of 6.5 covers both.
- Session lost: a waiting command stays for the next session (the C peer) or ends UNAVAILABLE (the Kotlin peer: `done TAG 14`, `result TAG 14 -`; its best-effort publishes stay). The ledger asks for exactly one ending line per acknowledged publish, call and ping, any status, and `sent` for a best-effort publish (a refusal fails the run), all within the bound.

### 6.4 The loop of a peer

A peer is one loop with one owner of the link (api.md section 2: one link, one owner thread). It waits for the first of: a line on stdin, a datagram
on the socket, the time of the link's next deadline (tpp_link_next_deadline, and the bad link's if there is one). At each wake it (1) reads the
commands that arrived and offers them to the link, (2) gives every datagram to tpp_link_receive, (3) calls tick when the deadline is due, (4) calls
poll_send until it answers none and sends each unit as one datagram (a unit that the socket refuses with EAGAIN is kept and sent first next time), and (5) offers
the waiting commands again, in order. The time passed to the link is milliseconds on the monotonic clock of the process (any origin that is not 0).

For Kotlin with coroutines: one coroutine owns the link and loops on `select { commands.onReceive; datagrams.onReceive; onTimeout(next_deadline - now) }`; reader coroutines feed it unbounded
channels and never call the link; one function writes each whole line plus LF and flushes, called only from the owner coroutine inside the callbacks (the order of the lines is the order of the
callbacks); a `suspend fun publish` that waits for the link is a queue per channel in the owner coroutine, offered again after each wake and after the CAN_SEND event.

The ledger depends on one order of lines: the event OPEN line of a session comes before the first message or request line of that session (it counts sessions by OPEN lines and files each delivery under the last OPEN it read). No other order between lines is checked. A peer whose runtime reports events, messages and requests through different paths (flows, channels, handler coroutines) must restore that order, for example by writing every line from one thread or one queue in the order of the callbacks.

### 6.5 What the orchestrator does

`interop --udp --a CMD --b CMD [--seeds N] [--messages M] [--profile mild|harsh|reorder-heavy|none] [--mtu N] [--restarts 0|1] [--rate N] [--bound MS] [--window N] [--trace FILE]` (--profile defaults to mild).

1. Takes two free ports, starts both peers (any mix of languages), and writes init (`init A UNIT 1 4 200 2 3 4 256 SEED`) to each without waiting for the other; the banner is checked when it arrives.
2. Draws the schedule of the soak (section 4) and writes each item as a publish or call command at its time against the wall clock, stretched or squeezed so that messages come at --rate per
   second (default 500: 10,000 messages are written in about 20 s, with the same bursts). It does not wait for the peer's answers, up to a window: at most --window (default 8) commands per peer
   and channel are without their ending line; the next item of that channel waits in the orchestrator, as one for a peer that is down does. So the peer's queue (WOULD_BLOCK) is short but not
   empty, and a run lasts as long as the link needs to take and finish the messages: minutes for 10,000 messages (one acknowledged message at a time per channel and direction), not 20 s.
3. Answers each `request` line with `reply 0 CALL 0 HEX` (status 0, the body fixed by the seed) at once; feeds the same ledger as the lockstep run, and prints the same table row ("v-time" holds the wall time).
5. `--restarts 1`: the side drawn from the seed is killed with SIGKILL when half the messages have been written, and started again 300 ms later with the
   same command line and a new SEED word (splitmix64(SEED + 1)) in init. What the dead process had open (a command written to it without an ending line) ends
   UNAVAILABLE (14); a best-effort publish without its sent line is forgotten. The other peer is not told. Receiver sessions of the new process are numbered apart.
6. After everything was written and ended, waits 1.5 s (0.3 s with --profile none) for units held by the bad links, writes `quit` to both, reads their `counters` and `bye`, and ends. A peer
   that does not exit within 5 s of quit fails the run. `--mtu N` as in section 5. `--trace FILE` records every line written to (>) and read from (<) each peer: "T A > publish 0 1 32 ack ...",
   "T A < done ...", T being the wall time in ms since the start of the run. `--until K` writes only the first K items.

The checks are those of section 4 item 6, and in addition: every command got its one ending line (sent, done, result or refused) within the wall-clock bound (--bound, default 120 s: a queue
of at most the window behind a harsh link, then a call deadline of up to 30 s); the handler of a call id ran at most once within a session; a peer did not end by itself, print a line outside
the grammar, or print a second ending line for one tag.

### 6.6 Not replayable, and how a failure is replayed

This profile is not replayable byte for byte: it runs on real time, the kernel and the scheduler, so the same seed gives other interleavings and counts. The seed fixes the traffic (which
message, when, how many bytes, which bytes), the bad link's draws and the restart victim. A failure prints `FAIL seed S profile P messages M mtu U: reason` and the command that replays it
in lockstep with the same seed, profile (mild for --profile none), mtu and restarts: that run is deterministic and finds a protocol fault by its seed. A fault that needs real timing may not
reappear there; then read the --trace of the real-time run (it has the arrival time of every line) and shrink it with --until and --messages.

## 7. Checklist for a new peer

Lockstep profile (sections 1 to 5):

1. Print "linkpeer 1" first; read lines until EOF or quit; flush stdout after each answer; never print anything else on stdout.
2. Implement the 17 commands of section 2 and the answers of section 3; map your API's results to the codes of api.md section 2 for rc.
3. Collect every callback of a command into event lines, in order, before the answer line; reply to nothing yourself (handlers return OK).
4. Keep one tag table: tag -> result kind (done for ack publish and ping, result for call) and call id (for cancel); drop it at the result. If your runtime gives the result no user
   pointer, find the tag so: a call by its call id; an acknowledged publish by its channel, first come first served (the oldest open one of that channel); a ping in order (the oldest open ping).
5. restart: down (results end UNAVAILABLE), forget served calls, new link with the same config, up with the next nonce (the count goes on), rc of the up; the unit you had taken is lost.
6. Do not read a clock or draw random numbers except the nonce (the same commands must give the same answers). Try it: "interop --a 'java -jar peer.jar' --b peer --seeds 3 --messages 500
   --profile mild"; start with --restarts 0, then 1, then --mtu 24.

Real-time profile (section 6), in addition to items 1 and 4 (the tag table also tells a best-effort publish, which ends with sent):

8. Accept `--udp LOCAL_PORT PEER_PORT`: bind 127.0.0.1:LOCAL_PORT, send to 127.0.0.1:PEER_PORT, UNIT-byte datagrams; exit 2 for any other command line (6.1).
9. Implement only the commands of 6.2, with the T word parsed and ignored; no rc, no ok; `err REASON` for a bad line. After init bring the transport up yourself with the nonce series
   of section 2 and run your own loop: socket, timer from next_deadline, tick, receive, poll_send. Read the monotonic clock; never pass 0.
10. Print each event line whole, flushed, as its callback runs, plus sent TAG and refused TAG RC: one ending line per publish, call and ping. On WOULD_BLOCK or NOT_OPEN keep the command
   and offer it again (per channel, in order); never block the reader of stdin on the link; drop waiting replies when the session is lost; after close end every command at once (6.2).
11. quit (or the end of stdin): print counters (ten zeros before init) and bye, exit 0. Keep no state between processes: a restart is a kill and a fresh start.
12. Try it: "interop --udp --a 'java -jar peer.jar' --b peer --profile none --seeds 3 --messages 500"; then --restarts 1, then --mtu 24; then --profile mild once your peer implements --bad.

Protected peers (section 10, lockstep profile only):

13. Take `--key HEX64`, `--key-id N` and `--wrong-key`, exit 2 before the banner for a bad option or a build with no crypto provider, make the link required after every init and restart, and print the lines SECURITY_REFUSED, SECURITY_DIFFERS and LOST 7 (section 10.7).

## 8. Streaming calls (lockstep profile)

Streaming calls (spec.md section 7.7, C ABI 1.1) add one optional word to init, four commands, two answer lines and two events to the lockstep profile. They change nothing
else: an init of ten words, as in section 2, builds a link with stream window 0 (no streaming, the HELLO byte 15 of before), and the runs of sections 4 to 6 never send the new
commands. A peer that does not implement them answers "err" to them, which fails a streaming run (8.5) and no other. The real-time profile (section 6) has none of the new commands;
its init accepts the optional word and passes it on. As everywhere in this page, the peer does nothing by itself: it sends no item, consumes nothing and replies to nothing; the
handlers return OK; every step is a command of the orchestrator.

### 8.1 The stream window

    init ROLE UNIT FLAGS CHANNELS MAX_MESSAGE RX_SLOTS TX_SLOTS MAX_CALLS IDS SEED [STREAM_WINDOW]

STREAM_WINDOW is the stream_window W of the link (spec.md section 3.4), a number as in section 1; absent means 0. 0 is no streaming; 1 to 15 sets bits 7-4 of byte 15 of the HELLO,
and the peer registers its item handlers. A W that the runtime refuses (above 15) is not err but "rc -2" and ok, like any refused init (section 2). The other words are unchanged.

### 8.2 Commands

    item T TAG HEX            end T TAG
    ritem T CALL HEX          consume T SIDE REF N        (SIDE is caller or callee)

| command | effect (C function; a Kotlin peer calls its equivalent) |
|---|---|
| item | tpp_link_send_item: an ITEM of the request stream of the call that TAG started with call (the caller's table); HEX is the item. A TAG that names no open call (unknown, finished, of a publish or ping): rc -10, ok, as for cancel |
| end | tpp_link_end: the END of that request stream |
| ritem | tpp_link_send_ritem: an RITEM of the reply stream of the served call CALL (the id of a request line, the callee's table) |
| consume | tpp_link_consume: the application takes N items of the incoming stream. SIDE caller: the RITEMs of the call that TAG started (REF is the TAG; an unknown TAG is rc -10); SIDE callee: the ITEMs of the served call REF (a CALL) |

A call with a stream is started with the call command of section 2 (a request stream has no payload there, as spec.md section 7.7 says: HEX is "-"; the method's shape is the orchestrator's
business, the core does not know it) and ended as any call is: by reply at the callee, or cancel, the deadline or the loss of the session. The rc line is the C result (api.md section 2):
0; -1 WOULD_BLOCK (no credit, the channel's position is held, or no slot: CAN_SEND follows when it is free); -2 INVALID_ARGUMENT (an item after the END, a second END, consume with N 0 or with N
more than the items delivered and not yet consumed); -6 NOT_OPEN; -10 NOT_FOUND (the call is not open at that side); -13 UNSUPPORTED (the stream window of either side is 0: nothing is
sent, locally); -8 TOO_LARGE; -9 NO_CODEC.

### 8.3 Lines

| line | meaning |
|---|---|
| item CALL HEX | on_item ran at the callee of the served call CALL: an ITEM arrived. The handler returns OK and does not consume: the orchestrator does, later |
| ritem TAG HEX | on_ritem ran at the caller of the call that TAG started: an RITEM arrived. The handler returns OK and does not consume. An RITEM of a call that no tag names (it ended already) is answered NO_HANDLER and gets no line |
| event REQUEST_END CALL | on_event, code 11: the END of the request stream of the served call CALL arrived |
| event STREAM_FAILED CALL STATUS | on_event, code 12: an RITEM or a GRANT of the served call CALL ended with a final status other than OK; STATUS is the call status of spec.md section 7.5 (0..16). The call stays open at the callee: the orchestrator decides, normally with reply |

STREAM_FAILED is the one event line with four words ("event NAME ARG ARG2"); the other events keep their three. Like message and request, the lines come in the order the callbacks ran, before the
rc line of the command that caused them.

### 8.4 What the orchestrator does with it

The orchestrator (link/tests/interop of runtime-cpp) has a **World**: two peers (any command line, so C or Kotlin, in any pairing), one seeded bad link per direction (the profiles of section 4, plus a "latency" profile with a delay of 1000 ms and nothing else), and one virtual clock. A command goes to a peer, the clock moves by `tick` and `advance`, the units of one peer go through its link to the other, and every line a peer prints is given to a Hook. There are two users of the World:

- **Scripts** (section 8.5, scenarios): a script is a function that sends commands, waits for lines (`Until`, with a limit in virtual time) and checks them (`Expect`). A command that answers -1 is retried by `Retry` while the clock moves, because a send that waits for a position or for credit is not an error.
- **The long run** (section 8.6): an application hook that starts calls, sends items as credit allows, consumes what arrives and checks every line.

Both runs are lockstep, so a run is replayable from its seed, and `--trace FILE` writes every command, every unit and every line in order. The two runtimes are compared by that trace (section 8.7).

Options (all lockstep only; they cannot be combined with `--udp`):

| option | meaning |
|---|---|
| `--scenario NAME\|all` | run the scenario NAME, or all of them; each one runs with the caller on side A and then on side B |
| `--streams` | the long run of section 8.6 |
| `--items N` | at least N items in each direction per seed (default 10000) |
| `--call-items N` | the mean number of items of one stream of one call (default 1000; 2..100000) |
| `--stream-window A[,B]` | the stream window of the two peers (default 4,4); with one value both get it |
| `--seeds N`, `--first-seed S`, `--profile P`, `--mtu N` | as in section 5 |

### 8.5 The scenarios

Each scenario runs twice (caller on A, caller on B). The "link" is the bad link: none (a link that delivers), or latency (1000 ms each way, so that a message stays in flight for a while).

| scenario | windows | link | what it checks |
|---|---|---|---|
| unary | 4, 4 | none | a call with no stream still works with streaming on |
| request-stream | 4, 4 | none | 5 items and the END at the caller: the callee gets items 1..5 in order, REQUEST_END, the reply ends the call |
| reply-stream | 4, 4 | none | 5 RITEMs: the caller gets them in order, then the reply |
| both-streams | 4, 4 | none | both at once |
| slow-consumer-request | 4, 4 | none | the callee does not consume: the 5th item answers -1 and stays so for 20 s of virtual time; one consume gives no grant yet (the grant is built at ceil(W/2) = 2); the second one gives CAN_SEND; no call is refused BUSY |
| slow-consumer-reply | 4, 4 | none | the same for the RITEMs, the caller being the slow side |
| cancel-caller | 4, 4 | latency | cancel at the caller with an item in flight: the result is CANCELLED, the callee's items are a prefix 1..3 in order, and the call is gone at both sides (item, end, ritem and reply give -10) |
| cancel-callee | 4, 4 | latency | the callee answers CANCELLED (status 1) with an item in flight: the caller's result is CANCELLED, nothing more is accepted |
| deadline | 4, 4 | latency | a deadline of 2000 ms with the callee silent: the result of the caller is DEADLINE_EXCEEDED at the deadline, and the callee ends the served call (event CALL_EXPIRED) |
| window-zero-caller | 0, 4 | none | a peer with window 0 against one with 4: item, end and ritem answer -13 UNSUPPORTED, nothing is sent (the packet counter of the link does not move), and a call without stream still completes |
| window-zero-callee | 4, 0 | none | the same with the zero on the other side |

### 8.6 The long run

`interop --streams` runs, for each seed and profile, rounds of three calls at a time: a request stream with one reply, one request with a reply stream, and both streams. Channels 1..3 carry them, the calls have ids 32..34, and the caller side alternates from one round to the next. The items are generated from a serial number and a length (8 bytes of header, filler after), so a lost, repeated or moved item shows at once. A call has a deadline of 1,500,000 ms of virtual time.

The run fails when:

- an item arrives twice, out of order or with a wrong byte inside its call, or in a call that no peer started;
- a call ends with a status other than OK, DEADLINE_EXCEEDED (4), RESOURCE_EXHAUSTED (8, the peer stayed BUSY) or UNAVAILABLE (14); UNAVAILABLE counts only when a LOST event of a session came before it;
- a call ends OK before all its items were sent, delivered and replied;
- a call is stuck (no result after its deadline and a margin), a round stays open too long, or the rounds run out before N items in each direction;
- a command gives a code that it should not give (WOULD_BLOCK and NOT_OPEN are retried, anything else fails), or a line comes that no open call explains.

The output has one row per seed and profile: the profile, the seed, the windows, the MTU, the items in each direction, the calls and how they ended, the sessions lost and opened, the units of the bad link and how many of them were dropped, repeated, reordered, delayed and corrupted, the virtual time and the wall time. A failing row is followed by a "replay" line to run the same case again.

A call that ends UNAVAILABLE is not a failure but it is not an item count either: the items that arrived before it count, and a call is only complete with OK. On a **harsh** link a long call does not live long, because a session is lost by RETRIES or PEER_RESTART about every 500 messages; so the harsh tests use `--call-items 60`.

### 8.7 The tests, and the Kotlin peer

The tests are in link/tests/interop/BUILD.bazel and stream_tests.bzl of runtime-cpp: for each pairing cc, ck, kc and kk (c = the C peer, k = the Kotlin peer, the first letter is side A; with the Go peer, g, also cg and gc): the scenarios (`stream_scenarios_*_test`), the long runs mild (window 4,4), reorder-heavy (windows 1,15) and harsh (windows 15,2, calls of 60 items), and for the three pairings with a Kotlin peer the equality tests (`stream_equal_*_test`): the same run with the Kotlin peer on one side or both must write the same trace as two C peers, byte for byte. `stream_fault_dup_delivery_test` has the C peers deliver every item twice and expects the run to fail.

The tests of a pairing with a k run `run_cross.sh`. The Kotlin peer is a program of the other repository, so it must be built there before: `cd runtime-kotlin && bazelisk build //link/tests/interop:peer_deploy.jar --repo_env=ANDROID_HOME=...`. The script finds the jar at `TPP_KOTLIN_PEER_JAR`, or at ../runtime-kotlin/bazel-bin/link/tests/interop/peer_deploy.jar next to the repository, and java at `TPP_JAVA`, `JAVA_HOME`, or on the path. When the jar or java is missing the test **fails** and prints the command to build it; only with `TPP_INTEROP_KOTLIN=skip` in the test environment does it print SKIPPED and pass, and that run proves nothing about the Kotlin peer. The test log names both peers in its first line (`peers: A=k B=c (c = C peer ..., k = Kotlin peer ...peer_deploy.jar)`) and the header of the orchestrator prints the two command lines.

The Kotlin side of the peer (runtime-kotlin/link/tests/interop) has the same commands, and its own tests (StreamTest in the peer test suite) run one pair of Kotlin peers through the grammar of this section, with no bad link.

## 9. The peers, and how to build the Go one

| peer | where | built with | profiles |
|---|---|---|---|
| C | link/tests/interop of runtime-cpp | `bazelisk build //link/tests/interop:peer` | lockstep, real time with `--bad`, streaming (section 8) |
| Kotlin | link/tests/interop of runtime-kotlin | `bazelisk build //link/tests/interop:peer_deploy.jar`, run as `java -jar` (section 8.7) | lockstep, real time without `--bad`, streaming |
| Go | link/cmd/linkpeer of runtime-go (the code is link/internal/peer) | `cd link && go build -o linkpeer ./cmd/linkpeer`: one static binary | lockstep, real time without `--bad`, streaming |

The Go peer's lockstep profile drives `core.Core` alone, with the time of each command: no goroutine, no clock. Its real-time profile is one owner goroutine over the same
core and a UDP socket on 127.0.0.1 (a reader goroutine for stdin and one for the socket only pass lines and datagrams on). Like the Kotlin peer it has no bad link of its own: it exits with 2 for
`--bad` (section 6.1), so the orchestrator runs it with `--profile none` in real time; the bad link of a lockstep run is the orchestrator's.

The tests of the C and Go pairings (cg: the C peer is side A and the Go peer side B; gc: the other way) are in link/tests/interop of runtime-cpp (go_tests.bzl and stream_tests.bzl). They run
`run_cross.sh` with a g in the pairing, which finds the binary at `TPP_INTEROP_GO` or at ../runtime-go/link/linkpeer next to that repository. The binary is no input of Bazel: the tests are tagged `external`
and `local`, and `bazelisk test --test_env=TPP_INTEROP_GO=PATH` hands the path over. With `TPP_INTEROP_GO=skip` every such test prints SKIPPED and passes, and counts for nothing. A missing binary
fails the test and the message gives the go build command. A binary older than the newest non-test .go file of the packages it is built from (`cmd/linkpeer`, `internal/peer`, `core`, `wire`, and go.mod,
go.sum) fails it too, naming that file; those files are looked for in the folder named by `TPP_GO_SOURCES`, else in the nearest parent folder of the binary that holds go.mod and cmd/linkpeer.

## 10. Protected peers (lockstep profile)

A peer is a *required* side (spec.md section 10.2) when it is started with a pre-shared key. The protocol does not change: the banner is still "linkpeer 1", the commands and answers of sections 1 to 3 and 8 keep their grammar, and the key is given on the command line of the peer, never by a line. The options and lines below are those of the C peer (link/tests/interop of runtime-cpp, the section "Protected peers" of its README); the Go, Rust and Kotlin peers take them from this section. Today only the C peer has them, and only in the lockstep profile.

### 10.1 Options

| option | meaning |
|---|---|
| `--key HEX64` | The 32-byte pre-shared key: exactly 64 hex digits, uppercase or lowercase, no '-' and no spaces; the first two digits are byte 0. After every `init` and every `restart` the peer makes its new link a required side with this key, before the first `up` (C: `tpp_link_security_enable`; a peer in another language calls its equivalent). The key lookup of the link has one entry: the key of `--key-id`; any other key_id is not found, and the link answers UNKNOWN_ID (status 3) to a SECURE message that names it. |
| `--key-id N` | The key_id of that key and of the peer's own SECURE message when it starts the handshake: decimal digits only, 0..255, default 0. The peer has no other key. Without `--key` it is accepted and does nothing. |
| `--wrong-key` | Flips one bit of the key, for the runs that must be refused: byte 0 is XORed with 01 (so `00` becomes `01`), after all options are read, so the order of the options does not matter. It needs `--key`. |

The options may come in any order, each value is the next argument, and the C peer also takes `--fault F` (section 5) among them. A repeated option: the last one counts (the orchestrator never repeats one). The orchestrator adds nothing to a command line that did not ask for a key, and it gives both peers the same key and key_id except in the runs that must be refused. The test key of the C tests is `000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f` with key_id 7; it protects nothing.

### 10.2 Start, and the exit code 2

The peer reads its command line before it prints anything. The exit code is **2**, with one line of free text on stderr, no banner and nothing on stdout, for each of these: an argument that is not an option of this section (or of section 5 or 6.1); an option without its value; a `--key` value that is not 64 hex digits; a `--key-id` value that is not a decimal number from 0 to 255; `--wrong-key` without `--key`; any of the options with `--udp` (the real-time profile of section 6 does not take them: its command line is exactly that of 6.1); and **`--key` given to a peer whose build has no crypto provider**, which is a build without the security feature of the core, or without the library that does X25519, ChaCha20-Poly1305, SHA-256 and HMAC (the C peer takes it from the host test provider of runtime-cpp, Mbed TLS). A peer that cannot be protected must not start unprotected and must not ignore the option: a peer that ignores `--key` would pass a run it never protected.

A harness that gets exit code 2 and no banner from a command line with `--key` may print SKIPPED for that peer and count the run for nothing; it never counts it as passed. A peer without `--key` starts as before on every build.

### 10.3 init and restart of a protected peer

`init` has the grammar of section 2, and the link it builds is the same plus the protection. If the link cannot be built protected, `init` answers `rc N` (N negative, the code of the failed call: C result of the enable call, for example -13 UNSUPPORTED) and `ok`, with no event, and **no link exists**: unlike a refused plain `init` (section 2), which changes nothing, the link of an earlier `init` is gone too, the nonce count is 0 as after a good `init`, and every command but `init` and `quit` answers `err not initialised` until a good `init`. `restart` does the same: the new link is protected before `up`, a failure answers its `rc` without `up`, and no link remains. A restart loses the keys and the counters with the link: the next session runs a new handshake (spec.md section 10.3). The nonce series of section 2 does not change.

A protected link needs no new command. The handshake runs inside `up`, `rx`, `tick` and `poll`: two SECURE messages and their ACKs, then the SETUP messages sealed. The session is OPEN some round trips later than for a plain peer, so a harness waits for `event OPEN` and never counts steps. The units on the bad link are opaque bytes to the orchestrator, as before (a SEALED unit has control byte 30).

### 10.4 Lines

All three are `event` lines of section 3: three words, printed in the order the callbacks ran, before the `rc` line of the command that ran them.

| line | event | meaning |
|---|---|---|
| `event SECURITY_REFUSED STATUS` | 13 | A handshake was refused, given or received (spec.md sections 8.6 and 10.3). STATUS is the final ACK status of spec.md section 3.3: 2 TOO_LARGE, 3 UNKNOWN_ID, 4 UNSUPPORTED, 7 MALFORMED or 8 AUTH. Once in a session, for the first refusal. The session stays ESTABLISHED and never becomes OPEN (no `event OPEN`, publish, call and ping answer rc -6 NOT_OPEN); setup_timeout (default 10000 ms) still runs, and its end is `event LOST 5` and a new session with a new handshake, which may print the line again |
| `event SECURITY_DIFFERS 0` | 14 | This side is required and the peer's HELLO says SECURE bit 0 (spec.md section 8.2 step 3). Once in a session, at ESTABLISHED, and only a hint (the HELLO is not authenticated). The core gives no argument; the line writes 0 so that it has three words |
| `event LOST 7` | 2, cause 7 | The session was lost with the cause SECURITY: the counter of the sender would reach FFFFFFFF, or the crypto interface failed when a packet was sealed (spec.md sections 3.7, 8.7; `TPP_LINK_LOST_SECURITY` in runtime-cpp). Everything in flight ends UNAVAILABLE (14) as for any other cause. No run provokes it |

A peer that is not protected never prints the first two and never prints LOST 7 (spec.md section 10.2). The orchestrator counts the causes 1 to 5 of LOST and ignores the others (6 MTU, 7 SECURITY). Over a run of several setup timeouts a protected peer prints each of the first two lines once for each session, so a harness expects at least one, never exactly one.

### 10.5 The unit floor

A protected session needs a usable packet size of 41 (spec.md section 4.2): UNIT - 4 when the CRC trailer is present (the FLAGS of section 2 lack INTEGRITY or ORDERED), else UNIT. So **UNIT is at least 45 with the trailer** (at least 41 without it), and the C tests use `--mtu 64`; the default sizes 24 and 40 of the soak are below the floor. Below it `init` is not refused by the C peer: by spec.md section 10.3 each protected peer reports `event SECURITY_REFUSED 2` (TOO_LARGE) at ESTABLISHED and the session never opens. The C harness does not run that case.

### 10.6 What the orchestrator runs

- Two protected peers with the same key and key_id pass every run of sections 4, 5 and 8 that the plain peers pass, with restarts and the three bad-link profiles, at `--mtu` 45 or more (C tests `lockstep_*_sec_test`, `stream_scenarios_sec_test`, `stream_mild_sec_test`). As of 2026-12-28 the interop harness of runtime-cpp also runs protected process pairs for all twelve pairings of the C, Go, Rust and Kotlin peers. Not run: a protected run over UDP. Nothing of this has had an independent review (spec.md section 10). The C provider draws the private keys of each handshake from the operating system, so two runs with the same seed do not give the same trace byte for byte: there is no trace equality test (section 8.7) for protected peers.
- Two scenarios (section 8.5), run by name only (`--scenario sec-wrong-key`; `--scenario all` leaves them out). Both start the peers with stream window 0 and no bad link, let 30000 ms of virtual time pass, and check:

| scenario | peers | checks, for both sides unless said |
|---|---|---|
| `sec-wrong-key` | A with the key, B with `--wrong-key` | no `event OPEN`, no `message` and no `request` line, V4 (sessions_opened) of `counters` is 0; at least one `event SECURITY_REFUSED 8`; no SECURITY_REFUSED with another status |
| `sec-one-side-off` | one side with the key, the other without `--key` (A and B in turn) | the same first check; at least one `event SECURITY_DIFFERS 0`, and not from both sides; every SECURITY_REFUSED line has status 4 (it comes from the protected side when that side started the handshake); the unprotected side prints no line whose event name starts with SECURITY_ |

- A lockstep run (section 5) with a wrong key or one side off must fail the way a failed check does: nothing opens, the run reaches its bound, and the orchestrator exits 1 with a FAIL line and the replay command.

### 10.7 Checklist for a peer in another language

1. Take the three options of 10.1 and the exit code 2 of 10.2 before the banner; refuse `--key` if the build has no crypto provider.
2. After every `init` and `restart`, make the new link required with the key and the key_id; on failure answer the negative `rc` and leave no link (10.3).
3. Map the events 13 and 14 and the LOST cause 7 of your API to the lines of 10.4 (STATUS and the cause as numbers).
4. Check the unit floor (10.5), then try it: `interop --a 'peer --key K --key-id 7' --b 'yourpeer --key K --key-id 7' --seeds 3 --messages 500 --profile mild --mtu 64`, then the two scenarios with `--a` and `--b` as in 10.6, then `--restarts 1`.
