# Starter: the Thermometer service

A small API for a thermometer on a device, written so that `kiln -D warnings` passes with no rule turned off. It is the
starting point for a new Link service: copy the folder and rename the package.

| File | What it is |
| --- | --- |
| `proto/acme/thermo/v1/thermo.proto` | The service `acme.thermo.v1.Thermometer` and its messages (proto3) |
| `link.yaml` | The Link rules: which method is a topic, a call or a stream, channels and deadlines |
| `thermo.binpb` | The serialized descriptor set of the proto (with its imports), for tests of other modules; see "The descriptor set" |
| `BUILD.bazel` | Exports `thermo.binpb` to other Bazel modules as `@tpp_link//examples/starter:thermo.binpb` |
| `link.lock` | Not committed: the first run of the generator writes it (see "Generate code") |

## The service

| Method | Request | Reply | Kind | Direction |
| --- | --- | --- | --- | --- |
| `PublishReading` | `PublishReadingRequest` | `PublishReadingResponse` (no fields, never sent) | topic | device to host |
| `ConfigureReporting` | `ConfigureReportingRequest` | `ConfigureReportingResponse` | call | host to device |
| `ReplayReadings` | `ReplayReadingsRequest` | stream of `ReplayReadingsResponse` | server stream | host to device |

Every message has a largest encoded size: no string, bytes, repeated or map field. A published reading is at most 30 bytes.

<p align="center">
  <img src="../../docs/assets/starter-roles.svg" alt="The device publishes readings to the host; the host calls ConfigureReporting on the device and replays its stored readings as a server stream." width="900">
</p>

## Lint it

```sh
cd examples/starter
kiln -D warnings -I proto proto        # kiln v0.4.5; exit code 0 means no problem
```

kiln has `buf/validate/validate.proto` and `google/api/*.proto` built in. protoc and buf need the real files on the
include path (the buf.build/bufbuild/protovalidate and buf.build/googleapis/googleapis modules).

## Generate code

The plugin is in `plugin/` of this repository (`cd plugin && cargo build --release` makes `target/release/protoc-gen-link`; see
`plugin/README.md`). The service API of the three languages, from this proto and this `link.yaml`, with kiln:

```sh
cd examples/starter
PATH=<the plugin's target/release>:$PATH kiln --emit=link=gen -I proto \
    -C link.target=c+cpp+kotlin+contract -C link.api=service -C link.config=link.yaml -C link.lock=link.lock proto
```

or with protoc, which needs the real `buf/validate` and `google/api` protos on its include path (the same two modules as for
linting):

```sh
protoc --plugin=protoc-gen-link=<the plugin>/target/release/protoc-gen-link -I proto -I <the include path of the two modules> \
    --link_out=gen --link_opt=target=c+cpp+kotlin+contract,api=service,config=link.yaml,lock=link.lock \
    proto/acme/thermo/v1/thermo.proto
```

`api=service` is the default of the plugin; it is written here so that the command does not depend on it, and `api=flat` gives
only the lower layer (docs/generator.md 2.3). The output directory `gen` has 13 files:

