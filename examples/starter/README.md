# Starter: the Thermometer service

A small API for a thermometer on a device, written so that `kiln -D warnings` passes with no rule turned off. It is the
starting point for a new Link service: copy the folder and rename the package.

| File | What it is |
| --- | --- |
| `proto/acme/thermo/v1/thermo.proto` | The service `acme.thermo.v1.Thermometer` and its messages (proto3) |
| `link.yaml` | The Link rules: which method is a topic, a call or a stream, channels and deadlines |
| `link.lock` | Not committed: the first run of the generator writes it (see "Generate code") |

## The service

| Method | Request | Reply | Kind | Direction |
| --- | --- | --- | --- | --- |
| `PublishReading` | `PublishReadingRequest` | `PublishReadingResponse` (no fields, never sent) | topic | device to host |
| `ConfigureReporting` | `ConfigureReportingRequest` | `ConfigureReportingResponse` | call | host to device |
| `ReplayReadings` | `ReplayReadingsRequest` | stream of `ReplayReadingsResponse` | server stream | host to device |

Every message has a largest encoded size: no string, bytes, repeated or map field. A published reading is at most 30 bytes.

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
| lock | `link.lock`: the ids 32 (`ConfigureReporting`), 33 (`PublishReading`) and 34 (`ReplayReadings`) |

Copy `gen/link.lock` to `link.lock` next to `link.yaml` and commit it: later runs read it, and it keeps the ids (docs/generator.md 4).
The file names of the table unit come from the key `table:` of `link.yaml`; this starter has none, so the default `link` is used.
The golden case `starter` of the plugin (`plugin/tests/cases/starter`) is generated from these two files, and a test
(`plugin/tests/starter.rs`) fails when its copies of the proto or of `link.yaml` differ from this folder, so the files above are
the golden files of that case, byte for byte. A second service in the same run, and the use of the generated code on a device and
on a host, are in docs/generator.md 12.11.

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
