# Tracing

See where the time of a call goes. A trace gives you the moments of one call, in order, with the time of each.

Tracing is off by default. With no hook, the bytes on the wire are the same. A hook gets typed events from the link: never a payload byte, a key, a topic text or a method name. This is the Go runtime over a wire in memory, with one traced call:

```go
rec := trace.NewRecorder(100, nil)   // keeps the newest 100 records
a, _ := memory.Connect(ctx, w.A(), link.NewConfig(link.WithNames(names, 0), link.WithTrace(rec, trace.DefaultMask)))
// ... one call ...
for _, r := range rec.Finished() {
	t0 := r.Moments[0].AtNs
	for _, e := range r.Moments {
		fmt.Printf("call %d %s +%d us\n", r.CallID, e.Code, (e.AtNs-t0)/1000)
	}
}
```

```text
call 1 START +0 us
call 1 FIRST_OUT +44 us
call 1 ACKED +80 us
call 1 IN +153 us
call 1 DONE +154 us
```

This is the output of one run, on one Mac. The times differ on every run. The order does not: START, FIRST_OUT, ACKED, IN, DONE. A call that is retransmitted gets RETX moments in between.

The recorder folds the events of one end into one record for each call and each publish. The hook must not block and must not call the link. If a hook panics, the link goes on and sends `EventTraceFault`.

## Join the two ends

Each end records its own side of a call. Two records of one call are joined by the caller's nonce and the call id. Times are never compared across the two ends, because their clocks differ. In Go, `trace.Join` pairs the records of two ends, and `link/telemetry` adapts a tracer to the telemetry of runtime-go. Not run here: the join. Its test passes for 1,000 calls in both directions over a wire that drops, repeats, reorders, delays and corrupts units.

## Choose what to see

A mask picks the groups of events: session, calls, items and packets. The default is session and calls. Turn on packets to see every packet of a session, in and out. The events are SESSION_OPEN, SESSION_LOST, START, FIRST_OUT, RETX, ACKED, IN, HANDLER_BEGIN, HANDLER_END, REPLY_QUEUED, DONE, PKT_OUT, PKT_IN and PKT_DROP.

## Other languages

- **Kotlin.** `LinkOptions(tracer = ..., traceMask = ...)`, and the same two options in `UdpOptions`, `MqttOptions` and `BluetoothOptions`. `CallRecorder` makes the records, and `Link.traceFlow` gives a `SharedFlow` for a debugger. The page [tracing.md](https://github.com/the-protobuf-project/runtime-kotlin/blob/HEAD/docs/tracing.md) of runtime-kotlin has an example. Not run here.
- **Rust.** The cargo feature `trace`, off by default. `Options::trace(sink, mask)` gives the events to a `TraceSink`, and `Recorder` makes the records. Committed with tests. Not run here.
- **C and C++.** The build option `--//link:trace=true` (`TPP_LINK_TRACE`), off by default. The hook and its mask are fields of the configuration (`tpp/link/trace.h`, and `Config` in C++), and `tpp/link/trace_ring.h` is a ring to keep the events in. Committed with tests.
- **Swift.** The package trait `Trace`, off by default. `LinkConfig.trace` and `traceMask` take the tracer, and `LinkTraceRecorder` makes the records. Committed with tests.

Not tried: a trace over a real wire, between two runtimes, or on a board.

See also: [Calls and streams](calls.md), [Troubleshooting](troubleshooting.md).
