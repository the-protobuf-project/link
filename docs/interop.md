# Link interop test: the linkpeer 1 protocol

Two Link runtimes (one in C, one in Kotlin, or any mix) run in two processes. An orchestrator owns the clock, the bad link and the
traffic; each peer holds one link and does only what a command line tells it. Everything is text on the peer's stdin and stdout, so a
peer can be written from this page alone. The C side is host/interop in the runtime-cpp repository (api.md sections 2 and 7 give the
API a peer wraps; spec.md section 7.6 gives the checks).

## 1. Lines

- ASCII, one command per line (LF; CR is ignored), words separated by single spaces. stderr is free text and is never parsed.
- Numbers are unsigned decimal (T and SEED: 64 bits, every other number: 32 bits). A signed number (rc, ARG) has an optional '-'.
- HEX is lowercase hex of the bytes (uppercase is accepted); no bytes is written as the single character '-'.
- T is the virtual time in milliseconds. The peer passes it as now_ms and never reads a clock: it is deterministic.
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
        --mtu N --restarts 0|1 --trace FILE --until K [--udp]

CMD is a command line split at white space (no quoting), default: the C peer next to the orchestrator. --mtu is the unit size with the CRC
trailer (24 = 20-byte packets, the smallest; default by seed: 24, 40, 64 or 128). --trace writes every line sent to (>) and received from (<)
each peer with the virtual time: "T A > poll 1000", "T A < unit 00..". --until K starts only the first K items of the schedule (the same schedule and
restarts, cut short) to shrink a failure. The exit code is 0 for all checks passed, 1 for a failed check, 2 for a bad command line.

The run is deterministic: the same seed, options and peers give the same trace byte for byte. A failure is replayed with the printed command.
Tests: lockstep_{mild,harsh,mtu24}_test (C against C, 3 seeds of 2000 messages, restarts), udp_test (tag local), fault_*_test
(a peer started with --fault dup-delivery reports its third delivery twice; --fault drop-done never reports its first done line; the
orchestrator must fail), peer_grammar_test.

## 6. UDP mode (C peers only)

"interop --udp ..." starts "peer --udp LOCAL_PORT PEER_PORT --role A|B --seed S --messages M --mtu U --profile P" twice on 127.0.0.1 (two free ports).
Each peer runs its own half of the same seeded traffic against the wall clock over a real UDP socket, through the bad link of the profile, and prints
one line per event: "TIME start TAG ack|be|call LEN", message, request, done, result, event (the section 3 lines with the time in front), "finished"
and at the end "counters ...". The orchestrator collects both outputs, waits 1.5 s after both finished, sends "quit", and feeds the lines to the same
ledger. With --restarts 1 it kills one peer (chosen by the seed) when half the messages have started, starts it again 0.3 s later from where it was
(--resume), and counts what the dead process had open as UNAVAILABLE.
This mode is not replayable byte for byte (real time, the kernel, the scheduler). A failure there is replayed in the lockstep mode with the same
seed and profile (the printed command), which finds a protocol fault by its seed; a fault that needs real timing may not reappear there.

## 7. Checklist for a new peer

1. Print "linkpeer 1" first; read lines until EOF or quit; flush stdout after each answer; never print anything else on stdout.
2. Implement the 17 commands of section 2 and the answers of section 3; map your API's results to the codes of api.md section 2 for rc.
3. Collect every callback of a command into event lines, in order, before the answer line; reply to nothing yourself (handlers return OK).
4. Keep one tag table: tag -> result kind (done for ack publish and ping, result for call) and call id (for cancel); drop it at the result.
5. restart: down (results end UNAVAILABLE), forget served calls, new link with the same config, a new nonce, up; the unit you had taken is lost.
6. Do not read a clock or draw random numbers except the nonce; the same commands must give the same answers.
7. Try it: "interop --a 'java -jar peer.jar' --b peer --seeds 3 --messages 500 --profile mild"; start with --restarts 0, then 1, then --mtu 24.
