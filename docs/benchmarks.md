# Link benchmarks: what is measured

Status: a definition, written before any benchmark program exists (2026-12-28). Nothing here has been run, no number below is a result, and the programs and the table script are written later by other sessions (the bench proto is in `examples/bench`, written 2026-12-28). A change to what is measured is a change to these files first.

The aim of the project owner is "an idea of how good the generated code is". The answer has to be a difference that a reader can see: the same call through the generated layer, through the raw link without it, and as plain protobuf alone, on the same transport, in the same units. Everything below serves that one comparison; it is not a ranking of languages.

| File | What it defines |
| --- | --- |
| [benchmarks.md](benchmarks.md) | This file: the runtimes, the bench service, the cases, the baselines, what is not measured |
| [benchmarks-transports.md](benchmarks-transports.md) | The transports, the pairs, the numbers taken for each case, how many calls |
| [benchmarks-method.md](benchmarks-method.md) | Release flags, warm-up, runs and spread, the clocks, what is recorded about the machine |
| [benchmarks-format.md](benchmarks-format.md) | The one JSON result format and the table script |
| [benchmarks-boards.md](benchmarks-boards.md) | The board programs for an ESP32-S3, run by someone else |
| [benchmarks-run.md](benchmarks-run.md) | Where each program lives and the one command that runs it |

## 1. The runtimes and their generated layers

| Runtime | Generated layer (generator.md) | Payload codec | Toolchain on the Mac |
| --- | --- | --- | --- |
| C (runtime-cpp, core and generated C) | `target=c`, api=service: `*.service.c`, `*.link.c`, `link.table.c` | nanopb 0.4.9.3 (docs/nanopb.md) | Apple clang, Bazel |
| C++ (runtime-cpp, C++20 on the C core) | `target=cpp`: `*.service.hpp`, `*.link.hpp` | nanopb through `tpp/link/nanopb.hpp` | Apple clang, Bazel |
| Go (runtime-go `link`) | `target=go` (12.15) | google.golang.org/protobuf | the Go of go.work |
| Kotlin (runtime-kotlin `link`) | `target=kotlin` | protobuf-java through `link/adapters/protobuf` | local JDK, Bazel |
| Rust (runtime-rs `link`, crate tpp-link) | `target=rust` (12.16) | prost | rustc of the workspace |
| Swift (runtime-swift `link`) | none: **the plugin has no Swift target** (plugin README, generator.md 2.3), so there is no generated layer to measure | none in the package | swift of Package.swift |

Swift is therefore measured at the raw layer only (section 4); its generated column is "n/a, no generator", never 0. The Swift runtime vendors the C core and builds it itself (Package.swift), so its core numbers follow the C core's code with SwiftPM's flags, which the result records.

## 2. The bench service

The proto is in `examples/bench/`, laid out like `examples/starter`: `proto/tpp/bench/v1/bench.proto`, `link.yaml`, `link.lock`, the descriptor set `bench.binpb`, `BUILD.bazel`. The names and numbers below are the contract between that proto and every benchmark program, and they are the ones the proto has now: the first draft of this file named the methods `Echo`, `Feed`, `Sink` and `Reading` and the messages `EchoRequest`, `FeedItem`, `SinkItem` and so on, and `kiln -D warnings` refused those names (`core::0136::verb-noun`, `core::0136::request-message-name`, `core::0136::response-message-name`), so the proto and this file changed together. The ids did not change: the bytewise order of the new names is the order of the old ones.

Package `tpp.bench.v1`, service `Bench`. The generator numbers new entries in the bytewise order of the full name (generator.md 4.2), so a first run gives:

