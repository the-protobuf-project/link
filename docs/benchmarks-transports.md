# Link benchmarks: transports, pairs and the numbers taken

Part of the benchmark definition (benchmarks.md). Nothing here has been run.

## 1. The transports

| Id (`transport`) | What | Unit size (`unit_bytes`) | Facts Link sees | How it is set up |
| --- | --- | --- | --- | --- |
| `memory` | two links in one process joined by the memory driver, no bad link | 20, 244 and 1400 (three sweeps; 244 is the default cell) | all four | in the program |
| `udp` | UDP datagrams on 127.0.0.1, two processes | 1400 | boundaries | each runtime's UDP driver; each end binds a local port on 127.0.0.1 and sends to the other end's, as the starters do (`starter_device LOCAL_PORT REMOTE_PORT`) |
| `serial_pty` | a pseudo-terminal pair, two processes, raw mode, no baud limit | 244 (a stream binding: COBS and CRC on) | ordered | the device program makes the pty and prints `PTY /dev/ttysNNN` as its first line; the host opens that path |
| `mqtt` | MQTT 5 through the Go test broker (runtime-go `link/mqtt/internal/broker`), two processes plus the broker | 1100 (the Go default) | boundaries, integrity, ordered | `broker -addr 127.0.0.1:1883` prints `LISTENING`; topics `tpp/link/ID/from-device` and `to-device` (spec 4.7); the broker has no authentication and no TLS |
| `can_udp` | CAN over the UDP frame simulation: one CAN frame per datagram, no arbitration, no error state, no bus time | 244 | boundaries, ordered | Go `can.OpenUDP` and the C stack `link/platforms/stacks/can/udp` of runtime-cpp; classic frames; two processes |
| `bluetooth_fake` | the fake GATT port of a runtime, in one process | 20 | boundaries, integrity, ordered, reliable | only where a fake exists (section 2); every row says `fake` |
| `loopback_h2` | HTTP/2 without TLS on 127.0.0.1, one connection, for the baselines `grpc` and `connect` only (section 7.2); Link never runs on it | none | not Link's | the program starts the server and the client, two tasks or two processes, as its section says |

Every transport has a label that every table prints (benchmarks.md, section 6): `simulated`, `fake radio`, `board` or `host`. Two of these are weaker than they sound, and the tables say so: `serial_pty` has no line speed, so it measures the framing and the two process switches, not a UART; `can_udp` is a datagram carrying a frame, so it measures ISO-TP and the Link binding, not a bus. `bluetooth_fake` measures the code around a port that answers at once; it is never printed in the same table as a real radio, and its JSON has `fake: true`.

## 2. Which runtime has which transport

Read from the driver folders and the READMEs on 2026-12-28; the author of each program re-checks the cell before building it. "n/a" means no driver exists: the cell is printed "n/a", never 0 and never blank.

| Transport | C | C++ | Go | Kotlin | Rust | Swift |
| --- | --- | --- | --- | --- | --- | --- |
| `memory` | yes | yes | yes | yes | yes | yes |
| `udp` | yes | yes | yes | yes | yes | yes |
| `serial_pty` | yes | yes | yes | n/a | yes | n/a |
| `mqtt` | yes | yes | yes | yes | n/a | n/a |
| `can_udp` | yes | yes | yes | n/a | n/a | n/a |
| `bluetooth_fake` | yes (`drivers/bluetooth/test`) | yes | n/a (skeleton) | only if the test fake of `android/bluetooth/gatt` can be linked without Android | n/a | yes (`LinkTesting` FakeCentral) |
| layer `mqtt_plain` on `mqtt` (7.1) | n/a | n/a | yes (`streams/mqtt`) | n/a | yes (`streams` crate, feature `mqtt`) | n/a |
| layer `grpc` on `loopback_h2` (7.2) | n/a | n/a | yes | not possible (7.3) | yes (tonic) | n/a |
| layer `connect` on `loopback_h2` (7.2) | n/a | n/a | yes | not possible (7.3) | not possible (7.3) | n/a |

## 3. The pairs

A pair is a host (the caller of `EchoData` and `FeedItems`, the subscriber of `PublishReading`) and a device (the callee), each a process of one benchmark program.

