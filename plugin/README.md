# protoc-gen-link

The protoc plugin of Link. It reads a CodeGeneratorRequest, resolves the Link table (ids, channels, deadlines, payload
sizes), keeps `link.lock`, and writes typed C, C++ and Kotlin code and a JSON contract. The design and every rule it
implements are in `../docs/generator.md`. It has no dependencies; the crate builds with cargo alone.

<p align="center">
  <img src="../docs/assets/plugin-run.svg" alt="protoc or kiln runs protoc-gen-link on a .proto; the plugin reads link.yaml and link.lock and writes C, C++ and Kotlin service code, a JSON contract, a nanopb options file and the lock." width="900">
</p>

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

## The Kotlin service API

Under `api=service` the kotlin target writes, for each service, the same file as before (`PACKAGE/NAME.kt`) with the service API of generator.md 12.5 in it, and once for the run the table unit (`table.kotlin_package`, `table.kotlin_name`; see above). `api=flat` writes what it always wrote. The file has three declarations:

- the object `NAME`: the largest payload per direction, `STREAM_WINDOW_NEEDED`, for each method `METHOD_ID` and `METHOD_CHANNEL`, `METHOD_DEADLINE_MS` for a call or a stream (for a stream it covers the whole call), `METHOD_ACKNOWLEDGED` for an acknowledged topic, and `use(link, codecs)`, which calls `TABLE.check(link)` and returns the service class. The numbers of the whole link (`NAMES_COUNT`, digests, `config`) are in the table unit only;
- `NAMECodecs`, one parameter for the codec of each payload type (streams included) and a `Topic`, `Method`, `ClientStreamMethod`, `ServerStreamMethod` or `BidiStreamMethod` for each method;
- `SERVICEService`, one property for each method, named after the proto method, of the port class that the role gives it: role=device `TopicPublisher`, `UnaryCallee`, `ClientStreamCallee`, ... role=host `TopicSubscriber`, `UnaryCaller`, ...; role=both the class of both sides (`TopicPort`, `UnaryPort`, ...). A caller or a port gets the deadline of the method (`METHOD_DEADLINE_MS.milliseconds`), a publisher or a port of an acknowledged topic its flag.

The imports are the ones the file uses, sorted as ktlint wants (`kotlin.` last), and the table object is imported only when it is in another package. A declaration is one line when it is at most 110 characters wide, else it is broken by the rules of `src/emit/kotlin_service_fmt.rs`; the descriptors of the codecs class always have one argument on each line. The docs of the three declarations say what the numbers are; the proto comment of a method is in the KDoc of its constants. The check of two payload types with one simple name, and of a member that has the name of a codec parameter, also covers the payloads of streams under api=service.

The golden cases are `starter`, `two_services_one_package` and `two_services_two_packages` (role both), `kotlin_acme` (the starter and the Device of generator.md 12.11, table acme, packages as there; `link.lock` of the starter as input, so that the ids are 32 to 35 as in the document) and `kotlin_stream` (the Pump of every shape), the last two also for role=device and role=host. runtime-kotlin compiles every one of them with ktlint and detekt (`link/tests/generated`), and its `link/tests/services` holds the three files of `kotlin_acme` and runs the two programs of 12.11 on them. tests/kotlin_service.rs checks the files against `model::members` for each role.

## The go target

`target=go` writes the service API for runtime-go (`github.com/the-protobuf-project/runtime-go/link`, generator.md 12.15): for each service `DIR/NAME.link.go` (the directory is `services[].go_package`, default the proto package as a path plus `/link`; NAME is the snake case of `services[].go_name`, default the service name), and once for the run `DIR/NAME.table.go` (`table.go_package`, default the table name). There is no flat layer: `api=flat` with the target go is an error. Under `role=device` and `role=host` the generated package has only the operations of that side, so the two sides of an application are two runs with two packages (set `go_package` for each run).