| Method | Full name | Kind | Channel | Id | Request | Reply |
| --- | --- | --- | --- | --- | --- | --- |
| EchoData | `tpp.bench.v1.Bench.EchoData` | call, host to device, deadline 8000 ms | 2 | 32 | `EchoDataRequest` | `EchoDataResponse` |
| FeedItems | `tpp.bench.v1.Bench.FeedItems` | server stream, deadline 60000 ms | 3 | 33 | `FeedItemsRequest` | stream of `FeedItemsResponse` |
| PublishReading | `tpp.bench.v1.Bench.PublishReading` | topic, device to host, acknowledged | 1 | 34 | `PublishReadingRequest` | `PublishReadingResponse` (no fields, never sent) |
| SinkItems | `tpp.bench.v1.Bench.SinkItems` | client stream, deadline 60000 ms | 4 | 35 | stream of `SinkItemsRequest` | `SinkItemsResponse` |

The owner asked for one unary echo of bytes, one server stream and one client stream. `PublishReading` is added by this definition for the periodic reading of section 3 (case R); it is not part of the three.

| Message | Fields (number, type, bound) |
| --- | --- |
| `EchoDataRequest`, `EchoDataResponse` | `1 bytes data`, max_len 1024 |
| `FeedItemsRequest` | `1 int32 count` (1..100000), `2 int32 data_len` (0..1024) |
| `FeedItemsResponse`, `SinkItemsRequest` | `1 sfixed32 seq`, `2 bytes data` (max_len 1024) |
| `SinkItemsResponse` | `1 int32 count`, `2 int64 bytes` |
| `PublishReadingRequest` | `1 sfixed64 counter` (9 bytes encoded, as the 8 raw bytes of the stall workload plus a tag) |

The first draft had `uint32`, `fixed32`, `uint64` and `fixed64`; `core::0141::forbidden-types` refuses them, and `int32`, `sfixed32`, `int64` and `sfixed64` encode to the same number of bytes for the values used (a `count` of 100000 is 3 bytes either way, a `seq` and a `counter` are 4 and 8 bytes). The largest encoded messages, from the generator's contract file: `EchoDataRequest` and `EchoDataResponse` 1027, `FeedItemsRequest` 7, `FeedItemsResponse` and `SinkItemsRequest` 1032, `SinkItemsResponse` 22, `PublishReadingRequest` 9.

