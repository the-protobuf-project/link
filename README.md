# link

[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

**One small message link between a device and anything else, over whatever wire they share.**

Describe the messages and calls in a `.proto`. The plugin writes typed code for
the device and for the phone or server, and Link carries it over UDP, a serial
line or Bluetooth. Link never looks inside a payload, and it adds only what the
transport is missing: framing, a checksum, order, or retries.

<p align="center">
  <img src="docs/assets/pipeline.svg" alt="A .proto goes through protoc-gen-link into typed code for C, C++ or Kotlin, and link carries its messages over UDP, serial or Bluetooth." width="900">
</p>

A `.proto` becomes typed C, C++ or Kotlin, and one link carries it over any of
the transports.

This repository is the source of truth: the specification, the test vectors every
runtime must pass, and the plugin. The code that runs is in the runtimes.

> **Status: draft, version 1.** Nothing is released, names can still change, and
> nothing has run on a real board or phone yet.

## What is here

| Path | What it is |
| --- | --- |
| [`docs/spec.md`](docs/spec.md) | The wire protocol. Enough on its own to write a runtime. |
| [`docs/api.md`](docs/api.md) | The C, C++ and Kotlin APIs, and how to add a transport. |
| [`docs/generator.md`](docs/generator.md) | How `protoc-gen-link` maps a service to ids, channels and code. |
| [`docs/vectors.md`](docs/vectors.md), [`vectors/`](vectors) | The test vectors and their format. |
| [`docs/interop.md`](docs/interop.md) | The test that runs two runtimes against each other. |
| [`docs/nanopb.md`](docs/nanopb.md) | From a proto to nanopb's messages and Link's codecs: the commands, the files, the builds and the sizes. |
| [`docs/benchmarks.md`](docs/benchmarks.md) | What is measured to see how good the generated code is, on which transports and with which method: the bench service, the cases, the JSON result format, the board programs, the baselines outside Link (plain MQTT, gRPC, Connect) (seven files, `benchmarks-*.md`; the last one lists public numbers of other projects, apart from ours). A definition; nothing has been run. The tables of the README are written by `tools/bench_tables`. |
| [`docs/tracing.md`](docs/tracing.md) | How a call or a publish is followed through both ends: one hook per runtime that receives typed events, how the records of the two ends are joined, what is never traced, the tests each runtime owes (six files, `tracing-*.md`); level 2, the trace context on the wire, is a proposal in `tracing-wire.md` that the user decides. A design; nothing has been built. |
| [`docs/updates/`](docs/updates/README.md) | Design of a firmware update capability above Link: the service, the device state machine, the platform interfaces, rollout, threats, tests. Design; the proto is in `updates/`. |
| [`updates/`](updates/README.md) | The proto, Link rules and lock of the firmware update service (`tpp.updates.v1.Updates`), and the vectors of its manifest, rollout and journal. No runtime code yet. |
| [`plugin/`](plugin) | `protoc-gen-link`, in Rust. |

| Runtime | Transports |
| --- | --- |
| [runtime-cpp](https://github.com/the-protobuf-project/runtime-cpp) (C and C++) | UDP, serial, in-memory, Bluetooth (the peripheral) |
| [runtime-kotlin](https://github.com/the-protobuf-project/runtime-kotlin) (Kotlin, Android) | UDP, in-memory, Bluetooth (the central) |
| [runtime-go](https://github.com/the-protobuf-project/runtime-go) (Go, `link/`; backends on macOS and Linux) | UDP, serial, in-memory; Bluetooth and CAN are skeletons. It passes every vector but the 189 that need security, and the interop tests against the C peer in both roles |

## Get it

The runtimes' tests look for this repository beside them, so clone them side by side:

```sh
mkdir embedded && cd embedded
git clone https://github.com/the-protobuf-project/link.git
git clone https://github.com/the-protobuf-project/runtime-cpp.git
git clone https://github.com/the-protobuf-project/runtime-kotlin.git
```

## Generate code

You need a Rust toolchain and `protoc`. The plugin has no other dependencies.

```sh
cd link/plugin
cargo build --release
protoc --plugin=protoc-gen-link=target/release/protoc-gen-link \
       -I proto --link_out=gen --link_opt=target=c+cpp,config=link.yaml,lock=link.lock \
       proto/acme/thermo/v1/thermo.proto
```

The targets are `c`, `cpp`, `kotlin` and `contract` (JSON). Commit `link.lock`: it
keeps the ids stable as the service grows. [plugin/README.md](plugin/README.md)
has every option and the kiln command.

## What Link promises

- **Acknowledged messages** arrive in order, at most once in a session. The sender
  learns the final status.
- **Best-effort messages** arrive once or not at all.
- **Calls** have a deadline, one reply and a status code, and can be cancelled.
- **Streaming calls** (spec 7.7) work in the C core, the C++ layer, the Kotlin runtime and the Go runtime, tested
  with the shared vectors and against each other (docs/interop.md section 8). The generator
  accepts streaming methods and writes them in the service API below.
- **Generated services** (`api=service`, docs/generator.md section 12): each service of a `.proto`
  becomes a typed service object in C, C++ and Kotlin, and several services (a general device
  service, your own, later an updates service) share one link, with one table written once for the
  run. Two names of one service that would be one name are refused when the files are generated.
  `api=flat` writes only the lower layer under them, and every generated name has a doc comment. A
  reply that the core cannot take for the moment is kept and sent later, by the Link in Kotlin and
  C++ and by the generated C service (built; generator.md 12.7, "Kept replies", and plugin/README.md, "The C service API").
- **The starter** (`examples/starter`, docs/generator.md 12.14) runs on both ends: a C device for a
  computer and as ESP32-S3 firmware (Bluetooth or UDP), and a Kotlin host and a Go host, tested against each other
  over UDP on loopback and in memory. The code runs end to end in the tests of the plugin and of
  both runtimes; the firmware has been compiled and never run on a board.
- **A small C core.** The code of the C core is held to 24,576 bytes on Cortex-M4 (GCC `-Os`, streaming on; 21,495 measured on 2026-12-27 at commit ae96e81 of runtime-cpp), and its
  stack to 576 bytes (532 measured). RISC-V code is larger, 28,545 bytes, with a proposed budget of 32,768. With the protected session the C core measures 25,705 bytes and 576 bytes of stack (2026-12-28); no budget is set for it (spec.md section 13).
- **It is not security yet.** The checksum finds accidents, not attackers. The spec defines an
  optional protected session (pre-shared key, Noise NNpsk0, section 10). The C, Kotlin, Go and Rust cores pass its
  vectors, and the interop harness of runtime-cpp runs protected pairs of all four. Nothing has had an independent review, and the design needs one before a product relies on it. Without it, use a
  transport that has security.

## Benchmarks

How good is the generated code, and what does a call cost on each transport? [`docs/benchmarks.md`](docs/benchmarks.md) defines what is measured: the same call through the generated layer, through the raw link and as plain protobuf, with plain MQTT, gRPC and Connect as baselines on the same machine. Public numbers of other projects are in [`docs/benchmarks-references.md`](docs/benchmarks-references.md), never beside ours: the boards and the methods differ.

The tables between the two marker lines are written by `tools/bench_tables` from the result files in `bench/results/` (every runtime and transport): typical (p50), p99 and max of a call, throughput, the generated code against the hand-written baseline, code size, and the machine or board, date and commit in each heading. No number is typed by hand. CAN is labelled *simulated*, a Bluetooth port on a computer *fake radio*, and a board number appears only from a run delivered by the board's owner. A known stall stays listed until it is fixed (`bench/known_issues.json`).

Run: `python3 -I -B tools/bench_tables README.md bench/results/*.json` writes the tables and the same line with `--check` fails when they differ from the JSON; the programs that make the JSON are in the runtimes, one command each ([`docs/benchmarks-run.md`](docs/benchmarks-run.md)).

<!-- bench-tables:begin -->
Generated by `tools/bench_tables` from the result JSON; edit the JSON and run it again, never this text.

Known issues, open:
- link#22, `mqtt`, devices c, cpp: about 1 % of the calls over MQTT took 200 to 400 ms with a C or C++ device; the fix is in progress, so the numbers of these cells show the stall: they are not filtered, averaged away or run again until they look better.

No result file yet: nothing has been measured, and no number is given until a run is delivered (benchmarks.md, section 6).

Board: no board run yet.

Labels: host = real software on one computer; simulated = CAN frames in UDP datagrams, no bus; fake radio = a Bluetooth port that answers at once, no radio; board = a run on the board, delivered by its owner.
<!-- bench-tables:end -->

## Check it

```sh
bazelisk test //...                                 # vectors, line limit, format, doc comments
node docs/assets/kit/render.ts docs/assets --check  # diagrams match their sources
cd plugin && cargo test                             # needs clang, protoc and runtime-cpp beside link
```

## License

[Apache 2.0](LICENSE)