| Target | Files |
| --- | --- |
| c | `acme/thermo/v1/thermo.service.h` and `.c` (the service API), `acme/thermo/v1/thermo.link.h` and `.c` (the flat layer under it), `link.table.h` and `link.table.c` (the numbers of the whole link) |
| cpp | `acme/thermo/v1/thermo.service.hpp`, `acme/thermo/v1/thermo.link.hpp`, `link.table.hpp` |
| kotlin | `acme/thermo/v1/link/ThermometerLink.kt`, `link/LinkTable.kt` |
| contract | `acme/thermo/v1/thermo.link.json` |
| nanopb | `acme/thermo/v1/thermo.options`: the options file that nanopb reads (the starter's has only comments: no string, bytes or repeated field). Add `nanopb` to the target to get it; [`docs/nanopb.md`](../../docs/nanopb.md) says how it is used |
| lock | `link.lock`: the ids 32 (`ConfigureReporting`), 33 (`PublishReading`) and 34 (`ReplayReadings`) |

Copy `gen/link.lock` to `link.lock` next to `link.yaml` and commit it: later runs read it, and it keeps the ids (docs/generator.md 4).
The file names of the table unit come from the key `table:` of `link.yaml`; this starter has none, so the default `link` is used.
The golden case `starter` of the plugin (`plugin/tests/cases/starter`) is generated from these two files, and a test
(`plugin/tests/starter.rs`) fails when its copies of the proto or of `link.yaml` differ from this folder, so the files above are
the golden files of that case, byte for byte. A second service in the same run, and the use of the generated code on a device and
on a host, are in docs/generator.md 12.11.

## The descriptor set

`thermo.binpb` is a `google.protobuf.FileDescriptorSet` of the proto, imports included, written by protoc 37.0 with this command, run
in this folder (the two stand-in files for `google/api` and `buf/validate` are the ones the plugin tests use, so nothing is
fetched):

```sh
protoc --include_imports --descriptor_set_out=thermo.binpb -I proto -I ../../plugin/tests/common proto/acme/thermo/v1/thermo.proto
```

`tools/check_starter_descriptor.sh` runs the same command into a temporary folder and compares the bytes with the committed file
(exit 1 on a difference, and 2 when protoc is not version 37.0; `PROTOC=<path>` picks another binary); `--write` rewrites the file.
Run it after every change of `proto/`. It is a script and not a Bazel test because protoc is neither a dependency of this
repository's Bazel module nor on the PATH of a sandboxed test, and a test that skipped without protoc would check nothing. Only the
messages of `acme/thermo/v1/thermo.proto` mean anything in the file: the other files in it are the stand-ins and the standard
protos.

The file exists for runtime-kotlin, whose starter host builds the same messages by hand (`Schema.kt`) and has a test that compares
them with this file; the host could load this file instead of building them, which it does not do for now.

## Why the proto looks the way it does

The lint rules ask for a web API; Link has none. These are the shapes that follow, and how to read them.

- **Topic reply.** AIP-136 wants a named `...Response`, so `PublishReading` replies `PublishReadingResponse`, an empty
  message. The generator accepts a topic whose reply is
  `google.protobuf.Empty` or any message with no fields (docs/generator.md 2.4, decision 10.7), so
  `PublishReadingResponse` is fine; it never makes a method a topic by itself, so `link.yaml` says `kind: topic`. The reply
  is never sent on the wire.
- **Streaming.** `ReplayReadings` is a server stream: the generator accepts streaming methods, gives each shape its own kind
  and wants a stream to have a channel of its own, which `link.yaml` sets (docs/generator.md 12.3).
- **`google.api.http`.** AIP-127 asks for an HTTP binding on every method. They are never served; Link ignores them.
- **Names.** AIP-136 asks for verb and noun, `Request` and `Response` suffixes; AIP-134 reads `Set` as `Update`, so the
  interval call is `ConfigureReporting`.
- **Time.** AIP-142 (`core::0142::time-field-type`) refuses an int32 named `interval_ms` or `uptime_seconds`, so times
  are `google.protobuf.Duration`. A Duration is at most 22 bytes where an int32 is 5.
- **Proto3, not an edition.** `core::0191::proto-version` asks for proto3: a plain edition 2023 file fails it, and an
  edition 2024 file fails it too, and cannot carry the Java options that `core::0191::java-package` asks for.

No `link.lock` is committed: the lock is written by the first run of the generator (see "Generate code").

## Walk: generate again, compare, run

The runtimes keep copies of the files the plugin writes for this service. Generate them again, here, and compare. Build the plugin first (`cd ../../plugin && cargo build --release`).

```sh
cd examples/starter
PLUGIN=../../plugin/target/release/protoc-gen-link
mkdir -p gen/device gen/host
protoc --plugin=protoc-gen-link=$PLUGIN -I proto -I ../../plugin/tests/common --link_out=gen/device \
  --link_opt=target=c,api=service,role=device,config=link.yaml proto/acme/thermo/v1/thermo.proto
protoc --plugin=protoc-gen-link=$PLUGIN -I proto -I ../../plugin/tests/common --link_out=gen/host \
  --link_opt=target=rust,api=service,role=host,config=link.yaml proto/acme/thermo/v1/thermo.proto
cmp gen/device/acme/thermo/v1/thermo.service.c ../../../runtime-cpp/link/examples/starter/golden/starter_device/acme/thermo/v1/thermo.service.c.golden
cmp gen/host/acme/thermo/v1/thermometer_link.rs ../../../runtime-rs/link/examples/starter/generated/host/acme/thermo/v1/thermometer_link.rs
```

`cmp` prints nothing when the files are byte for byte the same. They were the same for the six C device files (against the golden files of runtime-cpp), the two Go host files (runtime-go, `link/examples/starter/generated/host`) and the two Rust host files (runtime-rs, `link/examples/starter/generated/host`). Then run a device and a host, in two terminals, with the ports crossed:

```sh
# the C device: Bazel, with a nanopb checkout named in user.bazelrc (see "Run it" below)
cd runtime-cpp && bazelisk run //link/examples/starter:starter_device -- 4000 4001      # LOCAL_PORT REMOTE_PORT

# the Go host
cd runtime-go/link/examples && go build -o starter_host ./starter/cmd/starter_host && ./starter_host 4001 4000

# or the Rust host
cd runtime-rs && cargo run -p tpp-link --features program,udp,protobuf --example starter_host -- 4001 4000
```

The first lines of the device, and of the Go host (the middle is the eight phases):

```text
device: starter_device (C, runtime-cpp), UDP 127.0.0.1:4000 to 127.0.0.1:4001
device: table: 3 names, names digest 0xf96d1da9, schema digest 0x2dd3c53d
device: listening
device: session open: names agreed 3, schemas equal true
```

```text
host: starter_host (Go, runtime-go), UDP 127.0.0.1:4001 to 127.0.0.1:4000
host: table: 3 names, names digest 0xf96d1da9, schema digest 0x2dd3c53d
host: session open: names agreed 3, schemas equal true
...
host: all 8 phases passed
```

The Rust host prints `host: starter_host (Rust, runtime-rs), ...` first and the same last line; both exit with code 0.

| You see | Why and what to do |
| --- | --- |
| `host: FAILED in phase 0: no session within 10s: context deadline exceeded` | The host found no device. Start the device first, and cross the ports: device `4000 4001`, host `4001 4000`. |
| `device: cannot bind the port` | The device's UDP port is taken, often by an earlier device. Stop it, or pick other ports. |

## Run it

The device of this service, in C, is in the repository runtime-cpp, next to this one: [`link/examples/starter`](https://github.com/the-protobuf-project/runtime-cpp/tree/main/link/examples/starter). It compiles copies of the
golden files of the cases `starter_device` and `starter_host` of the plugin (the six C files each, with `api=service` and the role; `golden_test.sh` there fails when a copy differs from the golden file here),
the messages and codecs of [nanopb](../../docs/nanopb.md) (zlib licence, not part of either repository) and a device that keeps the last 60 readings. All commands below are run in runtime-cpp.

**The device on a computer.** It talks UDP on 127.0.0.1 and prints what it does:

```sh
bazelisk run //link/examples/starter:starter_device -- 4000 4001      # LOCAL_PORT REMOTE_PORT [SECONDS]
bazelisk test //link/examples/starter:computer_test --test_output=all  # the device and a host in C, about 17 s, no Kotlin
```

The test shows the session open with 3 names, three readings, `ConfigureReporting` changing the interval, `ReplayReadings` returning the ring in order to a slow consumer, a count of 61 refused, a cancelled replay
and a replay past its deadline each reaching the device's `ended` step, and a replay that works after each.

**The device in C++.** The same service has a second device in the same folder, [`link/examples/starter/cpp`](https://github.com/the-protobuf-project/runtime-cpp/tree/main/link/examples/starter/cpp), written with the
C++ API: it compiles copies of the golden files of the case `starter_device` (`thermo.service.hpp`, `thermo.link.hpp` and `link.table.hpp`, generated with `target=cpp`, `api=service` and the role; its `device_golden_test` fails
when a copy differs from the golden file here), the same nanopb messages with `CodecFor<T>` specialisations over the nanopb adapter, and a device that serves through `Thermometer::Use(...)` and its typed ports. It has the same behaviour and speaks
to the same hosts: `bazelisk run //link/examples/starter/cpp:starter_device_cpp -- 4000 4001`, `bazelisk test //link/examples/starter/cpp/...` (the host in C and the host in Kotlin against it), and the rows
`starter-bluetooth-cpp` and `starter-udp-cpp` of the board's build script for the ESP32-S3. The section "C or C++" of the README of the device says how to choose.

**The host in Kotlin.** The host of the starter in Kotlin is a program of the repository runtime-kotlin (`link/examples/starter`, deploy jar `host_deploy.jar`), built from the Kotlin files of the case `starter`.
`cross_test` starts the device and that jar on two UDP ports on 127.0.0.1 and expects the lines `host: session open: names agreed 3, schemas equal true`, `host: PublishReading: ...`, `host: ConfigureReporting: ...`
and `host: ReplayReadings: ... items in order`, and exit code 0:

```sh
(cd ../runtime-kotlin && bazelisk build //link/examples/starter:host_deploy.jar --repo_env=ANDROID_HOME=/opt/homebrew/share/android-commandlinetools) \
    && touch ../runtime-kotlin/bazel-bin/link/examples/starter/host_deploy.jar
bazelisk test //link/examples/starter:cross_test --test_output=all
```

Without the jar, or with one older than its sources, the test fails and prints that command: that is its designed behaviour. On 2026-12-27 it passed against the jar that was built that day (5 s: the session
with 3 names, three readings, `ConfigureReporting` 100 ms, a replay of 10 readings to a slow collector, and a count of 61 refused).

**The board.** The same `device.c` is built as a firmware for the ESP32-S3 with ESP-IDF, over Bluetooth (NimBLE) or UDP over Wi-Fi (the transport is a Kconfig choice; the SSID, the password and the address of the host are
set in menuconfig). Both are compiled and linked by the board's build script, which needs ESP-IDF and the Xtensa toolchain on the machine and downloads nothing:

```sh
bash link/platforms/boards/esp32s3/build.sh OUTPUT_DIRECTORY    # outside the repository; the rows starter-bluetooth-c and starter-udp-c
```

The images are about 462 KB (Bluetooth) and 758 KB (UDP) with nanopb (6.4 KB of that is nanopb) and have never been flashed; the temperature of the firmware is a ramp, not the chip's sensor. The README of the device in runtime-cpp
has the sizes, the commands to generate the C files again, and what to change for a service of your own.

The devices need the folder of a nanopb checkout (`TPP_NANOPB_DIR`: `common --repo_env=TPP_NANOPB_DIR=...` in the ignored `user.bazelrc` of runtime-cpp, or the variable for the board's script); without it Bazel skips them and says so. [`docs/nanopb.md`](../../docs/nanopb.md)
has every command from this proto to the nanopb files and the sizes, and the licence (zlib, nanopb 0.4.9.3 tested).

## What the Thermometer does with a value outside the contract

Decided on 2026-12-28: the device **refuses** a value outside the contract and never changes it. It does not raise it to a minimum, lower
it to a maximum or round it, and it changes nothing: not the interval, not the readings, not the ring.

| Call | The contract (bounds in the proto) | Outside it | Inside it, limits included |
| --- | --- | --- | --- |
| `ConfigureReporting` | `interval` from 100 ms to 60 s | below 100 ms or above 60 s, a missing or negative interval too: the call ends with status INVALID_ARGUMENT (3), no response, the interval in use stays | accepted: the response holds the interval asked, to the nanosecond |
| `ReplayReadings` | `count` from 1 to 60 | 0, a negative count, or above 60: the call ends with status INVALID_ARGUMENT (3), no item is sent | accepted: the `count` most recent stored readings (all of them when fewer are stored), oldest first |

The status is the one of a REPLY from the handler (spec.md 7.5: the numbers of google.rpc.Code), not a refusal at the link: the unit
is delivered and acknowledged, and the host sees INVALID_ARGUMENT as the result of the call. The generator does not write this check
from the bounds of the proto (docs/generator.md 8 uses them for sizes only), so each device writes it by hand, as the table says.

## The one cross-language case: `bounds`

Every runtime's worker (device and host, in C, C++, Go, Kotlin and Rust) builds this case the same way, so that any host can be run
against any device. The device is the one of the starter: it publishes a reading every interval (1 s at the start) and keeps the last
60. The host runs the steps in order; a step that does not give the answer in the third column fails the case.

| Step | The host | The answer |
| --- | --- | --- |
| 1 | `ConfigureReporting` interval 1 s | OK, response interval 1 s |
| 2 | `ConfigureReporting` 60 s (the upper limit) | OK, response 60 s |
| 3 | `ConfigureReporting` 100 ms (the lower limit) | OK, response 100 ms |
| 4 | `ConfigureReporting` 99 ms | INVALID_ARGUMENT, no response |
| 5 | `ConfigureReporting` 60 s and 1 ms | INVALID_ARGUMENT, no response |
| 6 | `ConfigureReporting` with no interval (0), then with -1 s | INVALID_ARGUMENT each time |
| 7 | wait for readings | at least 3 readings within 1 s after step 6: the interval in use is still 100 ms |
| 8 | wait until 60 readings have arrived since step 3 (at most 10 s) | the ring holds 60 |
| 9 | `ReplayReadings` count 1 | 1 item, status OK |
| 10 | `ReplayReadings` count 60 (the upper limit) | 60 items, uptime strictly rising, status OK |
| 11 | `ReplayReadings` count 0, then -1, then 61 | INVALID_ARGUMENT each time, 0 items |
| 12 | `ReplayReadings` count 10 | 10 items, status OK: a refusal left no state behind |

The device prints `device: interval N ms` for every accepted `ConfigureReporting` (steps 1 to 3, and no other) and `device: refused
CALL` for every refusal (CALL is `ConfigureReporting` or `ReplayReadings`; 4 refusals of the first and 3 of the second). The host prints
`host: bounds STEP: ok` after each step and `host: bounds passed` at the end, exit code 0; a failed step prints `host: FAILED in bounds
step N: ...` and exits 1, as the phases above do. The whole case takes about 8 s. Nothing in it needs a clock other than the host's.

## The starter over MQTT

Status: Go built (`TestStarterOverMQTT` in runtime-go runs all 8 phases through the test broker, link#8); C and Kotlin not built. The Go
commands are in the README of the folder `link` of runtime-go; a program of another language that takes the same three switches
(`-mqtt` the broker URL, `-device` the device_id, `-prefix` the topic prefix, default `tpp/link`, the same at both ends) and prints the same
lines runs in the same script. The host lists its one device, so it subscribes to one topic and needs no wildcard (spec.md 4.7).

```sh
/tmp/broker -addr 127.0.0.1:1883            # the Go test broker of link/mqtt: loopback, no authentication, no TLS
/tmp/starter_device -mqtt tcp://127.0.0.1:1883 -prefix tpp/link -device thermo-001 [-seconds N]
/tmp/starter_host   -mqtt tcp://127.0.0.1:1883 -prefix tpp/link -device thermo-001
```

The device and the host may start in either order. A harness waits for these lines (a line begins with it):

| Program | Line | Meaning |
| --- | --- | --- |
| broker | `LISTENING 127.0.0.1:PORT` | it accepts connections |
| device | `device: listening` | connected and subscribed: start the host now |
| device | `device: session open` | the host's HELLOs arrived |
| device | `device: stopped` | after SIGINT, SIGTERM or `-seconds N`; exit code 0 |
| host | `host: session open: names agreed 3, schemas equal true` | phase 0 done |
| host | `host: all 8 phases passed` | every check held; exit code 0 |
| host | `host: FAILED in phase N: ...` | a check failed; exit code 1 |

The first line of each program names its language and the device ID. Exit codes: host 1 for a failed check, a failed link or a run
over 60 s, 2 for usage; device 1 when it cannot start or another connection took its client identifier, 2 for usage. With no broker
the host fails in phase 0 after 10 s and the device never prints `device: listening`.