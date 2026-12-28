# Link call tracing: the tests each runtime owes

Part of the level 1 design (tracing.md). Written before any code; the names are proposals. A test that cannot run in a runtime (no clock, no SDK) is said so in that runtime's README, not skipped silently.

## 1. The tests

| # | Test | What it proves |
| --- | --- | --- |
| T1 | **Off is identical.** Compile the core with the option off at the commit before the sites and at the commit with them (C: `TPP_LINK_TRACE=0`; Rust: no feature `trace`; Swift: no trait); compare the code (C: `.text` of each object and `size` of the library; Rust: `cargo asm` of a fixed set of functions or the size of a release build of the example) | zero cost when compiled out (tracing.md, section 3) |
| T2 | **No allocation when on.** Run the scenarios of T4 with the allocator replaced by one that fails the test on any call (C: `-Wl,--wrap=malloc` or a counting hook; Go: `testing.AllocsPerRun` equals the run without a tracer for the core's path; Rust: a counting global allocator; Kotlin: allocation counter of the benchmark; Swift: `malloc_zone` statistics around the core call) | rule 4 of tracing-hooks.md |
| T3 | **In the guard.** A hook that calls into the link gets BAD_STATE (C), ErrBadState (Go), the equivalent in Kotlin, Rust and Swift, and the core is not damaged: the next event still comes | rule 2 |
| T4 | **The scenarios.** Run each row of the table of tracing-events.md section 3 over two links in memory with a deterministic loss script and a fake clock; compare the sequence of codes, `status`, `side`, `channel`, `kind`, `call_id`, `seq` and `aux` of both ends with a golden file. The golden files are written once, in this repository (`tests/trace/golden/*.jsonl`, one per scenario, a field list that leaves out `at_ns` and `now_ms`), and every runtime reads the same files, as the plugin cases share theirs. The scenario "first packet of the REQUEST lost, then the session lost at the next retry" is in the set and is the advisor's required vector | order and fields, the key rule of tracing.md section 2, DONE before SESSION_LOST |
| T5 | **No payload, no key.** Send payloads of a recognisable pattern (a run of 0xA5) and a protected session; read every event of every scenario; the event type has no pointer, string or byte-array field (a compile-time or reflection check); the adapters' attributes and the log lines are scanned for the pattern; no event of a protected session has a counter, tag or key byte | tracing.md section 4 |
| T6 | **Mask.** Mask 0 or no hook: the hook is never called (a counter), in every runtime. Default mask: no PKT_ or item events. PACKETS on: one PKT_OUT for each unit the transport got and one PKT_IN for each unit received, in step with the counters PACKETS_OUT and PACKETS_IN of api.md section 2 | mask and packet events |
| T7 | **Numbering and loss.** Events carry `n` without a gap when nothing is lost; a ring of 8 under 100 events delivers the newest 8 and its drop counter plus the gap in `n` equals 92 | drop rule of tracing-hooks.md |
| T8 | **The two ends join.** Two links of one runtime, then the C++ device with each host runtime (the pairs of benchmarks-transports.md), over memory and UDP with 5 % loss: write both ends' log lines, run `tools/trace_join.py`; every call and publish joins (`unmatched` empty), the retransmissions of the caller's side equal the sum seen at the callee's PKT_IN duplicates | the join rules of tracing.md section 2 |
| T9 | **A slow hook does not slow the engine through the provided consumers.** Start the adapter (Go, Rust) or `traceFlow` (Kotlin) with the worker stopped; run 100,000 echo calls on memory; they finish, within 20 % of the time with no tracer, the drop counter equals what did not fit, and no call fails | rule 3 |
| T10 | **Dependencies.** `go list -deps` of `link` and `link/trace` has no telemetry or observability package; `cargo tree -p tpp-link --features trace` has no `tpp-telemetry`; the Gradle core module has no coroutines and no new library; the Swift package has no new dependency. The adapter module (Go) and crate (Rust) build and test on their own | neither telemetry becomes a dependency of a core |
| T11 | **The adapters.** Go and Rust: a fake Observer that records `Start`, `add_event`, `set_attribute` and `Finish`: the outcomes of the table of tracing-adapters.md sections 1 and 2; the same `link.call.key` at both ends of one call; every operation finished when the session is lost or the adapter closes; the span's start is the START event's time, not the worker's | adapters |
| T12 | **Clock offset.** Run T8 with a skew of one hour added to one end's `at_ns` and a one-way delay twice the other (a fake transport that delays); the join tool's offset is within the estimate's own uncertainty and says so; with symmetric delay the error is below one tick of the coarser clock | tracing.md section 2, the warning about unequal ways |
| T13 | **Cost.** The cases of benchmarks.md (`echo.12` and `echo.1024` on memory, `thermo.publish`) with `variant` `trace_off`, `trace_empty` and `trace_ring`; the numbers of tracing.md section 3 are checked and the result recorded in `bench/results/`. C also reports the `.text` delta of option on (`tools/size_report.sh` with a second config) and the stack of one event. A missed budget is reported to the user, not hidden | cost budget |

## 2. What each runtime owes

| Test | C | C++ | Go | Kotlin | Rust | Swift |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | yes (`tools/check_trace_off.sh`) | the same objects | build-size only (no option: a nil check) | build-size only (null check) | yes (feature off) | yes (trait off) |
| T2 | yes | yes | yes | yes (bytes) | yes | yes |
| T3 | yes | yes | yes | yes | yes | yes |
| T4 | yes, as the reference | yes | yes | yes | yes | yes (the C core's sequence, through the Swift hook) |
| T5 | yes | yes | yes | yes | yes | yes |
| T6, T7 | yes | yes | yes | yes | yes | yes |
| T8 | yes | yes (the device) | yes | yes | yes | yes |
| T9 | the ring only (`trace_ring.h` full, no waiting) | the same | adapter | `traceFlow` | adapter | `traces(buffering:)` |
| T10 | no new file in the core's include list | no | yes | yes | yes | yes |
| T11 | not applicable | not applicable | yes | not applicable | yes | not applicable |
| T12, T13 | yes (T13 on the Mac and, when a board is available, on the ESP32-S3; no board is used in this design) | yes | yes | yes (JVM warm-up as benchmarks-method.md) | yes | yes |

Not covered by any test above, and said so: the cost of a user's own hook; the behaviour of an OpenTelemetry SDK's exporter; a real Android debugger screen (it reads `TraceRecord`, which T4 and T5 cover, and is tested in the debugger repository); and the level 2 proposal, which has no code.