- A service file has the constants of each method (`ThermometerPublishReadingID`, `...Channel`, `...Deadline`, `...Acknowledged`), the service type `Thermometer` with one field for each member named after the proto method (`thermometer.PublishReading`), `UseThermometer(l link.Link) *Thermometer`, and one port type for each method (`ThermometerPublishReading`) with `Publish(ctx, v)`, `Subscribe(ctx)`, `Call(ctx, q)` or `Serve(h)`, as the role has them; the three stream shapes use the `link.ServerStream`, `ClientStream`, `BidiStream`, `Sender` and `Receiver` types of the runtime.
- The table unit has `NamesCount`, `NamesDigests`, `SchemaDigest`, `ChannelsNeeded`, `MaxMessage`, `StreamWindowNeeded`, `Retired`, `Config(base)` (the settings that depend on the table, and the protobuf codec when the base has none) and `Check(l)`, which compares an open session with the table (the runtime has no accessor for the Config of a link).
- The payload types are the messages of protoc-gen-go, found by the option `go_package` of the proto file or, for a file without it, by the top-level key `go_packages` of link.yaml (`acme/thermo/v1/thermo.proto: example.com/gen/thermo/v1;thermov1`). A file with neither is refused. The generated package imports each payload package once, under the name of its package.
- Refused: a payload file with no Go package; two methods of one service that write one name; two services (or a service and the table unit) that write one name in one package directory, or one directory with two package names; a package name that is a Go keyword. The texts are in the golden `error.txt` files of go_no_package, go_names_clash, go_package_clash, go_table_clash and go_keyword_package.
- The ids, digests and sizes are those of every other target (tests/go_table.rs compares them with the Kotlin and C ones). The goldens are gofmt-clean (tests/go_table.rs runs `gofmt -l` when gofmt is on PATH), and with `LINK_GO_RUNTIME` set to the link folder of runtime-go (`LINK_GO_REQUIRE=1` makes it a failure not to) tests/go_vet.rs vets them in a temporary module with stand-in payload packages, and tests/go_e2e.rs runs a device and a host generated from one proto over the memory transport (fixtures in tests/e2e/go, payload types written by hand, the JSON codec of the runtime). No download is needed (`GOPROXY=off`).

The golden cases are `go_starter` (and `_device`, `_host`), `go_stream` (every stream shape), `go_acme` (two services, the table acme, one payload package by option and one by key), `go_two_packages`, `go_acked` (an acknowledged topic) and `go_topics` (topics only: no `time` import, though a comment says time).

## The rust target

`target=rust` writes the service API for runtime-rs (the package `tpp-link`, the library `link`, generator.md 12.16): for each service `DIR/NAME_link.rs` (`DIR` is `services[].rust_dir`, default the proto package as a path; NAME is the snake case of `services[].rust_name`, default the service name in upper camel case), and once for the run `DIR/NAME_table.rs` (`table.rust_dir`, default the output root; NAME is the table name). The files are modules: the application declares them (`mod thermometer_link;`) where it wants, and they refer to nothing of the application except the payload types. There is no flat layer: `api=flat` with the target rust is an error. kiln, protoc and buf users need kiln installed, as for every target.

- The service type is generic over its codec: `Thermometer::using(&link, Prost)` borrows the link (an `Arc<dyn Link>` clone: it never closes it) and holds the codec in every member. A member is a public field named after the proto method as prost-build writes a field (`publish_reading`, a keyword as `r#type`, `self` and the other four that cannot be raw as `self_`), with the operations of the role of the run: `publish` and `subscribe` (topics), `call` and `serve` (calls and the three stream shapes).
- The payload types are the messages of prost-build, named by a `use` of their path: the package as modules below `rust_crate` (default `crate`), nested messages in the module of the outer one, the messages of google.protobuf as prost-build maps them (`::prost_types::Duration`, `()` for Empty), and `rust_paths` (a proto package to a module path) for a package that the application's build puts elsewhere.
- Refused: two methods of one service that write one member, port type or constant; two services (or a service and the table unit) that write one file; a `rust_name` that is not an upper camel case identifier; a `rust_crate` or `rust_paths` value that is not a module path; two messages that become one Rust type; a message that has no Rust name. The texts are in the golden `error.txt` files of rust_names_clash, rust_package_clash, rust_bad_paths and rust_payload_clash.
- The ids, digests and sizes are those of every other target (tests/rust_table.rs compares them with the Go, Kotlin and C ones). The goldens are rustfmt-clean (tests/rust_table.rs runs `rustfmt --check`, edition 2024, the default style, when rustfmt is on PATH). With `LINK_RUST_RUNTIME` set to the link folder of runtime-rs (`LINK_RUST_REQUIRE=1` makes it a failure not to) tests/rust_check.rs runs `cargo check` on every golden in a temporary crate with stand-in payload types, and tests/rust_e2e.rs runs a device and a host generated from one proto over the memory transport (fixtures in tests/e2e/rust). Cargo runs offline with the Cargo.lock of the runtime's workspace and one target directory, `target/rust-link` (a few hundred MB; remove it when done).

