# Calls and streams

Publish a message, call a method, stream items, and handle errors and reconnects. The app side is Go. The device side is C++. The other runtimes are in [their repositories](../../README.md#install).

The publish, call and stream snippets follow [`example_test.go`](https://github.com/the-protobuf-project/runtime-go/blob/HEAD/link/example_test.go) of runtime-go. `go test -run Example` ran them and checked their output.

## Publish

```go
reading := link.Topic{ID: 32, Channel: 1, Acknowledged: true}
readings, _ := link.Subscribe[[]byte](ctx, l, reading)   // the receiver
err := link.Publish(ctx, l, reading, []byte("21.50"))    // the sender: nil means the peer has it
```

An acknowledged publish returns when the peer has the message, once and in order. A best-effort publish arrives once or not at all. On the device:

```cpp
link->publish(kReading, r, now, [&](Rpc rpc) { /* the final status */ });
```

> [!WARNING]
> Subscribe before the other side publishes. A publish nobody subscribed to is answered `NO_HANDLER`, and it is never acknowledged.

## Call

```go
interval := link.Method{ID: 33, Channel: 2, Deadline: 2 * time.Second}
stop, _ := link.Serve[[]byte, []byte](b, interval, func(ctx context.Context, q []byte) ([]byte, error) { return q, nil })
got, err := link.Call[[]byte, []byte](ctx, a, interval, []byte("2000"))
```

The deadline of the context goes to the peer. Cancel the context, and Link sends a cancel, so the handler sees why through `context.Cause`. On the device, `link->serve(kSetInterval, handler)` serves a call, and `link->call(method, request, deadline_ms, callback, now)` makes one. Destroying the `Call` that it returns cancels it.

## Stream

A call can carry a stream of items in either direction. A reader that stops reading stops the writer, because each item taken gives the sender room for the next.

```go
replay := link.Method{ID: 34, Channel: 3}
st, _ := link.CallServerStream[[]byte, []byte](ctx, a, replay, []byte("3"))
defer st.Close()
for item, err := range st.All(ctx) { fmt.Println(string(item), err) }
```

The example prints `21.40`, `21.45` and `21.50`. `OpenClientStream` and `OpenBidiStream` are the other two shapes. Give a long stream a channel of its own, because while an item is in flight, the other acknowledged sends of that channel wait. The streaming API of C and C++ is in the [runtime-cpp README](https://github.com/the-protobuf-project/runtime-cpp#readme).

## Handle errors

```go
_, err := link.Call[[]byte, []byte](ctx, l, interval, request)
switch {
case errors.Is(err, context.DeadlineExceeded): // no reply in time
case errors.Is(err, link.ErrUnavailable):      // the session was lost (status 14)
case errors.Is(err, link.ErrUnimplemented):    // the peer serves no such id (status 12)
case errors.Is(err, link.ErrNotOpen):          // not open yet: call l.WaitOpen first
}
```

Any other status is a `*link.StatusError`. `ErrResourceExhausted` means the peer stayed busy. `ErrUnknownID` means the two sides have different tables. A call with no handler on the peer gives:

```text
link: call ended with status 12
```

## Reconnect

A wire that goes away ends the session. Calls in flight end `UNAVAILABLE`. When the peer is back, a new session opens by itself. Your code only retries. Watch the events, then retry:

```go
go func() {
	for e := range l.Events() {
		switch e.Kind {
		case link.EventOpen:        fmt.Println("app: session open")
		case link.EventSessionLost: fmt.Println("app: session lost")
		}
	}
}()
```

The app of [Getting started](getting-started.md), with a loop that retries, ran against a device that exited and started again nine seconds later. It printed this over UDP:

```text
app: session open
app: call ok
app: session lost
app: no session, will try again: link: call ended with status 14
app: no session, will try again: link: not open
...
app: session open
app: call ok
```

> [!WARNING]
> Do not retry a call that is not idempotent without thought. The generated comment says "Not idempotent: do not retry above Link".

In Swift, `Bluetooth.connect` reconnects by itself. Kotlin and Rust work as Go does: wait for `Open`, then call again.

Not run: the error switch (it compiles), and a reconnect over Bluetooth.

See also: [Transports](transports.md), [Troubleshooting](troubleshooting.md).