`link.yaml`: `version: v1`, `max_message: 1536` (the starter's 256 is too small: a 1 KB echo is 1027 bytes encoded; the spec default 1024 is too small too), rules as in the table. The benchmark programs configure `channels: 5`, `max_calls: 8`, `tx_slots: 4`, `rx_slots: 4`, `stream_window: 4` (the spec default) and record all of them (benchmarks-format.md, `config`).

## 3. The cases

A case names a message size and a way of calling. Data sizes are the length of `data`; the encoded size is what the program prints in `request_bytes`.

| Case | What | Data bytes | Encoded request (bytes) |
| --- | --- | --- | --- |
| T1 `thermo.configure` | the starter's `ConfigureReporting` call, interval 1 s | none | 4 |
| T2 `thermo.publish` | the starter's `PublishReading`, acknowledged, reading 2150 and uptime 1234 s | none | 10 |
| T3 `thermo.replay` | the starter's `ReplayReadings` with count 60, a server stream | none | 2 (request), 10 per item |
| E1 `echo.s` | `EchoData`, small | 10 | 12 |
| E2 `echo.m` | `EchoData`, medium | 200 | 203 |
| E3 `echo.l` | `EchoData`, large | 1024 | 1027 |
| F `feed.s`, `feed.m`, `feed.l` | `FeedItems` with count 1000 | 10, 200, 1024 | 17, 208, 1032 per item |
| K `sink.s`, `sink.m`, `sink.l` | `SinkItems` with 1000 items | 10, 200, 1024 | 17, 208, 1032 per item |
| R `echo.s.reading250` | E1 while the device publishes `PublishReading` every 250 ms | 10 | 12 and 9 |

T1 to T3 are the small case: the starter's service, whose handlers each runtime's starter already has (the bench program carries its own copy of those handlers, not the starter binary). The encoded sizes are worked by hand (tag, length prefix, value); the program's printed size is the one that counts.

Case R exists because a stall was seen: the Go test of the MQTT binding (`link/mqtt/stall_test.go`, `link/internal/stall` of runtime-go) found calls above 100 ms while the other end published an acknowledged reading on a period. Every other case runs with the periodic reading off (benchmarks-method.md, section 6). R also counts the calls over 100 ms (`over_100ms`) and lists them (`slow_calls`).

## 4. The layers: what each case is compared with

Each case runs at three layers, on the same transport, config and unit size. The layer is the last part of a case name: `echo.m.gen`, `echo.m.raw`, `echo.m.codec`.

| Layer | What runs | It answers |
| --- | --- | --- |
| `gen` | The generated typed API: build the message, `encode`, send, `decode` on the other end, handler, `encode`, `decode` at the caller | the cost of what a user writes |
| `raw` | The same call through the lower layer with bytes that were encoded once, before the clock starts: C `tpp_link_call` and `on_request`, C++ untyped `LinkBase`, Go `link.Call[[]byte,[]byte]`, Kotlin `Link.call` on bytes, Rust and Swift the byte call; the same ids, channels and deadlines; the handler returns what it got | the link without the generated layer |
| `codec` | No link: encode and decode of the same message with the plain protobuf library of the table in section 1, in a loop | the codec alone |

What is taken at each layer:

| Number | `gen` | `raw` | `codec` |
| --- | --- | --- | --- |
| `encode_ns`, `decode_ns` (per operation, batches of 1000, benchmarks-method.md section 4) | the generated functions `encode` and `decode` of the message | not taken | the library called directly |
| a whole call (RTT percentiles, calls per second; benchmarks-transports.md) | yes | yes | not taken |
| allocations per call | yes | yes | per encode and decode |
| code size | `generated_text_bytes` and `runtime_text_bytes` | `runtime_text_bytes` | `codec_text_bytes` |

The cost of the generated layer is read as differences, which the table script (benchmarks-format.md, section 5) computes and prints with the inputs next to them: `gen_minus_raw_us` = p50 of `gen` minus p50 of `raw`; `codec_ns` = encode plus decode of `codec`; `wrapper_us` = `gen_minus_raw_us` minus `codec_ns` (what dispatch and typing cost beyond the codec; it can come out below 0 within the noise, and is then printed as such, not clipped).

Allocations: the C core allocates nothing (runtime-cpp `tools/check_no_alloc.sh` checks it), so C and C++ are expected to give 0 at every layer; a number above 0 there is a finding to report, not to hide. Code size and its method are in benchmarks-method.md, section 7.

## 5. What is not measured

- Energy, battery, and the heap or stack use of a host (a device's heap and stack use come only from the board programs, benchmarks-boards.md).
- A lossy or reordering link: the bad-link profiles of the soak tests are tests, not benchmarks; a benchmark that lost a unit is invalid (`valid: false`).
- Protected sessions (spec section 10): no case runs with security on until the security review that spec section 10.8 asks for has happened; a later variant name is reserved in `variant`.
- The time to OPEN (the handshake), process start and the first call: warm-up covers them and nothing reports them.
- A real BLE or WiFi radio, a real CAN controller or a phone, except in the board programs, where someone else runs them. A fake Bluetooth port is not Bluetooth (benchmarks-transports.md, section 2).
- Latency under overload: every case is a closed loop (the next call starts when one ends, or a fixed number are in flight), so p99 under a rate that the system cannot serve is not measured; case R is the one open-loop part, and only for the reading.
- Other message sizes, other unit sizes than those named, and hubs with several services on one link.
- Swift's generated layer (there is none), and the existing core benchmark of runtime-cpp (`link/benches`: a publish loop on the core in one thread, one Markdown table). That program stays as it is; it is not comparable with these numbers and writes no JSON until someone changes it.
