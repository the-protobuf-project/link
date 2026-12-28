# Link call tracing: the events

Part of the level 1 design (tracing.md). Informative and versioned: `trace_version` is 1; a consumer ignores a code or a field it does not know. Nothing here is built.

## 1. The fields of an event

An event is a fixed-size value. No field is a pointer to data of the core, and none holds payload (tracing.md, section 4). A field that does not apply to a code is 0.

| Field | Type | Meaning |
| --- | --- | --- |
| `code` | u8 | the event, section 2 |
| `n` | u32 | the number of the event on this link, +1 for each event that passes the mask; a gap at the consumer is the number of events it lost |
| `now_ms` | u64 | the time the core was given for the entry point (spec 1), the only clock the C core has; events of one entry point share it |
| `at_ns` | i64 | a monotonic nanosecond stamp, set by the layer that has a clock when the event reaches it (Go, Kotlin, Rust, Swift programs); 0 in the C core, where the hook reads its own clock |
| `my_nonce`, `peer_nonce` | u32 | the session key (tracing.md, section 2); `peer_nonce` is 0 before it is known |
| `side` | u8 | 0: this end issued the call or message, 1: the peer did (this end serves or receives it) |
| `channel`, `kind` | u8 | the channel, and the kind nibble of spec 7.1 (0 PUBLISH, 1 REQUEST, 2 REPLY, 3 CANCEL, 4 ITEM, 5 END, 6 RITEM, 7 GRANT, 8 RGRANT); on channel 0 the opcode (spec 8.5) |
| `id` | u16 | the method or topic id (spec 7.2) where the message header has one (REQUEST, PUBLISH), else 0; the name is looked up by the consumer from the generated table |
| `call_id` | u16 | the call id, 0 for a publish |
| `seq`, `ackreq` | u8, u8 | the sequence number and sequence space (spec 5.2) once the first packet is taken; 0 before |
| `status` | u8 | by code: a final ACK status (spec 3.3), a Link status (spec 7.5), or a handler result as its ACK status |
| `size` | u32 | payload bytes of a message, or bytes of a unit for packet events |
| `aux` | u32 | by code, see section 2 |
| `ptype`, `pflags` | u8, u8 | packet events: the packet type (0 HELLO, 1 DATA, 2 ACK, 3 SEALED) and the flag nibble of its control byte |

## 2. The codes

Groups, for the mask (tracing-hooks.md): S session, C calls (kinds PUBLISH, REQUEST, REPLY, CANCEL), I items (kinds 4 to 8), P packets. Default mask: S and C.

| # | Code | Group | Emitted when | `status`, `size`, `aux` |
| --- | --- | --- | --- | --- |
| 1 | `SESSION_OPEN` | S | the state becomes OPEN | `aux`: agreed ids |
| 2 | `SESSION_LOST` | S | after the completions of everything in flight (spec 8.7) | `aux`: cause 1 to 7 (spec 8.7); not for a local close |
| 3 | `START` | C, I | a call, publish or stream message is accepted by the sender (the call is "started") | `size`: payload; `aux`: deadline_ms for a REQUEST |
| 4 | `FIRST_OUT` | C, I | the first packet of the message is taken (spec 1: "taken"); `seq` is known now | `size`: bytes of that packet |
| 5 | `RETX` | C, I | a packet of the message is taken again after a retransmission timer or a BUSY resend | `aux`: the number of the retry; `size`: bytes of the packet |
| 6 | `ACKED` | C, I | the final ACK of an own message arrives | `status`: the ACK status (0 OK, 1 BUSY, 4 UNSUPPORTED, ...) |
| 7 | `IN` | C, I | a whole message arrived and was admitted (before it is delivered): a REQUEST at the callee, a REPLY at the caller ("reply in"), a PUBLISH at the receiver | `size`: payload; `status`: for a REPLY its call status |
| 8 | `HANDLER_BEGIN` | C, I | the handler of a REQUEST, PUBLISH or item starts | |
| 9 | `HANDLER_END` | C, I | it returns | `status`: its result as an ACK status |
| 10 | `REPLY_QUEUED` | C | the callee's reply() was accepted (the REPLY then has its own FIRST_OUT and ACKED, kind 2) | `status`: the reply's call status; `size`: response bytes |
| 11 | `DONE` | C, I | the call or message is finished at this end: the completion of a call, of an acknowledged publish; at the callee when the REPLY has its final ACK or the entry is freed (cancel, deadline, loss); for a best-effort publish when its last packet is taken | `status`: the Link status of spec 7.5 (0 OK, 1 CANCELLED, 4 DEADLINE_EXCEEDED, 14 UNAVAILABLE, ...); `aux`: retransmissions of the message |
| 12 | `PKT_OUT` | P | a unit is handed to the transport (after poll_send built it) | `size`: unit bytes; `aux`: fragment offset; `call_id`, `channel`, `kind`, `seq` for DATA, the ACK's channel and seq for ACK |
| 13 | `PKT_IN` | P | a unit was received and parsed | as PKT_OUT; `call_id` only in a first fragment or a whole message |
| 14 | `PKT_DROP` | P | a received unit was dropped | `aux`: the drop reason (spec 3.6, in the order of the counters of api.md section 2); `size`: unit bytes |

Notes, because they are easy to read wrong:

