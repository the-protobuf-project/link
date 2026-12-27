# protoc-gen-link

The protoc plugin of Link. It reads a CodeGeneratorRequest, resolves the Link table (ids, channels, deadlines, payload
sizes), keeps `link.lock`, and writes typed C, C++ and Kotlin code and a JSON contract. The design and every rule it
implements are in `../docs/generator.md`. It has no dependencies; the crate builds with cargo alone.

## Build

```sh
export CARGO_TARGET_DIR=$PWD/target     # or any directory outside the sources
cargo build --release                   # target/release/protoc-gen-link
```

## Run it with protoc

```sh
protoc --plugin=protoc-gen-link=target/release/protoc-gen-link \
       -I proto -I third_party \
       --link_out=gen --link_opt=target=c+cpp+contract,config=link.yaml,lock=link.lock \
       proto/acme/thermo/v1/thermo.proto
```

The output directory gets `acme/thermo/v1/thermo.link.{h,c,hpp,json}` and `link.lock` (with `target=kotlin` also
`acme/thermo/v1/link/ThermometerLink.kt`, see "The kotlin target"). Copy `link.lock` to its place
and commit it. Under buf, put the same string in the `opt:` of a plugin entry.

## Run it with kiln

```sh
PATH=$PWD/target/release:$PATH kiln --emit=link=gen -I proto -I third_party \
    -C link.target=c+cpp+contract -C link.config=link.yaml -C link.facts=context proto
```

kiln 0.3.0 joins the `-C` values with commas. `facts=context` takes the facts that kiln attaches to the request;
`facts=PATH` takes a file made with `kiln --emit=facts`; without it the contract says in `derived` which fields are
guesses. kiln must be installed for facts=context, not for the rest. `kiln plugin test` runs the case in
`testdata/thermometer` (it has no parameter that is a path: kiln 0.3.0 did not find a relative one).

## Editions and compilers

Proto2, proto3, edition 2023 and edition 2024 files are read, and every response, an error too, claims them. The plugin resolves the edition features itself, so protoc and kiln give the same output byte for byte; `../docs/generator.md` section 11 says what each feature does, which kiln is the lowest (v0.1.0; `kiln plugin test` needs v0.2.0) and why the edition 2024 cases do not pass `kiln -D warnings`. `tests/compilers.rs` runs both compilers (PROTOC and LINK_KILN name them; without them it prints SKIPPED, and LINK_COMPARE_REQUIRE=1 makes that a failure).

## Methods that return google.protobuf.Empty

Without a rule in link.yaml such a method becomes an acknowledged call from host to device. That is the wrong direction for a sensor reading, so the plugin keeps the default and prints one warning per method on stderr: it names the method, says what it became, and shows the YAML that makes it a topic from device to host:

```yaml
methods:
  - match: "acme.thermo.v1.Thermometer.Reading"
    kind: topic
    direction: device_to_host
```

A rule that names the method with its full name (no wildcard) silences the warning, whatever kind it gives it (`kind: call` included). A glob rule does not, except that a glob with `kind: topic` or `kind: skip` leaves no call to warn about. Details: `../docs/generator.md`, section 2.4.

A payload of size 0 (Empty, a message with no fields) keeps `..._MAX_SIZE 0u`, but the generated C declares no zero-length array: its scratch buffer is one byte.

## The kotlin target

`target=kotlin` (also `c+kotlin+contract`) writes one file per service, `PACKAGE/NAME.kt` (NAME is `kotlin_name`,
else the service name plus `Link`; for the thermometer `acme/thermo/v1/link/ThermometerLink.kt`), for the typed layer of
runtime-kotlin (`dev.tpp.link`): an object with the ids, channels, deadlines, digests (`NAMES_COUNT`, d(0)..d(n) and the
schema digest, the same numbers as the c target), `CHANNELS_NEEDED`, the largest payload per direction and `MAX_MESSAGE`,
the removed ids (`RETIRED`, `RETIRED_ID_n`), `NAME_ACKNOWLEDGED` for each acknowledged topic, and `config(base)`, which
fills the part of `LinkConfig` that depends on the contract; and a generic class with a `Topic` or `Method` value
per item. It emits no message classes and no codec: the class takes one `Codec<T>` for each payload type from you, so it compiles without protobuf-kotlin.

```kotlin
// with protobuf-kotlin (or protobuf-java): a Codec for each message, written once
object ReadingCodec : Codec<Reading> {
    override fun encode(value: Reading): ByteArray = value.toByteArray()
    override fun decode(bytes: ByteArray): Reading =
        try { Reading.parseFrom(bytes) } catch (e: InvalidProtocolBufferException) { throw DecodeFailed(cause = e) }
}
val codecs = ThermometerLinkCodecs(ReadingCodec, SetIntervalRequestCodec, SetIntervalResponseCodec)
val link = Link(scope, ThermometerLink.config(LinkConfig(maxPacket = 244)), transport, clock, nonces)
link.publish(codecs.reading, reading)                     // or link.subscribe(codecs.reading)
val reply = link.call(codecs.setInterval, request, 2.seconds)
```

