# Updates: the proto of the firmware update service

The service `tpp.updates.v1.Updates`: an updater offers a signed release to a device, sends the image in chunks, and applies, confirms,
reverts or cancels it, over Link. This folder holds the proto and its Link rules only. The design is in
[`docs/updates/`](../docs/updates/README.md) (the messages, the service, the transfer, the manifest, the states).

Status: draft. The proto passes `kiln -D warnings` with no rule turned off, and the generator writes all five targets from it (below). Runtime code exists in five runtimes: the device in C, with a C++ face, and a host in C ([`updates/` of runtime-cpp](https://github.com/the-protobuf-project/runtime-cpp/tree/main/updates)), and a host in Kotlin ([`updates/` of runtime-kotlin](https://github.com/the-protobuf-project/runtime-kotlin/tree/main/updates)). A host has run against the device over UDP on 127.0.0.1, on a fake platform (flash and bootloader in a file); nothing has run on a board. Swift, Go and Rust have a host too, in the folder `updates/` of each runtime. No production signing scheme is chosen. The names are working defaults: the folder `updates/`, the package `tpp.updates.v1`, the service `Updates`, the C prefix `updates_link`.

| File | What it is |
| --- | --- |
| `proto/tpp/updates/v1/updates.proto` | The service: ten methods |
| `proto/tpp/updates/v1/calls.proto` | The messages of the status, apply, confirm, revert, cancel and replay calls and of the two topics |
| `proto/tpp/updates/v1/transfer.proto` | The messages of the offer and of the image upload |
| `proto/tpp/updates/v1/types.proto` | `Version`, `SignedManifest`, `DeviceInfo`, `AttemptStatus` |
| `proto/tpp/updates/v1/enums.proto` | `UpdateState`, `UpdateReason`, `Decision` |
| `link.yaml` | The Link rules: kinds, channels, deadlines, `max_message` 256 |
| `link.lock` | The ids of the ten methods, 32 to 41, appended by the generator (committed, never edited by hand) |
| `updates.binpb` | The serialized descriptor set of the protos with their imports; `tools/check_updates_descriptor.sh` checks it, `--write` rewrites it |
| `BUILD.bazel` | Exports `updates.binpb` as `@tpp_link//updates:updates.binpb` |
| `vectors/` | The vectors of the manifest checks, the rollout policy function and the journal record (`manifest.vec`, `rollout.vec`, `journal.vec`), their generator and a cross-check by other tools; `tools/check_updates_vectors.sh` runs both. The C runners read `manifest.vec` and `journal.vec`, the Kotlin, Swift, Go and Rust runners `manifest.vec` and `rollout.vec` |

## The service

| Method | Kind | Channel | Deadline | Direction | Largest request, reply (bytes) |
| --- | --- | --- | --- | --- | --- |
| `InspectUpdateStatus` | call | 1 | 2 s | updater to device | 5, 170 |
| `OfferUpdate` | call | 1 | 5 s | updater to device | 193, 44 |
| `ApplyUpdate` | call | 1 | 60 s | updater to device | 29, 6 |
| `ConfirmUpdate` | call | 1 | 5 s | updater to device | 5, 2 |
| `RevertUpdate` | call | 1 | 5 s | updater to device | 5, 2 |
| `CancelUpdate` | call | 1 | 5 s | updater to device | 5, 2 |
| `UploadImage` | client stream | 2 | 600 s | updater to device | 254 an item, 39 |
| `ReplayUpdateAttempts` | server stream | 3 | 10 s | updater to device | 2, 101 an item |
| `PublishUpdateProgress` | topic, best effort | 1 | none | device to updater | 19, none |
| `PublishUpdateEvent` | topic, acknowledged | 1 | none | device to updater | 27, none |

The sizes are the generator's own bounds (`max_size` in the contract file); every message is at most 256 bytes. Three channels
(1 control, 2 transfer, 3 history) fit the default link of four; an application that uses channels already renumbers them in its own
`link.yaml`. Why the proto differs from the first draft of the design tables is in `docs/updates/messages.md` section 4.

## Lint it

```sh
cd updates
kiln -D warnings -I proto proto        # kiln v0.4.5; exit code 0 means no problem
```

## Generate code

The plugin is in `plugin/` (`cd plugin && cargo build --release`). The service API of the five languages, with kiln:

```sh
cd updates
PATH=<the plugin's target/release>:$PATH kiln --emit=link=gen -I proto \
    -C link.target=c+cpp+kotlin+rust+contract -C link.api=service -C link.config=link.yaml -C link.lock=link.lock proto
```

`link.lock` is read and, when a method is new, appended to; run it in the folder so that the committed lock is the one used. Add
`nanopb` to the target for the options files of nanopb (`UploadImageRequest.data`, the manifest, the signature and the digests are
bytes with a bound). The Go target needs the Go package of the payload types: add `go_packages` to a copy of `link.yaml` for the
files `tpp/updates/v1/calls.proto` and `tpp/updates/v1/transfer.proto` (the case `go_updates` of the plugin does it with a stand-in
path); the real path is the owner's choice and is not in `link.yaml` yet.

The plugin's golden cases `updates`, `updates_device`, `updates_host`, `updates_nanopb`, `go_updates` and `rust_updates` are generated
from these files, and `plugin/tests/updates.rs` fails when their copies of the protos or of `link.yaml` differ from this folder.