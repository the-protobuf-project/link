# Starter: the Thermometer service

A small API for a thermometer on a device, written so that `kiln -D warnings` passes with no rule turned off. It is the
starting point for a new Link service: copy the folder and rename the package.

| File | What it is |
| --- | --- |
| `proto/acme/thermo/v1/thermo.proto` | The service `acme.thermo.v1.Thermometer` and its messages (proto3) |
| `link.yaml` | The Link rules: which method is a topic, a call or a stream, channels and deadlines |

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

## Why the proto looks the way it does

The lint rules ask for a web API; Link has none. These are the shapes that follow, and how to read them.

- **Topic reply.** AIP-136 wants a named `...Response`, so `PublishReading` replies `PublishReadingResponse`, an empty
  message. The generator still requires `google.protobuf.Empty` for a topic (docs/generator.md 2.4), so a run of
  protoc-gen-link fails on this method until that rule is relaxed (decision 10.7 there).
- **Streaming.** The generator refuses streaming methods today (docs/generator.md section 3, 12.3). Comment out
  `ReplayReadings` in a temporary copy to run it.
- **`google.api.http`.** AIP-127 asks for an HTTP binding on every method. They are never served; Link ignores them.
- **Names.** AIP-136 asks for verb and noun, `Request` and `Response` suffixes; AIP-134 reads `Set` as `Update`, so the
  interval call is `ConfigureReporting`.
- **Time.** AIP-142 (`core::0142::time-field-type`) refuses an int32 named `interval_ms` or `uptime_seconds`, so times
  are `google.protobuf.Duration`. A Duration is at most 22 bytes where an int32 is 5.
- **Proto3, not an edition.** `core::0191::proto-version` asks for proto3: a plain edition 2023 file fails it, and an
  edition 2024 file fails it too, and cannot carry the Java options that `core::0191::java-package` asks for.

No `link.lock` is committed: the generator cannot read this proto yet, and the lock is written by its first run.