- **Best-effort publish.** Spec 7.5 gives it no completion. DONE for it means "the last packet was taken", status 0, and does not mean delivered.
- **Order is not total.** A REPLY can arrive before the final ACK of the REQUEST (spec 7.4, Replied), so at the caller IN(REPLY) and DONE can come before ACKED(REQUEST). At the callee HANDLER_END and REPLY_QUEUED have no fixed order: a reply() inside the handler comes first (spec 7.3), a reply later from another task comes after. Events of one end are in `n` order; across the ends only the keys of tracing.md section 2 relate them.
- **Items** (group I) can be a thousand a call and are off by default. `ACKED` of a stream message with BUSY resends has RETX for each resend.
- **Handlers in asynchronous layers.** In C the handler runs inside the core's entry point, so `HANDLER_BEGIN` and `HANDLER_END` bracket on_request. In Go, Kotlin, Rust and Swift the handler of a typed service runs on its own goroutine, coroutine or task, so the **program layer** emits them (around the user's function) and the core emits only IN and REPLY_QUEUED; the gap between IN and HANDLER_BEGIN is the queueing.

## 3. The time line of each scenario

A is the end that issues, B the end that serves. These sequences are the expected output of the tests (tracing-tests.md).

| Scenario | A | B |
| --- | --- | --- |
| Unary call, no loss | START(1), FIRST_OUT, ACKED(0), IN(2), DONE(0) | IN(1), HANDLER_BEGIN, HANDLER_END, REPLY_QUEUED, FIRST_OUT(2), ACKED(0), DONE(0) |
| First packet of the REQUEST lost | START, FIRST_OUT, RETX(1), ACKED, IN, DONE | as above |
| Retries used up (RETRIES) | START, FIRST_OUT, RETX(1..5), DONE(14), SESSION_LOST(1) | nothing, or IN... if the REQUEST arrived and the ACKs did not |
| Cancelled by the caller | START, FIRST_OUT, ACKED, DONE(1), FIRST_OUT(3 CANCEL), ACKED | IN(1), HANDLER_BEGIN, DONE(1) (CALL_CANCELLED, no REPLY) |
| Deadline | START, FIRST_OUT, ACKED, DONE(4) (a CANCEL follows as above) | HANDLER_BEGIN, DONE(4) (CALL_EXPIRED) |
| Acknowledged publish | START(0), FIRST_OUT, ACKED(0), DONE(0) | IN(0), HANDLER_BEGIN, HANDLER_END |
| Best-effort publish | START(0), FIRST_OUT, DONE(0) | IN(0) if it arrived |

## 4. Where each moment exists in the cores today

Found by reading the code on 2026-12-28; nothing was compiled or changed. A moment that has no single place is said so.

| Moment | C core (runtime-cpp `link/src/tpp/link/core`) | Go (`link/core`) | Rust (`link/src/core`) | Kotlin (`link/core`, package `engine`) |
| --- | --- | --- | --- | --- |
| START | `tpp_link_caller_start` (calls_out.c); publish in api_msg.c | `issueCall` (callissue.go) | `issue_call` (callissue.rs) | `Caller.issue` (call/Caller.kt) |
| FIRST_OUT, RETX | `taken()` in chan_tx_build.c (RETX is the CF_RETX flag it already counts as RETRANSMITS) | `takeAcked` (sender.go), besend.go | `take_acked` (sender.rs), besend.rs | `AckSender.take`, BeSender |
| ACKED | `tpp_link_chtx_on_ack`, `finish` (chan_tx_ack.c) | rxack.go, `finishFlight` | rxack.rs, senderend.rs | `AckAcks.onFinal` |
| IN | `deliver` (rx_data.c), `tpp_link_msg_deliver`; REPLY: `tpp_link_caller_reply` | `deliverAcked` (acks.go), rxbe.go; `onReply` | `deliver_acked` (rxack.rs); on_reply | `AckReceive.deliver`; `Caller.onReply` |
| HANDLER_* | `tpp_link_ev_request`, `tpp_link_ev_message` (events.c) bracket the callback | core: `reporter.request` (report.go); async handler: link package `serve.go` | core: Listener call; async: program/handler.rs | core: `Reporter.handler`; async: `Served.kt` |
| REPLY_QUEUED | `tpp_link_callee_reply` (calls_in.c) | `replyCall` (callserve.go) | `reply_call` | `Callee.reply` |
| DONE | `tpp_link_ev_result` (events.c); loss: `tpp_link_caller_fail`, callee clear | `finishCall`, `terminate` | callfinish.rs, callend.rs | `CallEnds.finish` |
| PKT_OUT, PKT_IN, PKT_DROP | `tpp_link_poll_send` (api_io.c); `tpp_link_rx_unit` (receive.c) and the drop counters | `PollSend`, `Receive` (core.go), rx.go | `poll_send`, tx.rs; rx.rs | `TxPipeline.unit` (where PACKETS_OUT counts), `RxPipeline` |
| SESSION_* | events.c `tpp_link_ev_raise` (EV_OPEN, EV_LOST) | events.go | events.rs | LinkEventCode |

Swift has no core of its own: it vendors the C core (`link/core`), so its moments are the C column and its hook is the C hook (tracing-hooks.md, section 6). What is missing today, as found: no core keeps a time per call or per message (which is why the stream, not a record, is the design); no core numbers its events; the C core's transmit slot knows the call id (`done->call_id`) but a continuation fragment received has no call id until its slot is looked up, which `PKT_IN` therefore leaves 0; and no layer names a method (only ids), so names come from the generated table.
