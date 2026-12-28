# Link call tracing, level 1: one hook, no change on the wire

Status: design, written before any code exists (2026-12-28). Nothing here is built, compiled or measured; the figures marked "budget" are targets to be checked, not results. Level 1 changes no byte on the wire and no rule of spec.md. Level 1 as designed was approved by the project owner on 2026-12-28 (section 5, item 1). Level 2 (carrying a W3C trace context across the link) is only a proposal and is in [tracing-wire.md](tracing-wire.md): the owner approved its option 0 (the phone or gateway stamps the context when it exports the device's records, no byte on the wire) and none of the wire options.

The aim: a call or a publish can be followed through both ends and through the packets in between, from one hook in each runtime, so that a backend, a phone and a device can each record what they saw and the records can be joined afterwards. An Android debugger app shows the packets and the time line of a call from the same hook.

| File | What it defines |
| --- | --- |
| [tracing.md](tracing.md) | This file: the decision, the join, the cost budget, what is never traced, what is open |
| [tracing-events.md](tracing-events.md) | The events and their fields, the time line of each scenario, where each moment exists in each core today |
| [tracing-hooks.md](tracing-hooks.md) | The hook's shape in C, C++, Go, Kotlin, Rust and Swift; the C build option |
| [tracing-adapters.md](tracing-adapters.md) | The adapters to runtime-go's observability and runtime-rs's telemetry, the Kotlin debugger feed, the join tool |
| [tracing-tests.md](tracing-tests.md) | The tests each runtime owes |
| [tracing-wire.md](tracing-wire.md) | Level 2, a proposal only |

## 1. The decision: one stream of typed events

ADVISOR (asked on 2026-12-28, answer in the words of its reasons): one event stream with typed events, not one record per finished call. The reasons that count:

- **State.** A record per call needs about six timestamps and a retransmission count in every call entry of the C core (20 bytes at the caller, 8 at the callee) and in every transmit slot (24 bytes), in every build, unless two layouts are kept. An event is a fixed struct on the stack, passed to the hook and gone when the hook returns: no state, nothing to compile out beyond the emission sites.
- **The debugger.** Packets and the time line of a call cannot be rebuilt from a record; a record can be built from events. One stream serves the debugger, the adapters and a log.
- **Session loss.** spec 8.7 clears the call tables and then reports the completions. A record would have to be read from memory that is already cleared; with events, "call finished, UNAVAILABLE" and then "session lost" come out in the order the spec gives.
- **Spans.** Go's `Span.AddEvent(name)` and Rust's `Operation::add_event(&'static str)` take no timestamp. An adapter that sees events as they happen starts the span at START and adds each moment when it occurs; one that gets a finished record has only start and end and would have to invent the middle. Where a real time is needed in the span it goes in an attribute (tracing-adapters.md, section 1).

A per-call record is still useful for a reader. It is a **fold** of the stream, written once above the core in the hosted languages (the "recorder": Go, Kotlin, Rust, Swift; it allocates, so it is not part of the C core), and it is what the join tool of tracing-adapters.md section 4 reads.

The advisor's one risk, taken as a rule: a consumer must never have to guess which call a packet belongs to. So every event of a message carries its call id **and** its channel, kind and seq; the key of a call is valid only from START to DONE (section 2); and the order and fields of one call with a retransmission and then a session loss are a test that every runtime owes (tracing-tests.md, T4). The event list is informative and versioned (`trace_version` in each hook, 1 now); adding an event later does not break an older consumer, which ignores a code it does not know.

## 2. What identifies a session and a call at both ends, and how the records are joined

Read from spec.md sections 7.4, 8.1 and 8.2; nothing is added to the wire.

- **Session.** Each side has `my_nonce` and, from ESTABLISHED, `peer_nonce` (HELLO, spec 3.4 and 8.2). Both ends know the same two numbers, swapped. Every event carries both. The session key is the pair: end A's (`my`, `peer`) equals end B's (`peer`, `my`). A new session attempt takes a nonce different from the previous own and the peer's last (spec 8.1), so a restart gives a new pair. Two limits, said as they are: a nonce is 32 bits, so two sessions can collide by chance; and a device that repeats its nonce after a restart is not detected by HELLO (spec 8.1, last paragraph), so two sessions can carry one key. The join therefore also requires the events of a key to be in time order at each end, and treats a key whose START comes before the previous DONE of the same call as two sessions.
- **Call.** The caller numbers its calls from 1 (a u16), and so does the callee for its own: the two tables are not one number space (spec 7.4). So the id of a call is **(caller's nonce, call_id)**: at the caller the caller's nonce is `my`, at the callee it is `peer`. An event also says its side (`side` 0: this end issued it, 1: this end serves it), which settles which table an id is in. A call_id can be reused after the call ends; the key is valid from START at the caller to DONE at the caller and to DONE at the callee, and a joiner pairs two records by the key **and** by overlap in each end's own time order.
- **Messages of a call.** REQUEST, REPLY, CANCEL, ITEM, END, RITEM, GRANT and RGRANT have the call id in their header (spec 7.1); the kind says which. A stream's items are told apart by the order of their seq on the call's channel.
- **A publish** has no id of its own: the key is (sender's nonce, channel, ACKREQ space, seq). Seq is 8 bits (spec 5.2), so the key repeats after 256 messages of the channel; for an acknowledged publish (in order, at most once) the k-th START at the sender is the k-th IN at the receiver, which is exact; for a best-effort one, which can be lost or repeated within the window of 16, the match is by seq and the nearest time, and a record that does not match is reported unmatched, not dropped.
- **A packet** is told by (sender's nonce, channel, ACKREQ space, seq, offset of the fragment): `PKT_OUT` at one end and `PKT_IN` at the other; a retransmission has the same key and a later time.

**Clocks.** The two ends do not share a clock and nothing in Link needs them to. The C core is given milliseconds by its caller (spec 1: it never reads a clock), so its events carry `now_ms`; the hosted layers add a nanosecond monotonic stamp when the event reaches them (`at_ns`); a device has no wall clock (the starter says so) and its times count from boot, a phone's from an arbitrary monotonic origin, a backend's from its process start. The join does not compare times across ends. A collector that wants one time line estimates the offset per session from the calls themselves: with t1 = caller FIRST_OUT of the REQUEST, t2 = callee IN of the REQUEST, t3 = callee FIRST_OUT of the REPLY, t4 = caller IN of the REPLY, offset = ((t2 - t1) + (t3 - t4)) / 2 and path delay = (t4 - t1) - (t3 - t2); it uses the calls with the smallest delay and says that the offset is right only if both ways take equally long (a fragmented request and a short reply do not). Absolute time comes from an end that has a wall clock, which records one pair (wall time, `at_ns`) at session open; a device never has one.

## 3. Cost budget (targets, to be checked; none is measured)

| What | Budget |
| --- | --- |
| C, option off | 0 bytes: the object code of every core file is identical with and without the emission sites (tracing-hooks.md, section 1); 0 bytes of state; the config field is ignored |
| C, option on, text | at most 1024 bytes on Cortex-M4 at -Os with streaming on (the core is 21,495 against a budget of 24,576, headroom 3,081: spec 13); the project has set no budget for it, so this is a proposal |
| C, option on, state | at most 16 bytes per link (hook, user pointer, mask, event number), none per call or slot |
| C, option on, stack | at most 96 bytes on the deepest path (one event on the stack); the 576-byte budget of the core is for a build without tracing |
| C, per event | at most 120 cycles outside the hook's own body (fill about 16 words, one indirect call); on the Mac at most 30 ns |
| Go, Rust, Swift, Kotlin, per event | at most 100, 100, 150 and 200 ns outside the hook's own body; no allocation in the core's path (Kotlin reuses one event object) |
| A whole call, `echo.12` on `memory` (benchmarks.md), hook on | an empty hook: at most 3 % over p50 of the build with the hook off; the adapter with its ring: at most 10 % |
| Events per unary call | 5 at the caller, 6 at the callee; with packet events about 4 more at each end |

The benchmark carries the check: the cases of benchmarks.md run with `variant` `trace_off`, `trace_empty` and `trace_ring` (benchmarks-format.md reserves the field). A budget that is missed is reported, and the user decides.

## 4. What is never traced

- **Payload bytes.** No event carries a payload byte, a pointer to one, or a hash of one, in any runtime. Sizes only. Whether the debugger app needs a payload preview is open (section 5); if it does it is a separate explicit option and never in C.
- **Keys and anything of a handshake.** No key, no pre-shared key identifier's key, no ephemeral key, no handshake message byte, no SEALED counter or tag, in any event. A SECURE message and a SEALED packet appear only as a packet of that type with its size, the way any packet does. The nonces of HELLO are in the events because the spec says they are not secret (spec 2, Session row).
- **Anything about the application's identity**: no device id, no topic text, no method argument. The method is its numeric id; its name is looked up from the contract by the consumer.

## 5. Open for the user

1. **Closed on 2026-12-28 by the project owner.** Level 1 as designed is approved. Level 2: option 0 of tracing-wire.md is approved; nothing on the wire (options A, B, C, D) is. The question of which DATA flag bit is free is no longer needed for a decision (it was an editorial error in spec.md 7.1; tracing-wire.md, section 4, item 1).
2. Whether the event list should be written into spec.md section 8.7 as an informative list (the advisor suggested it). Level 1 does not touch the spec.
3. Whether the debugger app needs a payload preview.
4. The C budgets of section 3: they are proposals, and the 1024 bytes are an estimate from the count of emission sites, not a measurement.
5. The Swift package trait and the Go nested module of tracing-hooks.md and tracing-adapters.md are proposals for the owners of those repositories.
