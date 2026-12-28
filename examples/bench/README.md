# Bench: the service of the Link benchmarks

The proto and Link rules of the benchmark service, written so that `kiln -D warnings` passes with no rule turned off. The
measurements it serves are defined in [`docs/benchmarks.md`](../../docs/benchmarks.md); this folder only holds the service. It is laid
out like [`examples/starter`](../starter/README.md).

| File | What it is |
| --- | --- |
| `proto/tpp/bench/v1/bench.proto` | The service `tpp.bench.v1.Bench` and its messages (proto3) |
| `link.yaml` | The Link rules: kinds, channels, deadlines, `max_message` 1536 |
| `link.lock` | The ids 32 to 35, written by the generator (committed, never edited by hand) |
| `bench.binpb` | The serialized descriptor set of the proto with its imports; `tools/check_bench_descriptor.sh` checks it, `--write` rewrites it |
| `BUILD.bazel` | Exports `bench.binpb` as `@tpp_link//examples/bench:bench.binpb` |

## The service

| Method | Kind | Channel | Id | Deadline | Request | Reply |
| --- | --- | --- | --- | --- | --- | --- |
| `EchoData` | call, host to device | 2 | 32 | 8 s | `EchoDataRequest` | `EchoDataResponse` |
| `FeedItems` | server stream | 3 | 33 | 60 s | `FeedItemsRequest` | stream of `FeedItemsResponse` |
| `PublishReading` | topic, device to host, acknowledged | 1 | 34 | none | `PublishReadingRequest` | `PublishReadingResponse` (no fields, never sent) |
| `SinkItems` | client stream | 4 | 35 | 60 s | stream of `SinkItemsRequest` | `SinkItemsResponse` |

The names are what the AIP rules asked for (AIP-136: a verb and a noun, `Request` and `Response` named after the method), and
`docs/benchmarks.md` section 2 lists the first draft's shorter names and why they changed. Integers are `int32`, `int64`,
`sfixed32` and `sfixed64`, because AIP-141 refuses the unsigned and `fixed` types; the encoded sizes are the same for the values used.
A `bytes` field is at most 1024 bytes (`buf.validate`), so the largest message is 1032 bytes and fits `max_message` 1536.

## Lint it

```sh
cd examples/bench
kiln -D warnings -I proto proto        # kiln v0.4.5; exit code 0 means no problem
```

## Generate code

The plugin is in `plugin/` of this repository. The golden cases `bench`, `bench_device`, `bench_host`, `bench_nanopb`,
`kotlin_bench_device`, `kotlin_bench_host`, `go_bench`, `go_bench_device`, `go_bench_host`, `rust_bench`, `rust_bench_device` and
`rust_bench_host` of `plugin/tests/cases` are generated from these files, and `plugin/tests/bench.rs` fails when their copies of the
proto, of `link.yaml` or of the lock differ from this folder. Each runtime takes its generated bench files from the `golden/` folder of
its case; `LINK_UPDATE=1 cargo test --test golden bench` in `plugin/` writes them again. The commands for the starter in
[`examples/starter/README.md`](../starter/README.md) work here with `proto/tpp/bench/v1/bench.proto` in place of the starter's proto.