1. Each runtime with itself: C-C, C++-C++, Go-Go, Kotlin-Kotlin, Rust-Rust, Swift-Swift, on every transport that it has. `memory` is one process; every other transport is two processes of the same program, `--role host` and `--role device`.
2. The C++ device with each host: C++ device with C, Go, Kotlin, Rust and Swift hosts, on every transport that both have (the C++ column above and the host's column). This is the pairing that exercises another runtime's generated code against the same device, so that a difference between two hosts is not a difference between two devices. `memory` has no cross pairs (one process).

The device of every cross pair is the C++ program of runtime-cpp with its nanopb codec. Both ends use the same layer (`gen` with `gen`, `raw` with `raw`).

## 4. The numbers taken in each cell

A cell is one case (benchmarks.md section 3) at one layer, on one transport and unit size, for one pair. Every number is a statistic over runs (benchmarks-method.md, section 3).

| Number (JSON name) | Definition |
| --- | --- |
| `rtt_p50_us`, `rtt_p90_us`, `rtt_p99_us`, `rtt_max_us` | Always taken and printed together (benchmarks.md, section 6, rule 3). Per call: the time from just before the call is made at the host (`gen`: before building the message; `raw`: before submitting the bytes) to just after its result is complete (`gen`: the decoded reply; `raw`: the reply bytes). Percentile = the value at index floor(n x p) of the sorted n times, as runtime-go's stall program does. Taken at `in_flight` 1 and, separately, at 8 (the 8-in-flight times include queueing and are not compared with the 1-in-flight ones). |
| `calls_per_s` | Calls completed in a run divided by the wall time of the run, at `in_flight` 1 and 8. For the acknowledged publish (T2): `messages_per_s`. |
| `payload_bytes_per_s` | (request data bytes + reply data bytes) x calls per second, at 1 and 8 in flight. For T1 to T3 the encoded bytes (they have no `data`). The table's payload Mbit/s and half round trip are derived from this and from `rtt_*_us` (benchmarks.md, section 3.1). |
| `tx_bytes_total`, `tx_units_total` (both ends) | Bytes and count of the units each process hands to its transport driver (`send`), in the measured phase only: DATA, ACK, HELLO and retransmitted packets, after the CRC trailer and the COBS frame, before any IP, UDP, TCP, MQTT or kernel header. |
| `wire_bytes_per_call`, `units_per_call` | (host + device `tx_bytes_total`) / calls, and the same for units; computed by the table script from the two JSON files of a pair (benchmarks-format.md, section 5, item 4; `units_per_call` and the `with_headers` figure are not printed by that version). `wire_bytes_with_headers_per_call` adds 28 per unit for `udp` (IPv4 + UDP) and nothing for `serial_pty`; it is null for `mqtt` (the broker's own packets and the second hop), `can_udp` and the fake, and the table prints "n/a". |
| `items_per_s`, `payload_bytes_per_s` for streams | `feed.*` and `sink.*`: the items of 20 stream calls of 1000 items each, divided by the wall time from the first request sent to the end of the last call; `first_item_us` (p50 over the 20 calls): request sent to first item delivered. Credit is the default `stream_window` 4, recorded. |
| `retransmits`, `would_block`, `sessions_lost` and the refusal counters (both ends) | The core's counters (spec 3.6, 13) at the end of the measured phase minus at its start. A clean transport must give 0 sessions lost and 0 retransmits; if not, the run is `valid: false` and is reported, not averaged. |

Closed loop: at 1 in flight the next call starts when the previous one is complete. At 8 in flight the program keeps 8 calls open and starts a new one as each ends; if the core answers WOULD_BLOCK the program waits for CAN_SEND and records the highest number really open (`in_flight_max_seen`). The table script flags a cell whose `in_flight_max_seen` is below 8.

## 5. How many calls

A pilot of 200 calls (not recorded, after the warm-up) gives p50 of the cell; then:

| Pilot p50 | Calls per run | Runs |
| --- | --- | --- |
| at most 5 ms | 10000 | 7 |
| above 5 ms, at most 100 ms | 1000 | 7 |
| above 100 ms | 1000 | 3 |

So the percentiles of a normal cell stand on at least 10000 calls (p99 on 100 calls above it), and a slow one, such as 1 KB over a real 115200 baud line (about 180 ms a call), on 1000. The rule is applied by the program and the numbers it used are in the JSON (`calls_per_run`, `runs`, `pilot_p50_us`). Streams: 20 stream calls per run, 7 runs.

## 6. Which cells are required

R = required, o = if the transport has it and time allows, - = not taken.

| Case | `memory` 244 | `memory` 20 and 1400 | `udp` | `serial_pty` | `mqtt` | `can_udp` | fake |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `thermo.*` | R | - | R | o | o | - | - |
| `echo.N` for every N of the list, at 1 in flight | R | o | R | R | R | R | o (12 only) |
| `echo.12` and `echo.1024` at 8 in flight | R | o | R | R | R | R | - |
| `feed.200`, `sink.200` | R | o | R | R | R | o | - |
| `feed.N`, `sink.N` for the other N of the list | R | - | o | - | - | - | - |
| `echo.12.reading250` | o | - | R | R | R | o | - |

Layers: every required case at `gen`, `raw` and (once per runtime, no transport) `codec`. `thermo.*` and the streams have no `raw` layer unless the runtime's raw API already carries stream items; if not, the cell says "n/a" for it.

Baselines (section 7): `mqtt_plain` is required for every `echo.N` of the list at 1 in flight beside each Link `mqtt` cell in Go, and on its own in Rust, which has no Link MQTT driver; `grpc` and `connect` are required on `loopback_h2` for every `echo.N` at 1 in flight and for `echo.12` and `echo.1024` at 8 in flight, where section 7.3 says the runtime can. No other case runs on a baseline.

## 7. Baselines outside Link

Two questions need a number that Link does not produce: what Link adds to plain MQTT, and what the usual backend stack costs for the same call on the same machine. Both are baselines of ours, measured by the same method (benchmarks-method.md) and written in the same JSON, with `layer` `mqtt_plain`, `grpc` or `connect`; nothing is taken from another project's page.

### 7.1 Plain MQTT of the runtimes (`mqtt_plain`)

Read on 2026-12-28 in the link worktrees of runtime-go (`streams/mqtt`) and runtime-rs (`streams/src/drivers/mqtt`, crate tpp-streams, feature `mqtt`). Both runtimes' MQTT 5 providers publish through a connection they dial and return after the broker's acknowledgement, and both frame the payload with the runtime-go version-1 frame, which is part of what a user of them gets and so is inside the number.

| Part | Definition |
| --- | --- |
| Broker | The same Go test broker as Link's `mqtt` cells (section 1), same address, no authentication, no TLS, started as benchmarks-run.md says. |
| Payload | The encoded `EchoDataRequest` with N data bytes (the sizes of benchmarks.md, section 3), encoded once before the clock starts: in Go as `streams.Encoded`, in Rust by the codec of the crate. The same bytes that Link carries as payload. |
| Flow | The host publishes on topic A. The device's subscriber receives it and publishes the same bytes on topic B. The host's subscriber receives the answer. The time runs from before the host's publish to after the answer is received, with the host's clock, as for a Link call. One at a time, as `in_flight` 1. |
| Topics and QoS | One stream with two subjects, `to-device` and `from-device`, under the prefix `tpp/bench`; QoS 1 on both, as Link's binding (one PUBLISH for each unit, QoS 1, runtime-go `link/mqtt/doc.go`). Recorded in `notes`. |
| Pairs | Go with Go, Rust with Rust. Link's own `mqtt` pairs stay as in section 3. Rust has no Link MQTT driver (section 2), so its `mqtt_plain` row has no Link row beside it, and the table says `n/a`. |
| Reading it | A `mqtt_plain` row and a Link `mqtt` row of the same N differ by what Link adds (its header and CRC, ACK packets, the call, its deadline and fragmentation at 1100 bytes) and by what the runtime's MQTT adds (its frame, its subscription machinery). It is the price of what Link gives, not a fault of either. A known stall (benchmarks.md, section 6) is printed on both. |

### 7.2 The backend comparison: gRPC and Connect on loopback

The same unary call, `EchoData` of `tpp.bench.v1.Bench` with the same two messages (benchmarks.md, section 2) and the same N, over HTTP/2 without TLS on 127.0.0.1, one connection, 1 and 8 calls in flight, the handler returning the bytes it got. Transport `loopback_h2`, label `host`. It is OUR measured baseline on one machine, in release builds as benchmarks-method.md, section 1. The generated code is the usual one of each stack; where a generator is not on disk the program hand-writes the service description and says so in `notes`. The JSON records the library, its version and the generator in `software.baseline`.

Link is for device links, gRPC is for networks between services. The baseline does not rank them: it shows what the same call costs on loopback where both can run, so that a backend reader sees an order of magnitude. It says nothing about a real network, where the network's own round trip dominates, and it is never printed in a table with a board.

Published numbers of companies for gRPC or Connect are cited only in benchmarks-references.md and only where the original page gives the number and the method. None has been read yet, so none is listed.

### 7.3 What is on disk, and what is left out

Checked on 2026-12-28 with `ls`; nothing was downloaded and nothing was built. Dependencies of these packages (golang.org/x/net and the rest) were not resolved: whoever builds the program tries it with the network off, and a missing one is reported there.

| Runtime | gRPC | Connect |
| --- | --- | --- |
| Go | `google.golang.org/grpc` in the module cache, v1.79.2 to v1.86.0 with zips; the link worktree of runtime-go requires v1.86.0. `protoc-gen-go-grpc` v1.6.2 is installed and in the cache | `connectrpc.com/connect` v1.20.0 in the module cache with its zip and `protoc-gen-connect-go` in the module (not installed, to be built from the cache); no module of the worktrees requires it yet |
| Rust | `tonic` 0.14.9 locked in the Cargo.lock of the runtime-rs link worktree (0.14.10 and 0.14.11 in `~/.cargo/registry`), `tonic-prost` 0.14.9, `prost` 0.14.6, `h2` 0.4.20, `hyper` 1.13.0, from the registry, not from the worktree's `vendor/`, which holds only `rumqttc` | none: no Connect crate in the registry or in the vendor folder. Left out |
| Kotlin | `grpc-api`, `grpc-protobuf`, `grpc-protobuf-lite` and `grpc-stub` 1.76.0 and 1.84.0 in `~/.m2`, but no transport (no netty, okhttp or in-process artifact), so no call can cross a socket. Left out | none on disk. Left out |

So the comparison is Go with both, Rust with gRPC only, and Kotlin not at all, until a transport and a Connect library are in a cache that the owner provides. This is named in every table that prints a `grpc` row, as `connect: n/a, no library on disk`.
