# Link call tracing: adapters, the debugger feed and the join tool

Part of the level 1 design (tracing.md). Shapes to be written later by the owners of each repository; nothing is built.

## 1. Go: an adapter to runtime-go's telemetry contract

Read: `telemetry` (the contracts: `Signals`, `Observer`, `Operation`, `Tracer`, `Span`, `Outcome`) and `observability` (the module that binds the contracts to the telemetry-go SDK and OpenTelemetry; `Client.Signals()` hands the application the handles). The link module imports neither today (its go.mod has no telemetry line), and **neither becomes a dependency of the core or of the module `link`**.

- **Where.** A module of its own, `link/telemetry` (its own go.mod, nested below `link`, so `link/go.mod` gains no line), module path `github.com/the-protobuf-project/runtime-go/link/telemetry`, package `linktelemetry`, added to go.work. It imports `link/trace` and `runtime-go/telemetry` (the contracts, not the SDK). Only the application imports `observability`, builds a client, and passes `client.Signals()` in.
- **Never blocks the owner.** `Tracer.Trace` runs on the owner goroutine; OpenTelemetry's span calls take locks and allocate. So the adapter's `Trace` only does a non-blocking send into a bounded channel (4096 events) and counts a drop; one worker goroutine does the span work.

```go
// Adapter turns the events of a link into operations of a telemetry.Observer (component "link").
type Adapter struct {
	obs   *telemetry.Observer       // signals.Observer("link")
	names func(id uint16) string    // the generated table's full names; "id:N" for an id it does not know
	in    chan trace.Event          // bounded
	drops atomic.Uint64             // events lost because in was full: exported as a gauge
	open  map[key]*openCall         // the worker's: (caller nonce, call id, side) -> operation
	base  struct{ wall time.Time; ns int64 } // one pair read at New: AtNs -> wall time
}

// New returns an Adapter and starts its worker; Close stops it and finishes open operations as OutcomeClosed.
func New(s telemetry.Signals, transport string, names func(uint16) string) *Adapter

// Trace implements trace.Tracer. It never blocks: a full channel drops the event and counts it.
func (a *Adapter) Trace(e trace.Event) { select { case a.in <- e: default: a.drops.Add(1) } }
```

| Event | What the worker does with the observer |
| --- | --- |
| `START` side 0, kind REQUEST or acknowledged PUBLISH | `ctx, op := obs.Start(ctx, transport, "call" or "publish", telemetry.SpanKindClient or SpanKindProducer, telemetry.WithStartTime(wall(AtNs)), telemetry.WithSpanAttributes(attrs))`; keeps `op` under the key |
| `IN` side 1, kind REQUEST or PUBLISH | the same with operation "serve" or "receive", `SpanKindServer` or `SpanKindConsumer` |
| `FIRST_OUT`, `RETX`, `ACKED`, `IN` (REPLY), `HANDLER_BEGIN`, `HANDLER_END`, `REPLY_QUEUED` | `op.Span().AddEvent(name)` and `op.Span().SetAttribute("link.t.NAME_us", µs since start)` |
| `DONE` | `op.Finish(outcome)` with the table below; the span ends |
| `SESSION_LOST` | finishes every operation of that session still open as `OutcomeClosed` |

**The time of an event in the span.** `Span.AddEvent(name)` has no timestamp: the SDK stamps it when the worker calls it, which is later than the event. So the real moment is also written as an attribute, microseconds since the span's start, computed from `AtNs` of the two events. A reader of the span trusts the attributes; the span's own start and end are right (`WithStartTime` and the finish).