The golden cases are `rust_starter` (and `_device`, `_host`), `rust_stream` (every stream shape), `rust_acme` (two services, the table acme), `rust_two_packages`, `rust_acked`, `rust_topics` and `rust_paths` (keywords as member names, nested and well-known payloads, `rust_crate` and `rust_paths`).

## The swift target

`target=swift` writes the service API for runtime-swift (the package product `Link`, generator.md 12.17), all at the output root: `STEMLink.swift` for each service (STEM is `services[].swift_name`, default the service name) and once for the run the table unit `LinkTable.swift` (named from `table.name`). There is no flat layer.

- Make the link with `LinkTable.config()`, then `ThermometerLink.use(link, codecs:)` gives the service with one member for each method. The payload types are type parameters and the caller gives a codec for each, so the files need no protobuf library. The [quick start of runtime-swift](https://github.com/the-protobuf-project/runtime-swift/blob/main/docs/guides/getting-started.md) shows it with swift-protobuf.
- With `LINK_SWIFT_RUNTIME` set to a checkout of runtime-swift (`LINK_SWIFT_REQUIRE=1` makes it a failure not to) tests/swift_e2e.rs compiles the goldens with warnings as errors and runs a device and a host over the memory transport.

## The C service API

Under `api=service` the c target also writes, for each service, `STEM.service.h` and `STEM.service.c` (STEM is the `file_stem` of the service), next to the flat `STEM.link.h` and `.link.c`, which stay as they are. The header says `#error` when the flat guard `STEM_LINK_H` is defined, since both files declare the same names. A program includes one of them. Every name of the flat headers `STEM.link.h` and `STEM.link.hpp` has a doc comment (`/** */` before a name, `/**<` after a struct member, `///` in C++), as the service headers do, so that the doc-comment check of runtime-cpp passes on them. (generator.md 12.7 states this rule and the file names; `SERVICE_SUFFIX` in src/emit/c_service.rs is the one place that names the infix.)

The files hold the object `PREFIX` (the hub node is its first member; `PREFIX_attach(hub, svc)` registers it and `PREFIX_use(svc, link, codecs)` binds the link and the codecs), the macros `PREFIX_ID_*`, `_MAX_SIZE`, `_DEFAULT_DEADLINE_MS`, `_STREAM_WINDOW_NEEDED`, `_REPLY_MAX_SIZE` (the largest encoded reply of a served method with one reply, unary or request stream: the bytes of a kept reply), `_SLOTS` (the slots of calls in flight and of kept replies, default 8, set before the include), the codecs struct with `_CODEC` macros, and for each method of the role the functions of generator.md 12.4: `PREFIX_METHOD`, `on_`, `serve_`, `reply_`, `send_`, `finish_`, `fail_`, `put_`, `end_` and `cancel_`. Every handler and callback is given `uint64_t now_ms` (the time of the call into the runtime that led to it, `tpp_link_now_ms`, ABI 1.2); a call function takes `deadline_ms` (0: the default of the method) and gives the call id (`uint32_t *call_id`, NULL allowed); `PREFIX_cancel_METHOD(svc, call_id, now_ms)` cancels an open call of that method; `fail_` with status 0 sends nothing and returns INVALID_ARGUMENT, as does a status outside 0..16 for `fail_` and `reply_`. Role device has the callee side of calls and the publisher side of topics, role host the caller and subscriber side, role both all of them. No heap and no static mutable data: the slots are in the object. A served stream is driven by steps (`start`, `item`, `end`, `failed`, `ended`, and `ready` for a reply stream); `ended` also runs when the call is cancelled, expires or the session is lost, and the slot is free by then. A sender that was told WOULD_BLOCK (the `send_` of a served stream; the `put_` and `end_` of a caller, whose `ready` callback is an argument of the call) is told once when it can send again: the poll of the hub runs the `ready` step after CAN_SEND, never without a refused send before it, so no loop polls for credit. The poll of the hub also consumes the items of a reply stream, retries an END that found no credit and offers the kept replies; a loop steps the link again while `tpp_link_hub_poll` returns non-zero.

A reply that the core refuses with WOULD_BLOCK is kept (spec.md 6.7 and 7.4: when both sides call on one channel in the same turn, each side's own REQUEST holds the channel position, so each handler's reply is refused). `PREFIX_reply_METHOD`, `PREFIX_finish_METHOD` and `PREFIX_fail_METHOD` encode, call the core, and on WOULD_BLOCK take a callee slot, copy the bytes (`uint8_t reply[PREFIX_REPLY_MAX_SIZE]`, the length, the status, a state of none, reply, or finish or fail of a served stream, the channel and an order number; the array is not written when the size is 0) and return OK, which means "taken; sent unless the call ends first". With no free slot they return WOULD_BLOCK as before; a second answer to a call whose answer is kept is NOT_FOUND, as is an answer to a call that is over (the core says it), and `send` after a kept finish is NOT_FOUND too. The event function handles CAN_SEND by setting a flag; `PREFIX_poll` then offers the kept replies oldest first (a newer reply never passes an older one of its channel: a refused one holds back its channel, the other channels go on) and counts as "did something" only a reply that the core accepted, so the documented loop cannot spin. NOT_FOUND or any other answer of the core frees the slot. A call that is cancelled, expires or dies with the session frees its kept reply: a served call that has one is owned by the service (`owns`), so the hub routes CALL_CANCELLED and CALL_EXPIRED to it, also for a unary method, which takes no slot otherwise; for a kept finish or fail the `ended` step does not run (the handler ended that call itself). A unary handler learns nothing more than that: a reply to a call that is over returns NOT_FOUND. The storage is paid by every slot: on a 64-bit host the starter's device object grows from 384 to 712 bytes, a slot from 40 to 80 (`reply` is 24 bytes there, the other new fields 16), 8 slots; the role host, which serves nothing, does not change. Lower `PREFIX_SLOTS` to cut it, as long as the issued calls, the served streams and the replies that can be kept at once fit.

Where the code differs from the document: `call_ctx` has one more private member, `svc`, the service that holds the call (generator.md 7.2 shows the flat struct without it, and 12.7 does not name it).

The golden cases are the six service cases of the table unit (also `_device` and `_host`, now with target `c+cpp`) and `stream_service` (the Pump of every stream shape, also for each role). tests/compile.rs compiles every golden file as C11 with the runtime's warnings. tests/service_e2e.rs (also the time given to every callback, a replay sent from its start and ready steps, a cancel of a unary call and of a stream through the generated cancel functions, a caller deadline of 150 ms that ends at that time, and `fail` and `reply` with the statuses 0, 17 and -1) generates the two services of two_services_one_package for device and host (the host with other prefixes, so that both link into one process), links them with the runtime core and hub and runs the programs of tests/e2e/service over a memory wire: topic, both unary calls, a reply stream with a slow consumer, a failed start, a cancel and a lost session reaching `ended` once, and the hook of the application seeing each event once. tests/pump_e2e.rs (also the ready step: exactly one for a refused send once the credit is back, none without a refused send, the caller deadline of a Pull) runs the three stream shapes of the Pump (stream_service, role device and host over the memory wire): the items of Push and Chat in both directions in order, credit with a slow consumer on each side, the final reply, a failure from the device (the call ends with its status, no `ended`) and from the host (a cancel reaches `ended` once), the END step of Chat answered BUSY while the host has no room and delivered again after CAN_SEND, and a Pull whose deadline passes (`ended` once, the next call is served). tests/twoway_e2e.rs runs the case `twoway` (two methods in each direction on two channels): both sides call on one channel in one turn and both calls end OK with each handler run once; built with three slots (`-DRELAY_LINK_SLOTS=3u`: two issued calls and one kept reply) the reply function returns WOULD_BLOCK when none is free; a kept reply is dropped when its call is cancelled, expires or the session is lost, and a reply to a call that is over returns NOT_FOUND. tests/service_nostream.rs builds the runtime and the generated files of service_e2e.rs with `-DTPP_LINK_STREAMING=0` and runs the topic and the unary members (the stream method is refused with UNSUPPORTED). The shared build is in tests/support/two.rs. tests/cpp_pump.rs does the same in C++ for Push (a request stream) and Chat (bidi) of the case cpp_stream, with the generated `stream.service.hpp` over runtime-cpp's memory wire (tests/e2e/cpp_pump: the hand-written messages, the two ends in world.hpp, the scenarios in main.cc): items both ways in order, credit with a slow consumer on each side, the final reply, a failure from the device and a cancel from the host (`Step::Ended` with `Rpc::Cancelled`, once).

Several services in one program (tests/service_multi.rs): the two Thermometers of two_services_two_packages, generated for role=device and for role=host (the host with other prefixes and file names), are linked into one process and run over the memory wire with every member in both roles; the tables of both sides are equal (`_Static_assert` and a compare of the prefix digests); a host of another table (the package b alone, or for two_services_one_package the starter alone, against the device of service_e2e.rs) gets EV_NAMES_DIFFER on both sides with agreed 0, its calls return UNKNOWN_ID and no handler runs. The session does open: api.md 6.3 says names that differ do not close it. Two services with one short name need a `c_prefix` each (the plugin says so when they have the same one).

## The C++ service API

Under `api=service` the cpp target also writes, for each service, `STEM.service.hpp` (STEM is the `file_stem` of the service), next to the flat `STEM.link.hpp`, which stays as it is. A program includes one of the two (they declare the same names; unlike C there is no `#error`, the compiler refuses the second declaration). generator.md 12.6 states this and the file names, and `SERVICE_SUFFIX` in src/emit/cpp_service.rs is the one place that names the infix. The file includes the table unit of the run (`NAME.table.hpp`) and the payload headers, and holds, in the C++ namespace of the service: the `kNameMaxSize` constants of its payloads; for each method the descriptor of the flat layer (`kName`: `Topic`, `Method`, `RequestStreamMethod`, `ReplyStreamMethod` or `BothStreamsMethod`, with `.acknowledged = true` for an acknowledged topic) and, for a call or a stream, `kNameDeadline`; the witness `SERVICECodecs`; and the class `SERVICE` with `Codecs`, `kMaxMessage`, `kMaxReplySize` (the largest encoded reply of the methods the role serves with one reply; an application may size `Limits::scratch` by it) and `kStreamWindowNeeded` of the service (static members, so that two services of one namespace can be included in one program), `kHandlersNeeded` (of the role: the topics it subscribes and the methods it serves), `Fits` (channels of every method, `max_message`, `stream_window`), two `Use` (a `LinkBase&`, and a handle with `operator->` such as a Connection), `status()` and one accessor for each method, named exactly after it, that makes the port of the role: role=device `TopicPublisher`, `UnaryCallee`, `ClientStreamCallee`, ...; role=host `TopicSubscriber`, `UnaryCaller`, ...; role=both `TopicPort`, `UnaryPort`, ... The accessor holds a `Binding` (the link and the result of `Use`), no heap, no protocol logic; `kHandled` (private) lists the ids that `Use` takes handler entries for. The proto comment of a service or a method is in the doc comment of its names. A method called `Use`, `Fits`, `Codecs`, `status` or after the service is an error (src/model/cpp_names.rs).

The golden cases are the cases of the table unit (starter, two_services_one_package, two_services_two_packages, each also `_device` and `_host`), `cpp_acme` (the starter and the Device of generator.md 12.11 with the `link.lock` of the starter, table acme: the ids 32 to 35 of the document), `cpp_stream` (the Pump of every shape), both also for role=device and role=host, and the error case `cpp_member_clash`. tests/compile.rs compiles every golden header as C++20 with the runtime's warnings. tests/cpp_service.rs checks the ports and `kHandlersNeeded` of every golden against `model::members` for each role; checks that the three headers of `link/tests/service` in runtime-cpp (the table unit and the two service headers) are the golden files of `cpp_acme`; compiles tests/e2e/cpp_service/roles.cc for each role (the operations of its side compile, those of the other side do not exist); and builds the runtime's memory driver and runs the device and host programs of generator.md 12.11 of runtime-cpp (`link/tests/service`, the device once on each end of the wire) with the headers the plugin wrote. It needs clang and the runtime checkout at HEAD (LINK_RUNTIME_CPP, LINK_E2E_SKIP=1 skips it).

Several services in one program (tests/cpp_services.rs): two_services_one_package (both services in ONE C++ namespace, so `kMaxMessage` and `kStreamWindowNeeded` must be class members) and two_services_two_packages, each for role=device and role=host (the host with other namespaces and file names, `cpp_namespace` and `file_stem` of link.yaml), included in one program and run over the memory wire of runtime-cpp: every member of every service in both roles, tables equal (`static_assert`), the session open on all names, and a host of another table (the starter alone, the package b alone) with "names differ" and `UnknownId` for its calls. The programs are in tests/e2e/cpp_services.

## Streaming methods

A client-streaming, server-streaming or bidirectional method is a model item (`Item.shape`: unary, client_stream, server_stream, bidi_stream). Its lock entry has the kind word `client_stream`, `server_stream` or `bidi_stream`, so the shape is part of the entry hash and a method that changes shape gets a new id (a warning says so). It is an acknowledged call: `kind: topic` on it is the error "a streaming method cannot be a topic", `delivery: best_effort` the error of any call, `deadline_ms` is the deadline of the whole call. `input` and `output` are the types of the request and of the reply, or of each item; both are checked against `max_message`. A stream that shares its channel with another live method gets a warning (a stream holds the in-flight position of its channel, spec.md 7.7).

What api=flat writes for a stream (generator.md is silent; this is the plugin's choice): C the macro `PREFIX_ID_NAME` and the `..._MAX_SIZE` macros of its two payloads, C++ the constant `kNameId` and the `k..MaxSize` constants, Kotlin `NAME_ID` and the largest sizes per direction. No wrapper, no handler, no codec, no dispatch case: the C dispatch answers the id UNKNOWN_ID. The service API writes the stream members (the Kotlin one is described below).

## A topic's reply

A topic may reply `google.protobuf.Empty` or a message with no fields (generator.md 10.7); any other reply is the error "a topic must return google.protobuf.Empty or a message with no fields, found X". The lock entry and the schema digest of a new topic carry the reply name the proto gives; the reply size is 0; no emitter writes anything for it.

## Several services, the table unit and the refusals

One run is one table (generator.md 12.13): all service protos of an application in one run, with one link.yaml and one link.lock. Keys of link.yaml for it:

- `services[].file_stem`: the path without extension of `NAME.link.h`, `.link.c`, `.link.hpp` of the service. Default: with one service the proto path without `.proto`; with several the directory plus the service name, in snake_case under api=flat (the names the files always had) and as written under api=service (generator.md 2.4).
- `services[].go_package`, `services[].go_name`, `table.go_package` and the top-level `go_packages`: the Go names of the go target (see "The go target").
- `services[].rust_dir`, `services[].rust_name`, `table.rust_dir` and the top-level `rust_crate` and `rust_paths`: the Rust names of the rust target (see "The rust target").
- `table.name` (snake_case, default `link`), `table.c_prefix` (default NAME_table), `table.cpp_namespace` (default NAME_table), `table.kotlin_package` (default NAME), `table.kotlin_name` (default the upper camel case of NAME plus Table): the names of the table unit.
- `removed_services`: a list of service full names that were removed on purpose.

The table unit is written under `api=service` only, once for the run, in the root of the output: C `NAME.table.h` and `NAME.table.c` (macros, the prefix digests and a `tpp_link_table` value; the header includes `tpp/link_hub.h` of runtime-cpp), C++ `NAME.table.hpp` (namespace of `table.cpp_namespace`: `kTableSize`, digests, `kNames`, `kRetired`, `kChannelsNeeded`, `kMaxMessage`, `kStreamWindowNeeded`, `kHandlersNeeded`, `Fits`) and Kotlin `PACKAGE/OBJECT.kt` (`NAMES_COUNT` ... `config`, `check`; `check` needs `Link.config`, which runtime-kotlin does not have yet). `kHandlersNeeded` depends on the role (the sum of the services' handlers plus the retired ids); every other number is the same for every role and equals the number in the service files of the same run (tests/table.rs). With api=service the contract also has `stream_window_needed`.

Errors (generator.md 12.13.4, exact texts in tests/cases/*/golden/error.txt): two services with the same C prefix, the same macro prefix (`Thermo_link` and `thermo_link`), the same file stem, or the same C++ constant in one namespace; the table unit and a service with the same C prefix (the plugin's own text); a run that would mark every live entry of a service removed, which names the entries and says to name the service in `removed_services` or to generate all protos in one run, in check mode too; a service with live entries whose file is only imported; `removed_services` that names a service with live methods (an error), or one with no live entry (a warning).

Names of one service that meet (generator.md 12.4, 12.13.4 item 5), for role=both so that a proto that generates for one role generates for all: `src/model/clash.rs` takes the list of names that an emitter writes in one scope and refuses a name written twice, naming both methods (or the method and the plugin's own name), the name, the language and the way out. The lists are `c_names.rs` (C: the flat header, and the service header with the private functions of the service `.c` file, which share its file; the families `on_`, `serve_`, `reply_`, `send_`, `finish_`, `fail_`, `put_`, `end_`, `done_`, `attach`, `use`, `call_ctx`, `codecs`, `poll`, the `_steps` types, the macros of ids, deadlines and sizes, and the members of the handlers struct), `other_names.rs` (the C++ constants of a namespace, the namespace of the table unit against a service in it, and the Kotlin members and constants) and `cpp_names.rs` (the members of the C++ service class). `unit_names.rs` runs them for the targets that are on and tells each error once. Two methods of one snake_case name keep the older text of `build.rs` (`PREFIX_NAME: produced by A and B`). The cases are `clash_c_methods`, `clash_c_reserved`, `clash_table_c`, `clash_table_cpp`, `clash_constants` and `clash_cpp_members`. The file names of the table unit (`NAME.table.h`, `.c`, `.hpp`) cannot meet those of a service (`STEM.link.*`, `STEM.service.*`), whatever the stems: their infixes differ; the Kotlin files are checked in `model/kotlin.rs`.

## The model for the emitters of the service API

`model::members::members(service, role)` gives a `ServiceMembers`: for each item the members of that side (`Member`: `Op` publish, subscribe, call or serve; the port type name such as `UnaryCallee`; id, channel, direction, delivery, deadline, request and reply names and sizes; handlers) and the handlers and stream window the service needs. `model::table::Table` (`Model.table`) holds the numbers of the whole link. `generate::model(request_bytes)` builds the Model without writing a file. tests/members.rs keeps a snapshot of the starter's members for the three roles (`tests/snapshots/members_starter.txt`, `LINK_UPDATE=1` rewrites it).

## Parameters

| Parameter | Values | Default |
| --- | --- | --- |
| target | c, cpp, contract, kotlin, go, rust, swift, nanopb, joined with + (only + is promised; the plugin also reads a comma before a token without = and ; as separators) | required |
| config | path of link.yaml | none |
| lock | path of link.lock | link.lock next to config, else none |
| lock_mode | update, check | update |
| role | device, host, both | both |
| api | service, flat | service (the constant `DEFAULT_API` in src/opts.rs; one place). See "The default API" below |
| facts | path of a kiln facts file, or context | none |
| c_include | proto=header, per proto file | foo/bar.proto becomes foo/bar.pb.h |

### The default API

The service API is the default (`api=service`); `api=flat` is the lower layer, still available, and writes what the plugin always wrote. What each writes for a run:

| target | api=flat | api=service (the default) |
| --- | --- | --- |
| c | `STEM.link.h`, `STEM.link.c` for each service | the same two files, and beside them `STEM.service.h`, `STEM.service.c`; once for the run `NAME.table.h`, `NAME.table.c` |
| cpp | `STEM.link.hpp` for each service | the same file, and beside it `STEM.service.hpp`; once for the run `NAME.table.hpp` |
| kotlin | one file for each service (`PACKAGE/NAME.kt`) | one file for each service, with the same name and the service API in it; once for the run the table unit `PACKAGE/OBJECT.kt` |
| go | not written: `api=flat` with the target go is an error | one file for each service (`DIR/NAME.link.go`); once for the run the table unit `DIR/NAME.table.go` |
| rust | not written: `api=flat` with the target rust is an error | one file for each service (`DIR/NAME_link.rs`); once for the run the table unit `DIR/NAME_table.rs` |
| swift | not written: `api=flat` with the target swift is an error | one file for each service (`STEMLink.swift`); once for the run the table unit `NAMETable.swift` |
| contract | the contract file `*.link.json` of the run | the same file, with `stream_window_needed` |
| nanopb | `PATH.options` for each proto file that declares a message the link carries | the same files (the target does not depend on `api` or `role`) |

A program includes the flat header or the service header of a C or C++ service, never both (they declare the same names; the C service header says `#error` when the flat one is included). The golden cases that show the flat layer have `api=flat` in their params, so that their files are what they were before the default changed; the cases of the service API have `api=service`.

Relative paths are opened from the working directory of the process that runs the plugin. An input that is not a
CodeGeneratorRequest is an error on stderr and exit code 1; every other error is in the response.

## The nanopb target

`target=nanopb` writes the nanopb options file of each proto file that declares a message the link carries: `acme/thermo/v1/thermo.proto` gives `acme/thermo/v1/thermo.options` in the output directory, with one line for each bounded string (`max_length`, bytes without the terminating zero), bytes (`max_size`), repeated field and map (`max_count`, and the key and value of a map entry), all computed from the buf.validate bounds that the size already uses. Nanopb finds the files with one `--nanopb_opt=-IOUT`, OUT being the output directory of the plugin. A message that no live method carries has no line, and the file says so. generator.md 8.1 states the lines, the name and the place, and 8.2 the sizes (nanopb's `TYPE_size` is equal to `NAME_MAX_SIZE` or larger, never smaller). The emitter is src/emit/nanopb_options.rs and nothing else reads it. The cases are `nanopb_options` and `starter_nanopb`; tests/refusals.rs pins the seven texts of an unbounded field; tests/nanopb.rs runs the real nanopb on both cases:

```sh
LINK_NANOPB=/path/to/nanopb LINK_NANOPB_PYTHON=/path/to/venv/bin/python3 cargo test --test nanopb -- --nocapture
```

Without the two variables it prints one SKIPPED line; `LINK_NANOPB_REQUIRE=1` makes that a failure. The test only reads the nanopb folder and writes under cargo's target directory.

## Tests

```sh
cargo test                                   # golden, kotlin, go, compile, wire, request, facts, lock, config, digest, end to end (no unit tests in src/)
LINK_GO_RUNTIME=/path/to/runtime-go/link LINK_GO_REQUIRE=1 cargo test --test go_vet --test go_e2e   # the Go goldens against the real runtime
LINK_RUST_RUNTIME=/path/to/runtime-rs/link LINK_RUST_REQUIRE=1 cargo test --test rust_check --test rust_e2e   # the Rust goldens against the real runtime
LINK_UPDATE=1 cargo test --test golden       # rewrite tests/cases/*/golden; read the diff
cargo clippy --all-targets -- -D warnings && cargo fmt --check
RUSTDOCFLAGS="-D missing_docs" cargo doc --no-deps
./check_line_count.sh                        # no source or test file above 200 lines
kiln plugin test                             # testdata/thermometer under kiln and protoc
```

Lint (tests/lint.rs): every case of tests/cases passes `kiln -D warnings` with no rule off, except the cases listed in
tests/not_linted.txt, which gives the reason of each. A case in neither set, a listed case that no longer exists and a
listed case that now passes all fail the test. Add a new case with a proto that passes lint, or list it with a reason.
The case stream_lint (a Recorder with a client stream, a server stream and a bidirectional stream, in the style of the starter) is the one streaming service that is linted; the other streaming cases are listed.

A case may have a `lib/` directory of protos that are only imported (never generated), for the refusal of an imported-only service. The cases of the service API (starter, two_services_one_package, two_services_two_packages, each also as `_device` and `_host` with the C++ table unit that depends on the role) have `api=service` in their params (every other case that shows the flat layer has `api=flat`); tests/starter.rs keeps the copies of the starter byte for byte those of examples/starter; tests/order.rs runs a multi-service case with the files in the other order; tests/table.rs compares the table unit with the service files (the Kotlin one with the C table unit). Every Kotlin golden is listed in runtime-kotlin; a new case that it does not list yet is named in `WAITING` of tests/kotlin.rs (the list only shrinks, and it is empty now).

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