Keys of link.yaml:

- `services[].kotlin_package`: default the proto package plus `.link` (`link` when there is no package).
- `services[].kotlin_name`: default the service name plus `Link`; it names the object and the file.
- `role` changes nothing in the Kotlin file, and the file has no `kotlin_include`: it names no payload class and
  imports none.

Errors only this target has, each naming the service:

- A segment of the package or the name is a Kotlin keyword (set `kotlin_package` for the package, `kotlin_name` for
  the name).
- Two services would write the same file (set `kotlin_package` or `kotlin_name` for one).
- Two payload types of a service have the same simple name.
- A member name is the name of a codec parameter.
- A payload is above 65535 bytes.

The golden files are compiled, linted (ktlint, detekt) and run end to end by `link/tests/generated` of runtime-kotlin.
Details: `../docs/generator.md` section 7.4.

## Parameters

| Parameter | Values | Default |
| --- | --- | --- |
| target | c, cpp, contract, kotlin, joined with + (only + is promised; the plugin also reads a comma before a token without = and ; as separators) | required |
| config | path of link.yaml | none |
| lock | path of link.lock | link.lock next to config, else none |
| lock_mode | update, check | update |
| role | device, host, both | both |
| facts | path of a kiln facts file, or context | none |
| c_include | proto=header, per proto file | foo/bar.proto becomes foo/bar.pb.h |

Relative paths are opened from the working directory of the process that runs the plugin. An input that is not a
CodeGeneratorRequest is an error on stderr and exit code 1; every other error is in the response.

## Tests

```sh
cargo test                                   # golden, kotlin, compile, wire, request, facts, lock, config, digest, end to end (no unit tests in src/)
LINK_UPDATE=1 cargo test --test golden       # rewrite tests/cases/*/golden; read the diff
cargo clippy --all-targets -- -D warnings && cargo fmt --check
RUSTDOCFLAGS="-D missing_docs" cargo doc --no-deps
./check_line_count.sh                        # no source or test file above 200 lines
kiln plugin test                             # testdata/thermometer under kiln and protoc
```

Lint (tests/lint.rs): every case of tests/cases passes `kiln -D warnings` with no rule off, except the cases listed in
tests/not_linted.txt, which gives the reason of each. A case in neither set, a listed case that no longer exists and a
listed case that now passes all fail the test. Add a new case with a proto that passes lint, or list it with a reason.

The Kotlin goldens are compiled by Bazel, not here: `bazelisk test //link/tests/generated/... //tools:line_limit_test` in runtime-kotlin (tests/kotlin.rs only compares their numbers with the c target's).

The compile test (tests/compile.rs) builds every golden .c, .h and .hpp of tests/cases and testdata with
`-std=c11 -Wall -Wextra -Wpedantic -Werror` (also c17 and c23, syntax only) and C++ with `-std=c++20` and the same warnings,
against the runtime snapshot and stand-in payload headers it writes; the end-to-end test uses the same flags. A golden
case may have `golden/stderr.txt`: the plugin's warnings.

The golden cases need `protoc` (`PROTOC`, default /opt/homebrew/bin/protoc). The end-to-end test needs clang and a
git checkout of the runtime (`LINK_RUNTIME_CPP`, default ../../runtime-cpp); when the checkout is missing the test fails
with the path it looked at, unless `LINK_E2E_SKIP=1`, which prints "e2e SKIPPED: ..." and passes: it takes `git archive HEAD link/include link/src`, builds
the C and C++ of the thermometer against it in a temporary directory, runs two programs over an in-memory pair of links,
and removes the directory. nanopb is replaced by a stand-in header in `tests/e2e/include`.
`tests/cases/thermometer_facts/facts.json` is the output of kiln 0.3.0 for that proto, except the aip.resource of the
Reading method, which was written by hand to cover a resource.

## What a later Bazel rule needs

plugin/BUILD.bazel exists already, only to export the Kotlin golden files (`exports_files`) to link/tests/generated of runtime-kotlin.

- The workspace ignores `plugin/target` (`../.bazelignore`): cargo copies nothing with BUILD files into the tree.
- A `rust_binary` named protoc-gen-link over `src/main.rs` with a `rust_library` over `src/**`; no crate_universe,
  since there are no dependencies. Edition 2024 needs rules_rust with Rust 1.85 or newer.
- A `link_generate` rule: inputs are the protos, link.yaml, link.lock and, if used, the facts file, all as declared
  files (the plugin opens them by path, from the execution root). The output names depend on the services in the
  protos (generator.md section 7), so declare a directory output, or let the user list the services.
- `link.lock` comes out as a file of the run and cannot be written back to the source tree: a rule runs lock_mode=check
  and fails when the lock is stale; a separate runnable target runs update.
- The tests need `protoc` (`PROTOC`), the goldens under `tests/cases` as `data`, `CARGO_BIN_EXE_protoc-gen-link`
  replaced by the location of the binary, and, for the end-to-end test, clang and the runtime snapshot.
