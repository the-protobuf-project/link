# Link call tracing: the hook in each runtime

Part of the level 1 design (tracing.md). The events and their fields are in tracing-events.md. These are shapes to be written later, not code; the names are proposals for the owners of each repository. Common rules for every hook:

1. **One hook per link**, set at creation, with a mask of groups (S session, C calls, I items, P packets; default S and C; tracing-events.md, section 2). No hook, or a mask of 0: nothing is built or called.
2. **Called inside the entry point that caused the event**, on the thread, goroutine, coroutine or task that owns the core, in the in-callback state: a call into the core from the hook is refused (C `BAD_STATE`, Go `ErrBadState`, the same as from any listener). It is called with **no lock of the runtime held**: C has no lock; Go's and Kotlin's owner and Swift's actor hold none; Rust's actor does not hold the registry mutex across a core call (registry.rs takes it for one statement). The application's own lock around the core, if it has one, is held, which is why rule 3.
3. **It must not block** and must not take a lock that a caller of the core may hold. It copies the event and returns. The provided consumers (a ring, a bounded channel) drop when full and count; the engine never waits for a hook. A hook that blocks stalls the engine; no runtime can prevent that, so the cost test (tracing.md, section 3) and T9 of tracing-tests.md measure it.
4. **No allocation when on, in the core**: the event is a value on the stack (C, Go, Rust, Swift) or one reused object (Kotlin).
5. **A hook that fails does not break the core**: Go and Kotlin contain a panic or exception as the listener's is contained (events: first one rethrown at the entry point's end); Rust unwinds as any listener; C has no exceptions.

## 1. C: the build option and the mechanism

The core already has the pattern: `TPP_LINK_COUNTERS`, `TPP_LINK_STREAMING` and `TPP_LINK_SECURITY` in `core/options.h`, each 0 or 1 from the build description. Tracing adds `TPP_LINK_TRACE`, **default 0**.

```c
/* core/options.h */
#ifndef TPP_LINK_TRACE
/** Build option: 0 (the default) compiles no emission site and leaves the hook fields unused; 1 calls config.on_trace (tracing-events.md). */
#define TPP_LINK_TRACE 0
#endif

/* core/trace.h (core-internal; included by the files that have a site) */
#if TPP_LINK_TRACE
/** One argument block of an emission: designated initialisers on the caller's stack, no allocation. */
typedef struct tpp_link_tr_args { uint32_t channel, kind, id, call_id, seq, status, size, aux; } tpp_link_tr_args;
/** Builds the event of code and calls the hook if it is set and its group is in the mask; runs inside the in-callback guard. */
void tpp_link_trace_emit(tpp_link *l, uint32_t code, const tpp_link_tr_args *a);
#define TPP_LINK_TR(l, code, ...) tpp_link_trace_emit((l), (code), &(const tpp_link_tr_args){__VA_ARGS__})
#else
/** Off: the site is not code. Its arguments are not evaluated and not compiled. */
#define TPP_LINK_TR(l, code, ...) ((void)0)
#endif

/* a site, in taken() of chan_tx_build.c, next to the counter it sits beside */
TPP_LINK_TR(l, TPP_LINK_TR_FIRST_OUT, .channel = ch, .kind = kind, .call_id = call_id, .seq = seq, .size = size);
```

What makes it zero cost, and what keeps it so:

