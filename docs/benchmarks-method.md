# Link benchmarks: method

Part of the benchmark definition (benchmarks.md). Every benchmark program follows this file; a program that cannot follow a rule says so in its JSON (`notes`) and the cell is not compared. Nothing here has been run.

## 1. Release builds only, and the flags

The rule is "what a user gets from the toolchain's own release mode, with nothing tuned". A tuned build (LTO, PGO, a native CPU flag) is a different `variant` in the JSON and is never mixed with these. Every program checks its own build and exits with code 2 when it is not a release build, so a debug number cannot be written.

| Toolchain | Command and flags | The program's own check |
| --- | --- | --- |
| C and C++ (Bazel, host toolchain: Apple clang) | `bazelisk run -c opt <target> -- <args>`; Bazel's opt is `-O2 -DNDEBUG` with function and data sections; no `--config=asan`, `ubsan`, `fuzz`, `tidy` and not `--config=hermetic` (the hermetic LLVM is another compiler). The core with its defaults: counters on, streaming on, security off, trace off (`TPP_LINK_TRACE` 0). nanopb built the same way (`TPP_NANOPB_DIR`) | prints and records `__OPTIMIZE__`, `NDEBUG`, `__VERSION__` and the `-c` mode; exits 2 when the first is missing or the second is not set |
| Go | `go build` (no debug or release mode exists): no `-race`, no `-cover`, no `-gcflags=-N -l`, no `-tags`; `CGO_ENABLED=0`; `GOMAXPROCS` and `GOGC` left at their defaults and recorded | reads `runtime/debug.ReadBuildInfo` and exits 2 on `-race`, `-cover`, `-gcflags` or `-tags` |
| Rust | `cargo run --release` with the features of the program. The workspace has no `[profile.release]` (checked 2026-12-28), so this is Cargo's own: opt-level 3, no LTO, 16 codegen units, debug assertions off, overflow checks off, unwinding panics | `cfg!(debug_assertions)` is false, else exit 2; `rustc -vV` recorded |
| Swift | `swift build -c release`, then run the binary; whole-module optimisation (SwiftPM's release), Swift 6 language mode as Package.swift sets it; no `-Ounchecked`, no `-enforce-exclusivity=unchecked`. The vendored C core gets SwiftPM's flags for C (`swift build -c release -v` shows them; they are recorded) | a `#if DEBUG` build exits 2 |
| Kotlin on the JVM (Bazel, local JDK) | `bazelisk run -c opt <target> -- <args>` with the JVM flags `-Xms1g -Xmx1g` and everything else default (tiered JIT, G1); no `-Xint`, no `-Xcomp`, no `-ea`, no agent | records `java -version` and the VM flags actually used; exits 2 when assertions are enabled |

The code-size builds of section 7 use the flags there, not these.

## 2. Warm-up

Warm-up uses its own session and is discarded. Native programs (C, C++, Go, Rust, Swift): the larger of 2000 calls and 20 % of a run. Kotlin: at least 30000 calls and at least 5 s, so that the JIT has compiled the call path. Then the check, for every language: two consecutive windows of 1000 calls must give p50 within 10 % of each other; if not, up to 10 more windows are tried; if still not, `warm: false` and the entry is invalid. Go's garbage collector and the JVM's are not forced; they run as they would.

## 3. Runs and the statistic

A run is one fresh session (a new handshake) on the already warm process, `calls_per_run` calls (benchmarks-transports.md, section 5), 7 runs by the rule there (3 for the slowest cells). From each run the program takes the value of the number (a percentile, a rate); over the runs it reports the **median**, the **minimum** and the **maximum** of those values, and `spread_pct` = (max - min) / median x 100. Not mean and standard deviation: 7 values and heavy tails make them say little. `rtt_max_us` is the median over runs of each run's largest call; the single worst call of all runs is `rtt_worst_us`. When `spread_pct` of p50 is above 10 the entry is marked `noisy: true`, the cell is run once more, and the table prints the median of all the runs with the mark; nothing is dropped.

An optional `rtt_histogram_us` (log-linear buckets, 2 significant digits) is written with `--histogram`; case R always writes it.

## 4. The clock

Times are taken from the language's monotonic clock; all of these read the same Mach clock on macOS. The program records the clock's name, its resolution (the smallest positive difference between two reads, from 10^6 consecutive reads) and its cost (the mean of those reads). On Apple silicon the tick is about 41.7 ns, so one call of 10 us has a quantisation error of under 0.5 %, and an operation of 100 ns cannot be timed alone: `encode_ns` and `decode_ns` come from batches of 1000 operations timed together (at least 100 batches per run; the value is p50 of the batches divided by 1000).

| Language | Clock |
| --- | --- |
| C | `clock_gettime_nsec_np(CLOCK_UPTIME_RAW)` |
| C++ | `std::chrono::steady_clock` (the same source on libc++) |
| Go | `time.Now()` and `time.Since` (monotonic reading) |
| Kotlin | `System.nanoTime()` |
| Rust | `std::time::Instant` |
| Swift | `clock_gettime_nsec_np(CLOCK_UPTIME_RAW)` |

Link itself is given milliseconds (spec section 1: the core never reads a clock). The program supplies them from the same clock, rounded down, so that timers (ack timeout 400 ms) are on the grid the spec defines. A call's time is never taken from this millisecond clock.

## 5. What is recorded about the machine and the versions

All of this goes into the JSON (`machine`, `software`). A result without it is not a result.

- Machine: model identifier, chip name, performance and efficiency core counts, memory, macOS version and build, the kernel, power source (must be AC), Low Power Mode (must be off), thermal state before and after a cell (`pmset -g therm`; a run does not start under a thermal warning), the 1-minute load average at the start of a cell, and the clock's resolution and cost. No host name, user name or address is recorded: the operator gives a `host_label` such as `mac-1`.
- Baselines (benchmarks-transports.md, section 7): the library, its version and the generator in `software.baseline`, from the lock file or the module cache, never from memory.
- Software: the commit of `link` (this repository) and of each runtime repository used, with a `dirty` flag (a dirty tree is allowed only with `variant` naming it); the hash of `bench.binpb` and of `link.lock`; the compiler or VM and its version (Apple clang, Go, rustc and cargo, swiftc, java and Bazel); the flags actually passed; the payload library and its version (nanopb 0.4.9.3, protobuf-java, prost, google.golang.org/protobuf).
- Config: `unit_bytes`, `max_message`, `channels`, `max_calls`, `tx_slots`, `rx_slots`, `frag_window`, `stream_window`, `ack_timeout_ms`, `retries` and the transport facts, for both ends.

The operator runs the benchmark under `caffeinate -dimsu`, with no build, backup, Spotlight index or video call running, and with five seconds between cells. The Mac gives no core pinning; the number of cores is recorded because two processes of a pair share them.

## 6. Silence, and what runs besides

- No printing, logging or tracing in a handler or in a callback, and no output of any kind between the line `START` and the line `END` that the program writes around the measured phase; the JSON is written after `END`. A handler does what `EchoData` says: it returns what it got (`FeedItems` and `SinkItems` the same, with a sequence check that only compares integers).
- The periodic published reading (`PublishReading` on a period) is off in every case except R. R sets it to 250 ms, an acknowledged publish of 9 bytes from the device while the host makes the calls of E1; `reading_period_ms` is 0 in every other entry. R was added because a stall was seen with it (benchmarks.md, section 3); it is also the only case that counts calls over 100 ms.
- No other Link traffic in the measured phase: no PING, no second service, no subscribe. The `variant` is `plain`: tracing off, security off, counters on. The only other variants are `trace_off`, `trace_empty` and `trace_ring` of tracing-tests.md (T13), which set the tracing hook as their names say (compiled out, an empty hook, the ring of tracing-hooks.md) and change nothing else; they are run on `echo.12` and `echo.1024` on `memory` and on `thermo.publish`, and a row prints its variant.
- A cell runs alone: one pair, one transport, one case at a time.

## 7. Code size

Size is a delta, not an absolute: runtime and generated code are linked into different binaries in different languages, so the programs below are built and the sections subtracted. All four are built as in section 1 (release), with dead code stripped, except the embedded entry of the table below.

| Program | Contents |
| --- | --- |
| P0 | startup, the transport driver and the platform (clock, sockets), no Link |
| P1 | P0 plus Link and the `raw` echo: a raw `call` and a handler |
| P2 | P1 plus the generated service of `bench.proto` and the codec library it uses, calling `EchoData`, `FeedItems`, `SinkItems` and `PublishReading` through it |
| P3 | P0 plus the plain protobuf library encoding and decoding `EchoDataRequest` and `EchoDataResponse` |

Then `runtime_text_bytes` = text(P1) - text(P0); `generated_text_bytes` = text(P2) - text(P1) (this includes what the generator pulls in, the codec adapter, so it is reported again as `codec_text_bytes` = text(P3) - text(P0); the part of the generated layer that is not the codec is the difference of the two). What "text" is, and the build:

| Language | text is | Build |
| --- | --- | --- |
| C, C++ | the `__TEXT,__text` section of the linked Mach-O (`size -m`), dead-stripped (`-Wl,-dead_strip`), `-O2`; and the same programs for the embedded target as the project's own check: Cortex-M4, `-Os`, `size -B` text of the objects (runtime-cpp `tools/size_report.sh`, spec section 13), reported as a second entry with `target: cortex-m4` | Bazel `-c opt`; `--config=cortex_m4 --config=embedded` |
| Rust, Swift | `__TEXT,__text` of the linked binary (`size -m`) | release as in section 1; Rust `opt-level=3` |
| Go | `__TEXT,__text` of the binary; the Go runtime is in P0, so it cancels | `go build` |
| Kotlin | not text: the sum of the uncompressed sizes of the `.class` files that P1 and P2 add (`unzip -lv` on the jars of the library, the generated code and the codec adapter, protobuf-java as P3); `text_kind` is `jvm_class_bytes` and the table never puts it beside the others | Bazel |

## 8. Allocations per call

The program counts allocations in the measured phase of a run and divides by the calls; `alloc_method` says how, `null` says it could not.

| Language | How |
| --- | --- |
| C | the program interposes `malloc`, `calloc` and `realloc` (`__DATA,__interpose`) and counts calls; the core is expected to give 0 (`check_no_alloc.sh`) |
| C++ | the same, plus a replaced `operator new` |
| Go | `runtime.ReadMemStats` before and after the phase: `Mallocs` and `TotalAlloc` differences (never read inside the phase) |
| Rust | a counting `#[global_allocator]` around the system allocator: allocations and bytes |
| Swift | the `malloc_logger` hook of libmalloc, counted in a C shim; `null` if it cannot be installed |
| Kotlin | bytes only: the sum over threads of `com.sun.management.ThreadMXBean.getThreadAllocatedBytes` before and after; the JVM gives no count, so `allocs_per_call` is `null` and `alloc_bytes_per_call` is set |

Both ends are counted, each in its own process, and the table script adds them. A counter that itself allocates (a vector that grows) is allocated before the phase.
