# Link benchmarks: where the programs live and how they run

Part of the benchmark definition (benchmarks.md). The programs are written later, each in the repository of its runtime, by the session that owns that repository. Nothing here has been run. What is not measured is in benchmarks.md, section 5.

## 1. One program for each runtime

Every program is one executable with the same switches (section 2) that can be the host, the device or both, at the layers `gen`, `raw` and `codec`, and writes the JSON of benchmarks-format.md. Its generated code comes from `examples/bench` of this repository, copied into the runtime as the starter's is (golden copies; the runtime's script checks them).

| Runtime | Place (proposed) | The one command |
| --- | --- | --- |
| C | runtime-cpp `link/benches/linkbench/`, target `bench_c` | `bazelisk run -c opt //link/benches/linkbench:bench_c -- ARGS` |
| C++ | the same folder, target `bench_cpp` | `bazelisk run -c opt //link/benches/linkbench:bench_cpp -- ARGS` |
| Go | runtime-go `link/examples/bench/cmd/linkbench` (the module `link/examples`, next to the starter's `cmd/starter_host`) | `(cd link/examples && go run ./bench/cmd/linkbench ARGS)` |
| Kotlin | runtime-kotlin `link/examples/bench`, target `linkbench`; the Android app for the phone in `android/bench` | `bazelisk run -c opt //link/examples/bench:linkbench -- ARGS` (JVM flags in benchmarks-method.md, section 1) |
| Rust | runtime-rs `link/examples/linkbench.rs` with the generated code in `link/examples/bench/` | `cargo run --release -p tpp-link --example linkbench --features "program memory udp serial protobuf" -- ARGS` |
| Swift | runtime-swift `link/bench/`, executable target `linkbench` (raw layer and codec only: Swift has no generated layer) | `swift run -c release linkbench ARGS` |

The C programs need nanopb: `--repo_env=TPP_NANOPB_DIR=PATH` on the command line or in the ignored `user.bazelrc` (docs/nanopb.md, section 5); nothing is downloaded. The MQTT broker is built from runtime-go as its README says, into a folder of the benchmark's own and not `/tmp`:

```
(cd link/mqtt/internal/broker && GOWORK=off go build -o BENCHDIR/broker .)
BENCHDIR/broker -addr 127.0.0.1:1883            # prints LISTENING 127.0.0.1:1883
```

## 2. The switches (all programs)

| Switch | Meaning |
| --- | --- |
| `--role host\|device\|both` | `both` only with `--transport memory` |
| `--transport` | `memory`, `udp`, `serial` (a pty or a tty), `mqtt`, `can` (UDP frames), `bluetooth_fake`, `loopback_h2` (the baselines only); the JSON names it as in the format (`serial_pty` for a pty) |
| `--bind ADDR`, `--addr ADDR` | UDP and CAN-over-UDP: the local and the remote `HOST:PORT` (CAN: the two ports as `LOCAL,PEER`); serial: the device path, or none for the device of a pty; MQTT: not used |
| `--broker URL`, `--device ID`, `--prefix P` | MQTT: `tcp://127.0.0.1:1883`, the device id (1 to 64 bytes of `A-Z a-z 0-9 . _ -`), the topic prefix (default `tpp/link`) |
| `--baud N` | serial on a real line; ignored on a pty |
| `--unit N` | the unit size; default per transport (benchmarks-transports.md, section 1); `memory` takes 20, 244, 1400 |
| `--case NAME\|all`, `--layer gen\|raw\|codec\|size\|mqtt_plain\|grpc\|connect` | repeatable; `all` is every required cell of benchmarks-transports.md section 6 that the program can run; the last three layers are the baselines of benchmarks-transports.md section 7 |
| `--sizes LIST` | the data lengths N of `echo.N`, `feed.N` and `sink.N`, comma separated, each 0 to 1024; default `8,12,128,200,1024`; recorded in `notes` when it is not the default |
| `--delivered-by LABEL` | board runs only: the label of the board's owner, written to `run.delivered_by` |
| `--in-flight N` | 1 or 8 |
| `--calls N\|auto`, `--runs N\|auto`, `--warmup N\|auto` | `auto` applies the rules of benchmarks-transports.md section 5 and benchmarks-method.md section 2 and is the default; a number overrides them and is recorded |
| `--reading-period-ms N` | 0 (default) or 250 (case R) |
| `--pair-id ID`, `--label NAME` | the join key; the operator's `host_label` |
| `--out FILE`, `--histogram` | the JSON file; add `rtt_histogram_us` |
| `--variant NAME` | default `plain`; anything else changes what the file means |

Lines on stdout, one each, nothing else: `READY` (a device, when its transport is up and it waits; a pty device first prints `PTY /dev/ttysNNN`), `START` and `END` around the measured phase of each cell (benchmarks-method.md, section 6), `WROTE FILE` at the end. Anything else goes to stderr. Exit codes: 0 every entry valid; 1 the program ran and at least one entry is invalid; 2 usage, or a build that is not a release build; 3 the transport could not be opened.

## 3. A pair on one machine

The device is started first and the host waits for `READY` (a harness reads the line; a person waits for it). The same program of two languages makes the C++-device pairs:

```
RESULTS=PATH/TO/link/bench/results            # the results folder of this repository (benchmarks-format.md, section 5)
# terminal 1: the C++ device on UDP
bazelisk run -c opt //link/benches/linkbench:bench_cpp -- --role device --transport udp \
    --bind 127.0.0.1:47000 --addr 127.0.0.1:47001 --pair-id p-0001 --label mac-1 --out $RESULTS/p-0001-device.json
# terminal 2: the Go host, one case, the generated layer
(cd link/examples && go run ./bench/cmd/linkbench --role host --transport udp \
    --bind 127.0.0.1:47001 --addr 127.0.0.1:47000 --case echo.200 --layer gen --pair-id p-0001 --label mac-1 \
    --out $RESULTS/p-0001-host.json)
```

The device program serves until the host closes the link, and then writes its file. A script that runs every cell of every pair is written later (`tools/bench_matrix.sh` in this repository, one line per cell, stopping at the first non-zero exit); until it exists a person or a session runs the commands above cell by cell. The tables are made by `tools/bench_tables` (benchmarks-format.md, section 5).

## 4. Checks before a cell counts

The program, not the operator, checks: the build is release (benchmarks-method.md, section 1); the machine facts of section 5 of that file can be read (else the entry says which are missing); the reply of every call equals what the layer requires (`EchoData` returns the bytes, `FeedItems` the sequence 0 to count - 1, `SinkItems` the count and the byte total); no session was lost; the counters are as the clean transport needs. Any failure makes the entry `valid: false` with the reason, and exit code 1.

## 5. The Benchmarks section of each README

Six READMEs carry a section `## Benchmarks`: the one of this repository, the one of runtime-cpp, of runtime-kotlin and of runtime-swift, and the one in the `link` folder of runtime-go and of runtime-rs. Each section has a hand-written part (a sentence of what it shows, the one line that runs the program, a link to benchmarks.md of this repository) and the generated block between the two marker lines of benchmarks-format.md, section 5. The tables come from the result files of `bench/results/` here, filtered to the runtime, and show typical (p50), p99 and max per transport, throughput, the generated code against the hand-written baseline, the code size, and the machine or board, the date and the commit. Nothing in the block is typed.

| README | `--runtime` | The one line of the hand-written part |
| --- | --- | --- |
| `README.md` of link (this repository) | none: every runtime and transport | `python3 -I -B tools/bench_tables README.md bench/results/*.json` |
| `README.md` of runtime-cpp | `c,cpp` | the C and C++ commands of section 1 |
| `README.md` of runtime-kotlin | `kotlin` | the Kotlin command of section 1 |
| `README.md` of runtime-swift | `swift` | the Swift command of section 1 |
| `link/README.md` of runtime-go | `go` | the Go command of section 1 |
| `link/README.md` of runtime-rs | `rust` | the Rust command of section 1 |

From the other repository: `python3 -I -B PATH/TO/link/tools/bench_tables --runtime go link/README.md PATH/TO/link/bench/results/*.json`, and the same with `--check` in its CI. Each of those READMEs is in another repository, so it is written by the owner of that repository; this repository gives the rule and the script, and writes only its own. A chart is an SVG from the brand kit that another agent draws from the JSON; the script writes none.
