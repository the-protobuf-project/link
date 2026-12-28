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

Two of these are weaker than they sound, and the tables say so: `serial_pty` has no line speed, so it measures the framing and the two process switches, not a UART; `can_udp` is a datagram carrying a frame, so it measures ISO-TP and the Link binding, not a bus. `bluetooth_fake` measures the code around a port that answers at once; it is never printed in the same table as a real radio, and its JSON has `fake: true`.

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

## 3. The pairs

A pair is a host (the caller of `EchoData` and `FeedItems`, the subscriber of `PublishReading`) and a device (the callee), each a process of one benchmark program.

1. Each runtime with itself: C-C, C++-C++, Go-Go, Kotlin-Kotlin, Rust-Rust, Swift-Swift, on every transport that it has. `memory` is one process; every other transport is two processes of the same program, `--role host` and `--role device`.
2. The C++ device with each host: C++ device with C, Go, Kotlin, Rust and Swift hosts, on every transport that both have (the C++ column above and the host's column). This is the pairing that exercises another runtime's generated code against the same device, so that a difference between two hosts is not a difference between two devices. `memory` has no cross pairs (one process).

The device of every cross pair is the C++ program of runtime-cpp with its nanopb codec. Both ends use the same layer (`gen` with `gen`, `raw` with `raw`).

## 4. The numbers taken in each cell

A cell is one case (benchmarks.md section 3) at one layer, on one transport and unit size, for one pair. Every number is a statistic over runs (benchmarks-method.md, section 3).

| Number (JSON name) | Definition |
| --- | --- |
| `rtt_p50_us`, `rtt_p90_us`, `rtt_p99_us`, `rtt_max_us` | Per call: the time from just before the call is made at the host (`gen`: before building the message; `raw`: before submitting the bytes) to just after its result is complete (`gen`: the decoded reply; `raw`: the reply bytes). Percentile = the value at index floor(n x p) of the sorted n times, as runtime-go's stall program does. Taken at `in_flight` 1 and, separately, at 8 (the 8-in-flight times include queueing and are not compared with the 1-in-flight ones). |
| `calls_per_s` | Calls completed in a run divided by the wall time of the run, at `in_flight` 1 and 8. For the acknowledged publish (T2): `messages_per_s`. |
| `payload_bytes_per_s` | (request data bytes + reply data bytes) x calls per second, at 1 and 8 in flight. For T1 to T3 the encoded bytes (they have no `data`). |
| `tx_bytes_total`, `tx_units_total` (both ends) | Bytes and count of the units each process hands to its transport driver (`send`), in the measured phase only: DATA, ACK, HELLO and retransmitted packets, after the CRC trailer and the COBS frame, before any IP, UDP, TCP, MQTT or kernel header. |
| `wire_bytes_per_call`, `units_per_call` | (host + device `tx_bytes_total`) / calls, and the same for units; computed by the table script from the two JSON files of a pair. `wire_bytes_with_headers_per_call` adds 28 per unit for `udp` (IPv4 + UDP) and nothing for `serial_pty`; it is null for `mqtt` (the broker's own packets and the second hop), `can_udp` and the fake, and the table prints "n/a". |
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
| `echo.s`, `echo.m`, `echo.l` at 1 and 8 in flight | R | o | R | R | R | R | o (s only) |
| `feed.m`, `sink.m` | R | o | R | R | R | o | - |
| `feed.s`, `feed.l`, `sink.s`, `sink.l` | R | - | o | - | - | - | - |
| `echo.s.reading250` | o | - | R | R | R | o | - |

Layers: every required case at `gen`, `raw` and (once per runtime, no transport) `codec`. `thermo.*` and the streams have no `raw` layer unless the runtime's raw API already carries stream items; if not, the cell says "n/a" for it.