**Attributes** (span only; metric labels stay the Observer's bounded four, with `operation` one of call, serve, publish, receive): `rpc.system` "tpp.link", `rpc.service` and `rpc.method` from the table's full name, `link.session` "my/peer" in hex, `link.call_id`, `link.channel`, `link.transport`, `link.request.bytes`, `link.reply.bytes`, `link.retransmits`, `link.status` (the status name), and `link.call.key` = "caller nonce hex/call id", **the same string at both ends**: it is what ties a client span to the server span of the same call. Level 1 links two spans by this attribute; it does not make one the parent of the other (that needs the context on the wire, tracing-wire.md).

**Status to outcome** (the Link status of spec 7.5, google.rpc.Code): 0 `OutcomeOK`; 1 `OutcomeCancelled`; 3 `OutcomeInvalid`; 4 `OutcomeTimeout`; 5 `OutcomeNotFound`; 6 `OutcomeConflict`; 12 `OutcomeUnsupported`; 14 (session lost) `OutcomeClosed`; every other `OutcomeError`.

## 2. Rust: an adapter to runtime-rs's telemetry crate

Read: `telemetry` (crate `tpp-telemetry`, lib `telemetry`): `Telemetry::observer(component)`, `Observer::start_with(backend, operation, SpanKind, Start { parent, time, attributes, links })`, `Operation::{set_attribute, add_event, finish}`, `Outcome`. `backend`, `operation` and the event names of `add_event` are `&'static str`, so the method name goes in an attribute, as in Go, and the event names are a fixed set.

- **Where.** A crate of its own in the workspace, `link-telemetry` (package `tpp-link-telemetry`), next to `link` and `telemetry`. It depends on `tpp-link` with the feature `trace` and on `tpp-telemetry`. `tpp-link` gets no dependency on `tpp-telemetry` (a test checks `cargo tree`, tracing-tests.md T10).

```rust
/// Feeds the events of one link to a telemetry Observer. It implements link's TraceSink and never blocks the actor.
pub struct LinkTelemetry { tx: std::sync::mpsc::SyncSender<(TraceEvent, std::time::Instant)>, dropped: std::sync::Arc<std::sync::atomic::AtomicU64> }

impl TraceSink for LinkTelemetry {
    /// try_send into a bounded channel; a full channel drops the event and counts it.
    fn on_trace(&self, e: &TraceEvent, at: std::time::Instant) { if self.tx.try_send((*e, at)).is_err() { self.dropped.fetch_add(1, Relaxed); } }
}
// A worker thread owns HashMap<Key, telemetry::Operation>: START -> observer.start_with("tpp.link", "call", SpanKind::Client,
// Start { time: Some(wall(at)), attributes: vec![KeyValue::new("rpc.method", name), ...], ..Default::default() });
// moments -> op.add_event("first_out") and op.set_attribute(KeyValue::new("link.t.first_out_us", us)); DONE -> op.finish(outcome).
```

The status map is Go's (the two crates share the outcome names). An `Operation` dropped without `finish` reports itself as cancelled or panicked, so the worker finishes every open one as `Outcome::Closed` when it stops.

## 3. Kotlin: the debugger feed

The Android debugger shows packets and the time line of a call. Its data is `TraceRecord`, an immutable copy of `TraceEvent` (tracing-hooks.md, section 4), delivered by `Link.traceFlow(capacity)`. What the screens need and where it comes from:

| Screen | Needs | From |
| --- | --- | --- |
| Packet list | direction, packet type, kind, channel, seq, size, time, drop reason | `PKT_OUT`, `PKT_IN`, `PKT_DROP` (mask PACKETS) |
| Time line of a call | the moments of one call at this end, in order, with their gaps | the C group, joined by `(my, peer, call_id, side)` in the debugger's own fold (the recorder of section 4) |
| Two ends on one time line | the other end's events | the debugger imports the device's log (a file, or a Link topic) and runs the join of section 4 |
| Lost events | `n` gaps and the ring's drop counter | `n` of each event and `traceFlow`'s counter |

## 4. The recorder and the join tool

**Recorder (a fold, hosted languages only).** Folds the stream of one end into one record per call or publish: key, method id, sides, the times of START, FIRST_OUT, ACKED, IN, HANDLER_BEGIN, HANDLER_END, REPLY_QUEUED, DONE (`at_ns`), retransmissions, status, sizes. It allocates and is not part of any core. It is the Go, Kotlin, Rust and Swift library's optional helper; the adapters of sections 1 and 2 do the same fold into spans.

**Log line.** An end that wants its events joined later writes them as JSON lines, one event each, field names as in tracing-events.md, `v` 1, `end` a label ("phone", "device"), `clock` the clock's name, `wall_ns` and `at_ns` of one pair taken at session open where the end has a wall clock. A device with no wall clock sends its events as a Link topic to the phone, which writes them under the device's label; the device never needs a file system.

**The join tool.** `tools/trace_join.py` in this repository (Python 3, standard library, run with `python3 -I`; at most 200 lines per file, so split into `tools/trace_join/` if it grows), written later:

```
python3 -I tools/trace_join.py phone.jsonl device.jsonl backend.jsonl --out calls.json [--timeline KEY]
```

1. Groups the events of each end by session key and joins the ends (tracing.md, section 2): an unordered nonce pair; then calls by (caller nonce, call id) with time overlap; publishes by the rules there; packets by (sender nonce, channel, space, seq, offset).
2. Estimates the clock offset of each pair of ends per session from the calls with the smallest delay (tracing.md, section 2) and prints the offset and its uncertainty (half the spread of the best calls), not a single number.
3. Writes `calls.json`: one record per call with `key`, `method`, the records of both ends, `caller_total_us`, `request_flight_us` (caller FIRST_OUT to callee IN, through the offset), `handler_us`, `reply_flight_us`, `retransmits`, `status`, `offset_us`, `offset_uncertainty_us`, and `unmatched` (which end is missing). It never drops a record it cannot join: it says so.
4. `--timeline KEY` prints the call's moments from both ends in one order, each line marked with its end and whether the order across ends relied on the offset.