- **Off is not compiled.** The macro expands to `((void)0)`; no argument is evaluated. So an argument is never an expression with a side effect, and **no local variable exists only for a site** (the repository builds with `-Werror`: such a variable would be an unused-variable error with the option off). A site reads variables the function already has.
- **Proof, not trust.** An owed check `tools/check_trace_off.sh`: compile every file of the core with `TPP_LINK_TRACE=0` at the commit before the sites and at the commit with them, and require the `.text` of each object (`size -B` and a `objdump -d` diff) to be identical. The size and stack checks (`tools/size_report.sh`, `stack_report.sh`) keep their budgets for the default build; a second config of both, with the option on, reports the cost of section 3 of tracing.md.
- **The config and the ABI.** Four fields are appended to `tpp_link_config`, in this order, as ABI 1.4: `on_trace` (a function pointer), `trace_user` (a pointer; the hook's own context, apart from `user`), `trace_mask` (u32) and `reserved3` (u32). Two pointers and two words keep the count of 32-bit words even on 32 and on 64 bits, as `on_item` and `on_ritem` did. With the option off the fields exist, are ignored, and are not copied into the link's kept block, so the state size of the default build does not change; the size asserts of `types.h` move by 16 bytes (160 to 176, 124 to 140) and the ABI version to 0x00010004.
- **The hook** (a public struct, ABI-stable, versioned by `struct_size` like the others):

```c
/** One trace event (tracing-events.md). Valid only during the call of the hook; holds no pointer to data of the core. */
typedef struct tpp_link_trace {
    uint32_t struct_size, abi_version;
    tpp_link *link;                      /* the link it belongs to */
    uint64_t now_ms;                     /* the time given to the entry point; the hook reads a finer clock itself */
    uint32_t n, code;                    /* the event number, TPP_LINK_TR_* */
    uint32_t my_nonce, peer_nonce;       /* the session key */
    uint32_t side, channel, kind, id;    /* tracing-events.md, section 1 */
    uint32_t call_id, seq, ackreq, status;
    uint32_t size, aux, ptype, pflags;
} tpp_link_trace;
```

- **A ring for devices.** Where a device sends its events out (to a phone, over a Link topic), a fixed ring is provided beside the core (`tpp/link/trace_ring.h`: caller's storage, one producer, overwrite-oldest or drop-newest with a count, no lock) and the hook is `tpp_link_trace_ring_put`. It is the only consumer the core ships; the C core never formats, prints or sends.

## 2. C++

```cpp
/** One trace event as the C++ layer gives it: the C struct with the code as an enum. */
struct TraceEvent { Code code; std::uint64_t now_ms; std::uint32_t n, my_nonce, peer_nonce; /* ... */ };
/** The hook: a plain function and a context, never a std::function (that allocates). */
using TraceFn = void (*)(void* ctx, const TraceEvent& e);
/** Config gets: TraceFn trace = nullptr; void* trace_ctx = nullptr; std::uint32_t trace_mask = 0; (ignored when TPP_LINK_TRACE is 0). */
```

## 3. Go (runtime-go, module link)

A package `link/trace` with the types and nothing else (std only), and one option on the link. The core takes the tracer in its config; the link package wraps it to stamp `AtNs` before the user's hook runs.

```go
// Package trace holds the events of one link; it imports only the standard library.
package trace

// Event is one trace event (tracing-events.md). It is a value of about 80 bytes; the core never allocates for it.
type Event struct {
	Code             Code
	N                uint32
	NowMs            uint64
	AtNs             int64 // set by the link package from the monotonic clock
	MyNonce, PeerNonce uint32
	Side, Channel, Kind, Seq, AckReq, Status, PType, PFlags uint8
	ID, CallID       uint16
	Size, Aux        uint32
}

// Tracer receives events on the link's owner goroutine, holding no lock. Trace must not block and must not call the link.
type Tracer interface{ Trace(e Event) }

// Mask selects the groups of events: Session, Calls, Items, Packets.
type Mask uint8

// In link: func WithTrace(t trace.Tracer, m trace.Mask) Option   (nil Tracer: no site runs beyond one nil check)
```

Go has no build option; the cost off is one nil check at each site (budget: under 1 ns, to be measured). The recorder and the adapters are in tracing-adapters.md.

## 4. Kotlin (runtime-kotlin)

The core module (`dev.tpp.link.core`, no coroutines, no clock) gets the tracer; the `link` module stamps and feeds the debugger. The event is one mutable object reused for every call, so the core allocates nothing; the hook copies what it keeps.

```kotlin
/** Receives the trace events of one link on its owner coroutine, with no lock held. It must not suspend or block. */
public fun interface LinkTracer { public fun onTrace(event: TraceEvent) }

/** One event, reused: valid only during onTrace. Fields as tracing-events.md; atNanos is System.nanoTime() set by the link module. */
public class TraceEvent { public var code: TraceCode = TraceCode.NONE /* , atNanos, n, nowMs, myNonce, ... */ }

/** Groups of events; PACKETS is off by default. */
public object TraceMask { public const val SESSION: Int = 1; public const val CALLS: Int = 2; public const val ITEMS: Int = 4; public const val PACKETS: Int = 8 }

/** In LinkOptions: tracer = LinkTracer?, traceMask = SESSION or CALLS. */
```

**Per-packet events for the Android debugger.** `PACKETS` gives `PKT_OUT` where `TxPipeline.unit` counts PACKETS_OUT, `PKT_IN` in `RxPipeline` and `PKT_DROP` where the drop counters count. Each carries what the debugger shows: direction (the code), packet type, `kind`, `channel`, `seq`, `size` and time (`atNanos`), and for DATA also `call_id` and the fragment offset in `aux`. The `link` module offers `Link.traceFlow(capacity)`: a preallocated ring filled by the hook (drop-oldest, a counter of drops) and read by one coroutine that emits immutable `TraceRecord` values into a `SharedFlow` with a buffer (`tryEmit`, never suspends the owner). The debugger collects that flow; its screens (a list of packets, a time line of a call) read `TraceRecord` only.

## 5. Rust (runtime-rs, crate tpp-link)

A cargo feature `trace`, **off by default**, in the no_std core: with it off the trait method, the mask and every site do not exist.

```rust
/// One trace event (tracing-events.md): Copy, no heap, no borrow of the core's data.
#[cfg(feature = "trace")]
#[derive(Clone, Copy, Debug, Default)]
pub struct TraceEvent { pub code: u8, pub n: u32, pub now_ms: u64, pub my_nonce: u32, pub peer_nonce: u32, /* ... */ }

/// In Listener (feature "trace"): called inside the entry point, with no lock held; must not block.
#[cfg(feature = "trace")]
fn on_trace(&mut self, _e: &TraceEvent) {}
/// In Listener (feature "trace"): the groups wanted; 0 (the default) means none.
#[cfg(feature = "trace")]
fn trace_mask(&self) -> u8 { 0 }
```

The program layer gets `Options::trace(Arc<dyn TraceSink>)` with `trait TraceSink: Send + Sync { fn on_trace(&self, e: &TraceEvent, at: std::time::Instant); }` and stamps `at` before calling it; the actor's listener forwards to it.

## 6. Swift (runtime-swift)

Swift vendors the C core, so its hook is the C hook. A SwiftPM trait `Trace` (Package.swift has tools version 6.4) defines `TPP_LINK_TRACE=1` for the `CLink` target and turns on the Swift side; without the trait the default build is the C core with the option off.

```swift
/// One trace event, a plain value copied from the C struct; `atNanos` comes from the monotonic clock when the C callback runs.
public struct LinkTraceEvent: Sendable { public var code: LinkTraceCode; public var atNanos: UInt64; /* ... */ }
/// In LinkConfig: the closure runs on the engine actor inside the core call; it must not await or block.
public var trace: (@Sendable (LinkTraceEvent) -> Void)? ; public var traceMask: LinkTraceMask = [.session, .calls]
/// A helper: an AsyncStream with bufferingNewest, fed by a closure that only yields.
public func traces(buffering: Int) -> AsyncStream<LinkTraceEvent>
```
