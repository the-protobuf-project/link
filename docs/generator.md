# protoc-gen-link: generator design

Status: built in plugin/ (see plugin/README.md); where the first pass and this document differed, this document now states the rule the code implements. Names with the prefix tpp_link_ and the namespace tpp::link are provisional; api.md owns them. Digest bytes are exact: the numbers of 5.3 and 5.4 are the golden values of the plugin's digest unit tests. Sections 12 and 13.1 and 13.2 are built (2026-12-27): the service API in C, C++ and Kotlin, the table unit, the hub and the refusals of several services. What in them is still design only or has no test is in the list "Not done yet" at the end of this document. The adapters of 13.3 are built (runtime-cpp link/adapters/nanopb and runtime-kotlin link/adapters/protobuf); the docs target of section 14 is design only: not implemented yet (2026-12-27).

## 1. Scope and non-goals
protoc-gen-link reads one or more proto services and writes typed Link code: an id table, typed publish and call functions, handler types, buffer sizes, and digests of the table and of the payload schemas. It also owns link.lock, the file that fixes ids.

| In scope | Not in scope |
| --- | --- |
| Id table with names, kinds, directions, channels, and the three streaming shapes (12.3) | Message encoders and decoders. Buffers or nanopb make them; generated code calls them through the Codec interface |
| Typed C and C++ wrappers over the runtime API, and the service API of section 12 (the service object of each language, the table unit) | Any runtime logic: the runtimes never import generated code |
| link.lock assignment and check, and the nanopb .options file under `target=c+nanopb` (section 8; Buffers will own the file later, proposal 0029) | The nanopb messages themselves (the .pb.h and .pb.c): nanopb's own generator writes them |
| Prefix digests and schema digest | The payload adapters of 13.3 (nanopb, protobuf): optional folders of the runtimes, not generated code (both are built: runtime-cpp link/adapters/nanopb, approved 2026-12-27, and runtime-kotlin link/adapters/protobuf) |
| contract target: the resolved Model as JSON | Kotlin message classes and codecs: the Kotlin target takes the codecs from the caller (section 7.4) |

Independence rule: every runtime stays usable by hand. A table of ids, written by hand, with one constant digest, must work. The generator removes typing and mistakes; it adds no feature the runtime needs.

Implementation: Rust, edition 2024, stable, in link/plugin, with no dependencies at all (a wire reader, a JSON reader, a YAML subset and SHA-256 are written by hand, so the plugin runs under protoc, buf and kiln on the request alone; the kiln-abi crate is not used). Builds with Bazel (rules_rust) and cargo. No source file is longer than 200 lines.

## 2. Input
### 2.1 From the request
| Read | Used for |
| --- | --- |
| Services and methods (IR service.methods, in file order) | one candidate per method; full name = package.Service.Method |
| Method input and output names | payload types; both must resolve to messages |
| Method client_streaming and server_streaming | the two flags give the kinds client_stream, server_stream and bidi_stream (section 12.3); the plugin has them as items of its model since 2026-12-27 |
| Messages, fields, enums (IR) | the schema digest (5.4) and the size computation (section 8) |
| Field type, type_name, cardinality, map_key, number, expanded, delimited, required | canonical descriptor (5.4). The plugin resolves the edition features itself from the descriptors (the defaults of the syntax or edition, then file, message and field features), so protoc and kiln give the same digest |
| Resource patterns (IR Resource.patterns), reached through the aip.resource fact | the topic subject for the gateway, written to the contract target only; it is never on the wire |
| Parameters on the command line | 2.3 |

Imported-only files give types, no services, no comments in the output. In v1 the plugin reads the descriptors of the request, not the IR; the IR would be needed only for resource patterns (2.2), which are not produced yet.

### 2.2 From kiln facts
| Fact key | Scope | What it gives | Use |
| --- | --- | --- | --- |
| aip.method_class | method | get, list, create, update, delete, ..., custom | reported in the contract target (item field method_class); it never changes a kind |
| aip.resource | method | the resource the method works on, or null | contract item field resource (the name, or null). The subject pattern needs IR patterns and is not produced yet |
| aip.idempotent, aip.read_only | method | calling twice equals once; changes nothing | contract item fields idempotent and read_only; a call that is not idempotent gets the comment "Not idempotent: do not retry above Link." in the C header (the C++ header has none) |
| aip.bounds | field | {length, bytes, items, value, each}; numbers as decimal text for value | not read in v1: the sizes of section 8 come from the buf.validate options in the descriptors of the request, which hold the same bounds, so a protoc run gives the same sizes as a kiln run |
| aip.summary | any | first sentence of the comment | doc comment on the generated C function and the item field doc of the contract |

Where the facts come from. The plugin is a protoc plugin on its own, so it takes facts only when asked, and the output is then the same under kiln, protoc and buf:

| Parameter | Source |
| --- | --- |
| facts=PATH | a file in the shape of "kiln --emit=facts" (format "kiln.facts.v1"; only the nodes of kind method are used, the other nodes are ignored). Another format is an error |
| facts=context | the same JSON from the member facts of the Context that kiln attaches to the request (field 536870911). Under protoc there is no Context and this is an error |
| none | the plugin guesses (below) and does not look at the Context |

(The kiln-abi helpers facts_file and ir_file are not used: the plugin has no dependencies and reads the whole facts text.) A fact that is missing, for one method or for the whole run, is "no information": the item keeps the plugin's own guess for that field, and the contract names the field in the item's derived list (sorted). A fact that is present always wins over the guess, also when they differ (a method with idempotency_level IDEMPOTENT and aip.idempotent false is not idempotent). The guesses:

| Item field | Guess without the fact |
| --- | --- |
| doc | the first sentence of the leading comment |
| idempotent | idempotency_level is IDEMPOTENT or NO_SIDE_EFFECTS |
| method_class | get, list, create, update or delete when the method name starts with Get, List, Create, Update or Delete; else custom |
| read_only | idempotency_level is NO_SIDE_EFFECTS |
| resource | null |

The contract's top-level member facts is "kiln.facts.v1" when facts were given and "none" otherwise. A missing aip.bounds on a string or bytes field is an error (section 3) whatever the facts say, because the bounds come from the options. Link has no kiln fact for "topic": the intent comes from link.yaml.

### 2.3 Parameters
| Parameter | Values | Default |
| --- | --- | --- |
| target | c, cpp, contract, kotlin, go, rust, swift, nanopb; several targets are joined with + (target=c+cpp+contract+kotlin+go+rust+swift+nanopb). go, rust and swift have only the service API: api=flat with one of them is an error (12.15, 12.16, 12.17). nanopb writes the nanopb .options files (8.1) and is independent of role and api. docs (section 14) is not implemented yet (2026-12-27) | required |
| api | flat, service: the service API of section 12 in each target; flat is the output of 7.2 to 7.4, byte for byte, the lower layer that the service API is built on | service (the constant DEFAULT_API in src/opts.rs holds it, one place to change) |
| config | path of link.yaml | none (defaults of 2.4) |
| lock | path of link.lock | link.lock next to config, else none |
| lock_mode | update, check | update |
| facts | path of a kiln facts file, or context (2.2) | none |
| role | device, host, both | both |
| c_include | include line for the nanopb or Buffers header of the payload types, per file, as proto=header pairs | derived: foo/bar.proto becomes foo/bar.pb.h |

The default of api is service, in every language. api=flat stays available as the lower layer: it is the output of section 7, which the service API calls, and hand-written code and the independence rule of section 1 use it. Nothing is released yet, so sections 12 to 14 show one way, the service API. What each value writes: api=flat writes the files of 7.2 to 7.4 and no table unit. api=service writes, for each service, in C `NAME.service.h` and `NAME.service.c`, in C++ `NAME.service.hpp`, next to the flat `NAME.link.h`, `.link.c` and `.link.hpp`, which are written as under api=flat and declare the same names (a program includes one of the two: the service header says #error when the flat guard is defined); in Kotlin the service file has the name of the flat file (`PACKAGE/NAME.kt`) and takes its place, with the service API in it and the numbers of the whole link in the table unit; and once for the run the table unit (7). `SERVICE_SUFFIX` in src/emit/c_service.rs and src/emit/cpp_service.rs is the one place that names the infix. An explicit api=flat or api=service applies to every target of the run.

Separators. protoc and kiln both give the plugin one string, the options joined with commas, so a comma cannot separate the targets of one option: the document writes target=c+cpp+contract. The plugin also reads ; as a separator, and a token without = right after a target option as one more target (target=c,cpp works, observed under protoc and under kiln 0.3.0 with -C link.target=c,cpp), but only + is promised. Several -C values reach the plugin joined with commas. Paths (config, lock, facts) are opened relative to the working directory of the process that runs the plugin: protoc's own. Under kiln 0.3.0 and v0.4.5 a relative path was not found by "kiln plugin test", so a kiln test case uses absolute paths or none.

Unknown parameters are errors. Under kiln they are passed with -C link.KEY=VALUE (9.1); under protoc as --link_opt or the part before the colon in --link_out.

### 2.4 link.yaml: full schema
Strict: an unknown key anywhere is an error naming the key and line. Rules match the full method name by glob: * matches within one name segment (not across a dot), ** matches across dots, ? one character. First matching rule wins, in file order. A rule that matches nothing is a warning on stderr (never in any output file).

| Key | Type | Default | Meaning |
| --- | --- | --- | --- |
| version | string | required | must be v1 |
| max_message | int | 1024 | largest payload; a message that can be larger is an error (section 8) |
| codec | string | protobuf | only protobuf in v1; any other value is an error |
| defaults.call.channel | int 1..15 | 2 | |
| defaults.call.direction | host_to_device, device_to_host | host_to_device | who calls |
| defaults.call.deadline_ms | int 1..2097151 | 5000 | default deadline constant; the caller may pass another |
| defaults.topic.channel | int 1..15 | 1 | |
| defaults.topic.direction | same | device_to_host | who publishes |
| defaults.topic.delivery | best_effort, acknowledged | best_effort | |
| services[].match | glob on service full name | | |
| services[].c_prefix | identifier | snake_case of service name plus _link | prefix of every C symbol |
| services[].cpp_namespace | a::b | package segments plus link | |
| services[].kotlin_package | a.b.c | the proto package plus .link (link when there is no package) | package of the Kotlin file, and its directory (7.4); a segment must not be a Kotlin keyword |
| services[].kotlin_name | identifier | the service name as written plus Link | name of the Kotlin object and of the file NAME.kt; must not be a Kotlin keyword |
| services[].file_stem | path without extension | with one service in the run: the proto file path without .proto; with several: the directory of its file plus the service name, as written under api=service (acme/thermo/v1/Thermometer) and in snake_case under api=flat (acme/thermo/v1/thermometer, the names the files had before the service API) (section 7) | NAME of the files NAME.link.h, NAME.link.c and NAME.link.hpp of this service, and under api=service of NAME.service.h, NAME.service.c and NAME.service.hpp. Needed only when two services of a run would write the same file (12.13.4) |
| services[].go_package | a/b/link or a/b/link;name | the proto package with dots as slashes, plus /link (link when there is no package) | directory of the Go file of this service (12.15), and after a semicolon its package name (default the last element); not a Go keyword |
| services[].go_name | exported identifier | the service name as written, in exported spelling | name of the Go service type, prefix of the names of its package, and with its snake case the file NAME.link.go |
| services[].rust_dir | a/b | the proto package with dots as slashes (empty when there is no package) | directory of the Rust file NAME_link.rs of this service below the output root (12.16) |
| services[].swift_name | an upper camel case identifier | the service name | the stem of the Swift names and of the file STEMLink.swift (12.17) |
| services[].rust_name | upper camel identifier | the service name as written, in the upper camel case of prost-build | name of the Rust service type, prefix of its port types, and with its snake case the file NAME_link.rs; not Self |
| table.name | snake_case identifier | link | the name of the table unit of a run (12.13.2): the files NAME.table.h, NAME.table.c and NAME.table.hpp in the root of the output, the C prefix NAME_table, the C++ namespace NAME_table, the Kotlin package NAME and the object of the upper camel case of NAME plus Table. |
| table.c_prefix | identifier | NAME_table | prefix of every C symbol of the table unit; its upper case is the prefix of its macros. |
| table.cpp_namespace | a::b | NAME_table | namespace of the C++ table unit. |
| table.kotlin_package | a.b.c | NAME | package of the Kotlin table unit and its directory; a segment must not be a Kotlin keyword. |
| table.go_package | a/b or a/b;name | NAME | directory and package name of the Go table unit NAME.table.go (12.15) |
| table.rust_dir | a/b or empty | empty: the output root | directory of the Rust table unit NAME_table.rs (12.16) |
| table.kotlin_name | identifier | the upper camel case of NAME plus Table (LinkTable) | name of the Kotlin object and of the file NAME.kt of the table unit; must not be a Kotlin keyword. |
| go_packages | map from a proto file to a Go import path (and after a semicolon the package name) | empty | the Go package of the messages of a file that has no option go_package (12.15); the option wins |
| rust_crate | module path | `crate` | the path in front of the modules of the Rust payload types that rust_paths does not name: `crate::pb`, `my_protos`, `::my_protos`, `super::pb` (12.16) |
| rust_paths | map from a proto package to a Rust module path | empty | the module of the messages of a package, used as written (`acme.thermo.v1: crate::gen::thermo`); the module that prost-build would derive is the default (12.16) |
| removed_services | list of service full names | empty | the services that were removed from the application on purpose: without them in this list, a run that would leave a service with no live entry is refused (12.13.4). |
| methods[].match | glob on method full name | required | |
| methods[].kind | topic, call, skip | call | skip = no id, no code |
| methods[].direction | as above | per kind default | |
| methods[].channel | int 1..15 | per kind default | |
| methods[].delivery | best_effort, acknowledged | per kind default | a call must be acknowledged; best_effort on a call is an error. A topic may be acknowledged: the C publish function then passes TPP_LINK_PUB_ACK, the C++ constant gets .acknowledged = true, and the comment line of the topic says acknowledged. A best-effort topic passes flags 0 |
| methods[].deadline_ms | int | default | calls only |
| methods[].renamed_from | full name | none | keeps the id of an entry renamed from this name (4.2) |

Example:

```yaml
version: v1
max_message: 256
defaults:
  call: {channel: 2, direction: host_to_device, deadline_ms: 5000}
  topic: {channel: 1, direction: device_to_host, delivery: best_effort}
services:
  - match: "acme.thermo.v1.Thermometer"
    c_prefix: thermo_link
methods:
  - match: "acme.thermo.v1.Thermometer.Reading"
    kind: topic
  - match: "acme.thermo.v1.Thermometer.Debug*"
    kind: skip
  - match: "acme.thermo.v1.Thermometer.SetInterval"
    deadline_ms: 2000
```

The keys table, services[].file_stem and removed_services are for a run with several services (12.13): the first names the table unit of the run, the second resolves two services that would write one file, the third names a removal. The plugin reads and checks all three (2026-12-27; the cases cpp_acme and kotlin_acme for table, two_services_two_packages for file_stem, removed_service_ok and removed_service_live for removed_services).

```yaml
table:
  name: acme          # files acme.table.h, acme.table.c, acme.table.hpp; C prefix acme_table; Kotlin acme/AcmeTable.kt
removed_services:
  - acme.legacy.v1.OldSensor   # this service is gone on purpose: its live lock entries become removed
```

Without link.yaml: every unary method is a call on channel 2, acknowledged, host_to_device, deadline 5000 ms; nothing is a topic. A topic method must reply google.protobuf.Empty or a message with no fields (the payload is the input; a topic has no reply on the wire, so the size of the reply is 0 in both cases); otherwise it is an error. The plugin accepts both since 2026-12-27 (plugin/tests/cases/topic_reply_message and topic_reply_error).

**The default of a method that returns google.protobuf.Empty.** Without a rule that says otherwise such a method is a call, acknowledged, host to device (the rule above). For a sensor reading that is the wrong direction, so the generator keeps the default and warns, once per method, on stderr (never in an output file): the message names the method by its full name, says that it became an acknowledged call from host to device, and shows the lines that make it a topic from device to host:

```text
protoc-gen-link: warning: acme.thermo.v1.Thermometer.Reading returns google.protobuf.Empty and no rule of link.yaml names it: it became an acknowledged call, host to device. To make it a topic from device to host, add this to link.yaml:
methods:
  - match: "acme.thermo.v1.Thermometer.Reading"
    kind: topic
    direction: device_to_host
To keep the call and silence this warning, name it in a rule with kind: call.
```

A rule whose `match` is the full name of the method, with no wildcard, silences the warning whatever it says (kind: topic, kind: call, or only a deadline): the author has looked at the method. A glob rule does not: it also matches methods nobody looked at, so `match: "a.b.Svc.R*"` with `kind: call` still warns for each Empty-returning method it catches; a glob with `kind: topic` or `kind: skip` makes the method no call, so there is nothing to warn about. A method that returns a real message is never warned about, and neither is one that returns a message with no fields (10.8).

## 3. The resolved Model
Built once in model/. Targets only spell names. Every default and every check is here.

<p align="center">
  <img src="assets/generator-model.svg" alt="The plugin reads the request, link.yaml, the lock and optional facts, builds one Model with every default and check, and the targets only spell names from it." width="900">
</p>

| Level | Field | Content |
| --- | --- | --- |
| Model | services | in the order of the files to generate sorted by path, the services of a file in file order |
| | entries | all lock entries in position order, live and removed |
| | digests | d(0..n), schema digest, as u32 and hex |
| | warnings | never in output |
| | channels_needed | highest channel used + 1 |
| | table | the per-link values of the run, one for the whole run: the name of the table unit (2.4), n, d(0..n), the schema digest, channels_needed, stream_window_needed (1 when any live item streams, else 0), the largest payload of the table, the removed ids, and the sum of the handlers the services need (12.13.2). The plugin has them as `Model.table` (src/model/table.rs); under api=flat every service file still repeats the numbers of the whole table (7) |
| | facts | kiln.facts.v1 when facts were given, else none |
| Service | full_name, name (snake_case), package, file, doc | |
| | c_prefix, cpp_namespace, file_stem | defaults of 2.4 |
| Item (one per live method) | position, id | from the lock |
| | kind | topic or call |
| | full_name, name (snake_case), doc (aip.summary) | |
| | direction, channel, delivery, deadline_ms | defaults applied |
| | input, output | MessageRef: proto full name, file, size |
| | idempotent, read_only, method_class, resource, derived | from facts (2.2); derived lists the fields that are the plugin's guess. The subject of a topic (IR patterns) is not produced yet |
| MessageRef | full_name, file, max_size, fixed | max encoded bytes (section 8); fixed if the size cannot vary |
| Entry (lock) | position, id, kind, name, input, output, hash, digest, removed, created_as | 4.1 |

Errors decided in the Model (all stop generation, all name the proto element):

| Case | Example message |
| --- | --- |
| A streaming method as a topic | acme.thermo.v1.Thermometer.ReplayReadings: a streaming method cannot be a topic (a streaming method is an acknowledged call: `delivery: best_effort` gives the error of any call, section 12.3) |
| Topic with a real response | acme.thermo.v1.Thermometer.Reading: a topic must return google.protobuf.Empty or a message with no fields, found acme.thermo.v1.Ack |
| Unbounded string, bytes, repeated or map | acme/thermo/v1/thermo.proto: acme.thermo.v1.Reading.label: string has no bound; add (buf.validate.field).string.max_len. The text names the file, the field by its full name and the type that has no bound, then the rule to add: `string.max_len`, `bytes.max_len`, `repeated.max_items`, `map.max_pairs`; for an element or a map side it is `repeated.items.string.max_len`, `map.keys.string.max_len`, `map.values.bytes.max_len` and so on. The seven texts are pinned in tests/refusals.rs |
| Payload too large | acme.thermo.v1.Snapshot: needs at most 1100 bytes, max_message is 1024; used by acme.thermo.v1.Thermometer.Get, acme.thermo.v1.Thermometer.Put |
| Recursive message | acme/thermo/v1/thermo.proto: acme.thermo.v1.Node: message contains itself through field child; a bound cannot be computed |
| Best effort call | acme.thermo.v1.Thermometer.SetInterval: a call must be acknowledged (link.yaml line 14) |
| Channel out of range | acme.thermo.v1.Thermometer.Reading: channel 16 is not in 1..15 (channel 0 is Link's control channel) |
| Deadline out of range | acme.thermo.v1.Thermometer.SetInterval: deadline_ms 0 is not in 1..2097151 |
| Two methods, same C name | thermo_link_set_interval: produced by acme.thermo.v1.Thermometer.SetInterval and acme.thermo.v1.Thermometer.SetInterval2 |
| The set of services of a run (12.13.4) | two services with one C prefix, macro prefix, file stem, Kotlin file or C++ name; a service whose live lock entries would all become removed; a service with live lock entries whose file is only imported; a wrong removed_services; two names of the service API of one service, or a method that meets a name of the plugin, in C, C++ or Kotlin (12.4), for every role. The conditions and the exact texts are in 12.13.4 |
| Unknown key in link.yaml | link.yaml line 9: unknown key "chanel" in methods[1] |
| Rule needs a missing method | link.yaml line 12: renamed_from "acme.thermo.v1.Thermometer.Old": no live lock entry has this name |
| Lock errors | see 4.2 |

Warnings (stderr only): a rule that matched nothing; a channel above the default runtime channel count (4), with the constant channels_needed in the output so a build can check it; a kind change, or a change of the input or output type, of an existing name (4.2).

How the errors are reported. One run collects all its errors and stops before it writes any file. They go into the error member of the CodeGeneratorResponse, one per line, in this order: methods in file order (streaming, topic output, delivery, channel, deadline), then sizes (max_message, unbounded fields, recursion), then C name collisions, then the lock. The errors about the set of services (12.13.4) take their place there: the clashes with the C name collisions, the removals with the lock. protoc prints the text after "--link_out: "; kiln shows the plugin's text. The texts of the table are the exact texts, with two details: size errors of fields and messages begin with the proto file name and ": ", and the best-effort call error ends with " (link.yaml line N)" only when a rule matched. The max_message check reads the largest encoded size of the input message of every live item and of the output message of every call (a topic has no reply on the wire, so its reply, Empty or a message with no fields, has size 0), without a length prefix, and fails when it is above max_message; a message that is too large is reported once, with the methods that use it, in file order, after "; used by " (for example "needs at most 1100 bytes, max_message is 1024; used by acme.thermo.v1.Thermometer.Get, acme.thermo.v1.Thermometer.Put").

An input that is not a CodeGeneratorRequest (empty, bad wire data, a truncated field, a varint of more than 10 bytes, a length beyond the input, an unbalanced or too deeply nested group, invalid UTF-8 in a string, no file_to_generate, or a file_to_generate that is not among the proto_file entries) has no valid request to answer: the plugin writes "protoc-gen-link: invalid request: not a CodeGeneratorRequest: REASON" to stderr, nothing to stdout, and exits with 1.

## 4. link.lock
### 4.1 Format
YAML, committed, never merged textually (.gitattributes: link.lock -merge). Strict decoding. A list, not a map, so that diffs are line-stable. One entry per table position, in order. Written by the generator only.

```yaml
# link.lock: generated, commit it, do not edit, do not merge textually.
version: 1
entries:
  - id: 32
    kind: topic
    name: acme.thermo.v1.Thermometer.Reading
    input: acme.thermo.v1.Reading
    output: google.protobuf.Empty
    hash: ae41bdde
    digest: a363e209
  - id: 33
    kind: call
    name: acme.thermo.v1.Thermometer.SetInterval
    input: acme.thermo.v1.SetIntervalRequest
    output: acme.thermo.v1.SetIntervalResponse
    hash: c680ba55
    digest: 64eeef38
  - id: 34
    kind: call
    name: acme.thermo.v1.Thermometer.Reset
    input: google.protobuf.Empty
    output: google.protobuf.Empty
    hash: 0a8577f8
    digest: 7fbebb14
    removed: true
```

hash and digest are 8 lowercase hex digits: the first 4 bytes of a SHA-256, in byte order (section 5). The optional key created_as holds the creation text (5.1) of an entry that was renamed with renamed_from (4.2); it is absent otherwise. The position is the line order; id = position + 31 is stored so that a reviewer sees it and a check can compare.

### 4.2 Rules
| Rule | Behaviour |
| --- | --- |
| Assignment | positions start at 1 (id 32), in order of first appearance. New entries of one run are appended, sorted by full name bytewise; so one run gives the same order on every machine |
| Several services | the entries of every service of the run are in the one list of one lock; the new entries of a run are appended sorted by full name across all services, so the result does not depend on the order of the files or of the services. The service of an entry is its name without the last dot segment. The plugin does this today (12.13.1); a run that would leave a service with no live entry is refused unless link.yaml names the removal (12.13.4) |
| Stability | an id never changes and is never reused; an entry is never moved or deleted |
| Removal | a live entry whose name is no longer a live method (deleted, kind: skip, or a rule change) becomes removed: true. The line stays. The runtime answers its id with UNKNOWN_ID, so its position still counts in n |
| Re-adding | a removed name that appears again gets a new entry and a new id; it is never revived. Two entries may share a name only if all but one are removed |
| Rename | a method with a new full name keeps the id only if the first rule that matches the new name has renamed_from OLD, and OLD is a live entry that no current method keeps and that has the same kind, input and output. Then name changes, created_as is set to the old creation text if it was empty, hash and digest stay. No live entry named OLD: error (section 3). An entry with another kind, input or output: warning, and the new name gets a new id. Once the rename is in the lock, the new name is live and the key does nothing: no error, no warning; the rule may stay or go. Without renamed_from: old entry removed, new entry appended (a new id) |
| Kind or message type change | same name, other kind, or same name and kind but another input or output message type: removal plus a new entry with a new id, with a warning. The id never keeps another type: equal NAMES digests must mean equal type names for every id, so that two peers never decode one id as two types |
| Collision | two live entries with one name, two entries with one id, or an id that is not position + 31: error |
| Limit | more than 12256 entries (removed ones included): error. At 12000 a warning |
| Self-check | the lock is read first and verified: hashes match their text (the creation text is created_as when present, else the current fields; renamed entries are checked against created_as), each digest equals d(k) recomputed from the hashes, ids are consecutive from 32. Any mismatch is an error, not a repair: "link.lock entry 33: digest 64eeef38 does not match the recomputed 12ab34cd; the file was edited" |

No lock file: a first run; all positions are assigned. In check mode (9.2) a missing lock is an error.

### 4.3 What a reviewer sees in a diff
| Change in proto or link.yaml | Diff of link.lock |
| --- | --- |
| New method | lines appended at the end only; no old line changes |
| Method deleted | one added line, removed: true, on the old entry |
| Rename with renamed_from | the name line changes and a created_as line is added; id, hash, digest unchanged |
| Rename without it | removed: true on the old entry plus a new entry at the end |
| A service added to the application, or a library service such as updates | lines appended at the end only |
| A service removed on purpose (named in removed_services) | one added line, removed: true, on each of its live entries |
| Input or output message type of a method changed, or kind changed | removed: true on the old entry plus a new entry at the end, with a new id |
| Field added to a message | nothing (the schema digest is in the generated code, not in the lock) |
| Anything else in an old entry (id, hash, digest) | never produced by the generator; a reviewer should reject it |

A lock diff reads as an append-only log; a diff that removes lines or edits id, hash or digest lines is wrong by construction.

## 5. Digests
All digests use SHA-256. A digest is the first 4 bytes of the result. On the wire and in C it is the u32 read from those 4 bytes little-endian; in link.lock it is the 4 bytes as 8 hex digits in byte order.

### 5.1 Entry hash
Fixed when the entry is created; never recomputed afterwards. The separator in the creation text is the single byte 0x7C (the vertical bar); the tables of this section show it as \| only because a Markdown table cell needs the backslash, and the backslash is not part of the text.

| Item | Exact |
| --- | --- |
| Bytes hashed | the UTF-8 text id\|kind\|name\|input\|output, no newline, no trailing byte |
| id | decimal, no padding (32) |
| kind | topic or call |
| name, input, output | proto full names, no leading dot (google.protobuf.Empty for an empty type) |
| Result | first 4 bytes of SHA-256 |

The output of an entry is the real name of the reply. A topic may reply google.protobuf.Empty or a message with no fields (10.7), and the creation text holds the name that the proto has: an entry created with Empty keeps `...|google.protobuf.Empty` for good, because its hash is fixed at creation (so does every entry that exists today); a new service whose topic replies `PublishReadingResponse` has `...|acme.thermo.v1.PublishReadingResponse` in the text, and its schema digest (5.4) lists that message as an `M|` line with no field lines, as it lists Empty. The size of the reply is 0 in both cases and nothing of it is sent. Changing the reply of an existing topic from Empty to a message with no fields is a change of the output type (4.2): a new entry and a new id.

### 5.2 Prefix digest
| Item | Exact |
| --- | --- |
| d(0) | 0 (bytes 00 00 00 00) |
| Input of d(k) | 8 bytes: the 4 bytes of d(k-1) as a little-endian u32, then the 4 bytes of the hash of entry k |
| Order | entry position 1..n, tombstones included |
| d(k) | first 4 bytes of SHA-256 of that input |
| Written | d(k) in the entry's digest line; d(n) is the table digest |

Because a removed entry keeps its hash, d(k) never changes when a later entry is added or an earlier entry is removed or renamed.

### 5.3 Worked example, 3 entries
Computed with python3 and hashlib; these numbers are the golden values of the digest unit tests of the plugin.

| k | Creation text | Entry hash (bytes) | Input of d(k) | d(k) bytes | d(k) as u32 |
| --- | --- | --- | --- | --- | --- |
| 0 | none | none | none | 00000000 | 0x00000000 |
| 1 | 32\|topic\|acme.thermo.v1.Thermometer.Reading\|acme.thermo.v1.Reading\|google.protobuf.Empty | ae41bdde | 00000000ae41bdde | a363e209 | 0x09e263a3 |
| 2 | 33\|call\|acme.thermo.v1.Thermometer.SetInterval\|acme.thermo.v1.SetIntervalRequest\|acme.thermo.v1.SetIntervalResponse | c680ba55 | a363e209c680ba55 | 64eeef38 | 0x38efee64 |
| 3 | 34\|call\|acme.thermo.v1.Thermometer.Reset\|google.protobuf.Empty\|google.protobuf.Empty | 0a8577f8 | 64eeef380a8577f8 | 7fbebb14 | 0x14bbbe7f |

Entry 1 hash as u32: 0xdebd41ae. For a device with this lock: n = 3 in HELLO; NAMES k = 3, digest 0x14bbbe7f. A peer whose lock stops at entry 2 sends k = 2 and 0x38efee64.

### 5.4 Schema digest
Meaning: the digest of the payload types the live table uses, for the protobuf codec (codec id 1).

Messages included: the input and output message of every live (not removed) entry, then every message and enum reachable through field types, map values and groups, each once. A removed entry contributes nothing.

Canonical descriptor, exact. It is built from the IR, not from FileDescriptorProto bytes, because the IR already resolves edition features (packed or expanded, presence, group encoding) and protobuf serialization is not canonical across implementations. The text is UTF-8, every line, the last one too, ends with LF, so the text ends with one LF; there is no header and no blank line. Records, in this order:

1. every message, sorted by full name (bytewise, no leading dot), each as one line M|full name followed by its fields sorted by number, one line each: F|number|cardinality|type|type_name|map_key|flags
2. every enum, sorted by full name: E|full name|closed or open, then one line V|number per distinct value number, ascending

Field columns: cardinality is singular, optional, repeated or map, by these rules: repeated for a repeated field, and map for a repeated field whose element is a map entry message; singular for a field with implicit presence (proto3 without optional, an edition field with field_presence IMPLICIT) and for every required field; optional for all others: proto2 optional, proto3 optional, field_presence EXPLICIT, every singular message field, and every member of a real oneof (a proto3 optional field is not in a real oneof); type is the IR type string (int32, sint32, string, message, enum, ...); type_name is the full name for message and enum types, else empty; map_key is the key type for maps, else empty; flags is a comma list in this order of the words delimited (a group, or message_encoding DELIMITED), expanded (a repeated number, bool or enum that is not packed: the proto2 default, repeated_field_encoding EXPANDED, or [packed=false]) and required (the label required, or LEGACY_REQUIRED presence), or empty. Not included: field names, json names, oneof membership, default values, comments, options, reserved ranges, file names, and every aip.bounds fact (so a changed bound never changes the digest). Result: first 4 bytes of SHA-256 of the text.

Worked example (live entries 32 and 33; Reading has fields 1 sint32 and 2 uint32; both SetInterval messages have field 1 uint32). The text is the 8 lines, each ended by LF:

    M|acme.thermo.v1.Reading
    F|1|singular|sint32|||
    F|2|singular|uint32|||
    M|acme.thermo.v1.SetIntervalRequest
    F|1|singular|uint32|||
    M|acme.thermo.v1.SetIntervalResponse
    F|1|singular|uint32|||
    M|google.protobuf.Empty

Schema digest: e5afa9bc, u32 0xbca9afe5.

Still to define: the schema digest for other codecs. FlatBuffers and Cap'n Proto have their own canonical forms, which Buffers will own; v1 defines it for protobuf only, and a generator run with another codec is an error. Also open: the IR rule for proto2 groups and for fields whose resolved type is not in the IR table is untested here (the plugin must error on an unknown type string, not skip it).

## 6. Relation to the handshake
The generated table is the single source of the values below; with several services on one link the table is the one of the whole run, written once by the table unit (12.13.2), and a service never writes these numbers; the generated code gives them to the core through the fields of tpp_link_config: names_count (n), names_digest (d(n)), names_prefix_digests (d(0)..d(n)) and schema_digest. The runtime has no removed bitmap: a removed id is refused by the generated dispatch function (7.2), which returns TPP_LINK_E_UNKNOWN_ID for it (with several services every dispatch returns it and the hub answers it, 12.13.3); no typed wrapper is generated for a removed entry, so this side never sends one.

| Who | Sends | What |
| --- | --- | --- |
| Each side, HELLO bytes 16-17 | names_count | n = number of lock entries, removed included |
| Each side, SETUP TLV 0x01 | NAMES: k and digest | k = min(own n, peer n) (it knows the peer n from HELLO); digest = d(k) of its own table. When m = 0 (either table is empty): k = 0 and digest 0, which is d(0) |
| Each side, SETUP TLV 0x02 | SCHEMA | schema digest |
| Each side, SETUP TLV 0x03 | CODECS | [1] for protobuf |

Both sides compute m = min(n_A, n_B) and compare their two d(m): the NAMES agree only if both carry k = m and equal digests (spec.md section 9.3, Names). An id outside 32..31+m is rejected locally by its sender (UNKNOWN_ID, nothing is sent) and answered UNKNOWN_ID by a receiver.

| Situation | Result |
| --- | --- |
| Locks equal | k = n on both sides, digests equal, all live ids work; removed ids answer UNKNOWN_ID |
| One is a prefix of the other (older n = 2, newer n = 3) | m = 2; the newer side sends k = 2 and d(2) from its table; they are equal; ids 32 and 33 work; id 34 is rejected locally by the newer side and answered UNKNOWN_ID by the older side (above its count) if it arrives. This is why ids are never reused |
| Diverged (two branches assigned position 3 differently, or a lock edited by hand) | d(m) differs; agreed count is 0; the session opens and control works; every application id is rejected locally by its sender and answered UNKNOWN_ID when it arrives; both applications are told "names differ" |
| A table with n = 0 on either side | m = 0; both send k = 0 with digest 0; they agree, so there is no "names differ" event; the session opens, and every application id is rejected locally and answered UNKNOWN_ID |
| Same table, fields changed inside a message | NAMES agree; SCHEMA differs; the applications are told "schemas differ" and decide; Link continues |
| By-hand table | n and one constant digest for all k; equal n and equal constants mean usable ids. With different n the longer side has no digest for the shorter k and sends k = its own n, which is not m: agreed count 0 and "names differ" |

A prefix is detected only by length, not by search: two locks that share entries 1..3 and then diverge at 4 (n = 5 and 6) give m = 5, differ, and disable everything. v1 does not look for the longest common prefix. (Open decision 10.4.) A removal in one lock and not in the other is not visible in the digest by design; the side that marked an id removed never sends it and answers UNKNOWN_ID when it arrives, so a call from the other side completes with UNIMPLEMENTED (spec.md section 7.5, What the caller sees without a REPLY).

## 7. Output per target
| Target | Files | Content |
| --- | --- | --- |
| c | NAME.link.h, NAME.link.c | macros for ids and sizes; the prefix digest table; a fill function for the tpp_link_config fields of the table; typed publish, call and reply functions as static inline over tpp/link_typed.h; one dispatch function per service for on_message and on_request; handler typedefs; codec bind struct. No malloc, no mutable globals, C11, no -std set |
| cpp | NAME.link.hpp | header-only: constexpr Topic and Method values with ids and channels, constexpr digests and sizes; no exceptions, no RTTI, no heap |
| contract | NAME.link.json | the Model: sorted keys, 2-space indent, hex digests, no spans, no timestamps; for other emitters |
| docs | PACKAGE_DIRS/SERVICE.md per service | one Markdown page: the table, the members, the roles, the comments of the proto, the messages (section 14, not implemented yet) |
| kotlin | PACKAGE/NAME.kt per service | an object with ids, channels, digests, sizes and a LinkConfig function, and a generic class with the Topic and Method values over caller-given codecs (7.4) |
| go | DIR/NAME.link.go per service, DIR/NAME.table.go for the run | the service API only (12.15): constants, a service type with one member for each method, `UseNAME`, and a port type for each method over the typed functions of runtime-go; the table unit has the numbers, `Config` and `Check` |
| rust | DIR/NAME_link.rs per service, DIR/NAME_table.rs for the run | the service API only (12.16): constants and the descriptors of the runtime, a service type generic over its codec with one member for each method, `using`, and a port type for each method over the typed functions of runtime-rs; the table unit has the numbers, `config` and `check` |
| swift | STEMLink.swift per service, NAMETable.swift for the run | the service API only (12.17): constants, the descriptors over the codecs of the caller, a service type with one member for each method, and a port type for each method; the table unit has the numbers, `config` and `check` |

Output names. NAME is chosen per service. When the run has one service, NAME is the path of its proto file without .proto (acme/thermo/v1/thermo). When the run has several services, in one file or in several, each service has NAME = the directory of its file plus the service name as written (acme/thermo/v1/Thermometer), so no two of them share a file. The contract target writes one file for the whole run, with every service in it: NAME.link.json of the one service, or link.link.json in the root of the output when there are several. link.lock is a further output in update mode, in the root of the output (9.2); in check mode no lock is written.

The table unit. Under api=service (2.3) a run also writes the table unit once, with one service or many: link.table.h and link.table.c for c, link.table.hpp for cpp, and the object LinkTable (in the package link, file link/LinkTable.kt) for kotlin, where link is table.name of link.yaml (key `table:`, 2.4; `table: {name: acme}` gives acme.table.h, acme.table.c, acme.table.hpp and acme/AcmeTable.kt). It holds the numbers of the whole link: the count, the names digest, the prefix digests, the schema digest, the channels needed, the retired ids. Section 12.13.2 has the files. Under api=flat the files of 7.2 to 7.4 stay as they are, byte for byte, and each one holds these numbers itself. The names of the service files under api=service are in 2.3.

### 7.1 Thermometer: the service
The method Reading and the message Reading have the same name; inside a service protoc looks a name up in the service first and finds the method, so the input type is written with its full name. This file compiles with protoc (the buf.validate proto is on the include path):

```proto
syntax = "proto3";
package acme.thermo.v1;

import "buf/validate/validate.proto";
import "google/protobuf/empty.proto";

service Thermometer {
  rpc Reading(.acme.thermo.v1.Reading) returns (google.protobuf.Empty); // topic, device to host
  rpc SetInterval(SetIntervalRequest) returns (SetIntervalResponse) {   // call, host to device
    option idempotency_level = IDEMPOTENT;
  }
}

message Reading {
  sint32 centi_c = 1 [(buf.validate.field).sint32 = {gte: -5000, lte: 15000}];
  uint32 uptime_s = 2;
}
message SetIntervalRequest {
  uint32 ms = 1 [(buf.validate.field).uint32 = {gte: 100, lte: 60000}];
}
message SetIntervalResponse {
  uint32 ms = 1 [(buf.validate.field).uint32 = {gte: 100, lte: 60000}];
}
```

Sizes from bounds: Reading is at most 10 bytes (field 1 sint32 with value bounds -5000..15000: tag 1 + 3; field 2 uint32 without value bound: tag 1 + 5); SetIntervalRequest and SetIntervalResponse 4 bytes each (value 100..60000: tag 1 + 3).

### 7.2 C: hand-written and generated
Hand-written, against the runtime API and the optional helpers of tpp/link_typed.h (names provisional):

```c
#include <tpp/link.h>
#include <tpp/link_typed.h>               /* optional: static inline helpers, not part of the core */
#include "thermo.pb.h"                    /* nanopb */
enum { ID_READING = 32, ID_SET_INTERVAL = 33 };

static int32_t reading_encode(const void *msg, uint8_t *out, uint32_t cap, uint32_t *len) {
    pb_ostream_t os = pb_ostream_from_buffer(out, cap);
    if (!pb_encode(&os, acme_thermo_v1_Reading_fields, msg)) return TPP_LINK_E_INVALID_ARGUMENT;
    *len = (uint32_t)os.bytes_written;
    return TPP_LINK_OK;
}
static int32_t reading_decode(const uint8_t *in, uint32_t len, void *msg) {
    pb_istream_t is = pb_istream_from_buffer(in, len);
    return pb_decode(&is, acme_thermo_v1_Reading_fields, msg) ? TPP_LINK_OK : TPP_LINK_E_INVALID_ARGUMENT;
}
static const tpp_link_codec k_reading = {
    .encode = reading_encode, .decode = reading_decode, .max_size = acme_thermo_v1_Reading_size };

static int32_t send_reading(tpp_link *l, const acme_thermo_v1_Reading *r, uint64_t now_ms) {
    uint8_t scratch[acme_thermo_v1_Reading_size];
    return tpp_link_publish_msg(l, 1u, ID_READING, 0u, &k_reading, r, scratch, sizeof scratch, now_ms);
}
/* A call handler answers the same way: tpp_link_reply_msg(rq->link, rq->call_id, 0, &k_response, &rep, scratch, sizeof scratch, now_ms) */
```

Generated NAME.link.h (shortened; the golden file holds the whole text, with a doc comment on every name, which this text leaves out):

```c
/* GENERATED by protoc-gen-link. DO NOT EDIT. Source: acme/thermo/v1/thermo.proto */
#ifndef ACME_THERMO_V1_THERMO_LINK_H
#define ACME_THERMO_V1_THERMO_LINK_H
#include <tpp/link.h>
#include <tpp/link_typed.h>
#include "acme/thermo/v1/thermo.pb.h"
#define THERMO_LINK_N 3u                       /* table entries, removed included */
#define THERMO_LINK_ID_READING 32u
#define THERMO_LINK_ID_SET_INTERVAL 33u
#define THERMO_LINK_CHANNELS_NEEDED 3u
#define THERMO_LINK_READING_MAX_SIZE 10u
#define THERMO_LINK_SET_INTERVAL_REQUEST_MAX_SIZE 4u
#define THERMO_LINK_SET_INTERVAL_RESPONSE_MAX_SIZE 4u
#define THERMO_LINK_SET_INTERVAL_DEFAULT_DEADLINE_MS 2000u
#define THERMO_LINK_NAMES_DIGEST 0x14bbbe7fu   /* d(3) */
#define THERMO_LINK_SCHEMA_DIGEST 0xbca9afe5u
extern const uint32_t thermo_link_prefix_digests[THERMO_LINK_N + 1u];  /* d(0)..d(3) */

/* Gives the core the numbers of the table; the caller sets every other field. */
static inline void thermo_link_fill_config(tpp_link_config *cfg) {
    cfg->names_count = THERMO_LINK_N;
    cfg->names_digest = THERMO_LINK_NAMES_DIGEST;
    cfg->names_prefix_digests = thermo_link_prefix_digests;
    cfg->schema_digest = THERMO_LINK_SCHEMA_DIGEST;
}

/* Codec hooks: filled once with nanopb or Buffers adapters; the macros set max_size. */
typedef struct thermo_link_codecs {
    uint32_t struct_size;
    tpp_link_codec reading; /* acme.thermo.v1.Reading */
    tpp_link_codec set_interval_request; /* acme.thermo.v1.SetIntervalRequest */
    tpp_link_codec set_interval_response; /* acme.thermo.v1.SetIntervalResponse */
} thermo_link_codecs;
#define THERMO_LINK_READING_CODEC(enc, dec) \
    { .encode = (enc), .decode = (dec), .max_size = THERMO_LINK_READING_MAX_SIZE }
#define THERMO_LINK_SET_INTERVAL_REQUEST_CODEC(enc, dec) \
    { .encode = (enc), .decode = (dec), .max_size = THERMO_LINK_SET_INTERVAL_REQUEST_MAX_SIZE }
#define THERMO_LINK_SET_INTERVAL_RESPONSE_CODEC(enc, dec) \
    { .encode = (enc), .decode = (dec), .max_size = THERMO_LINK_SET_INTERVAL_RESPONSE_MAX_SIZE }

/* Topic Reading: device to host, channel 1, best effort. */
/* Publishes a temperature reading. */
static inline int32_t thermo_link_publish_reading(
        tpp_link *l, const thermo_link_codecs *c, const acme_thermo_v1_Reading *m, uint64_t now_ms) {
    uint8_t scratch[THERMO_LINK_READING_MAX_SIZE];
    return tpp_link_publish_msg(l, 1u, THERMO_LINK_ID_READING, 0u, &c->reading, m,
                                scratch, sizeof scratch, now_ms);
}

/* Call SetInterval: host to device, channel 2, acknowledged. */
/* Sets the reporting interval. */
/* The result payload is decoded by the caller with c->set_interval_response.decode. */
static inline int32_t thermo_link_call_set_interval(
        tpp_link *l, const thermo_link_codecs *c, const acme_thermo_v1_SetIntervalRequest *req,
        uint32_t deadline_ms, void (*on_result)(void *user, const tpp_link_result *r), void *user,
        uint32_t *call_id, uint64_t now_ms) {
    uint8_t scratch[THERMO_LINK_SET_INTERVAL_REQUEST_MAX_SIZE];
    return tpp_link_call_msg(l, 2u, THERMO_LINK_ID_SET_INTERVAL, deadline_ms, &c->set_interval_request, req,
                             scratch, sizeof scratch, on_result, user, call_id, now_ms);
}

/* A call being served: what its handler needs to answer, now or later. The dispatch fills it; a handler may copy it. */
typedef struct thermo_link_call_ctx {
    tpp_link *link;
    const thermo_link_codecs *codecs;
    uint32_t call_id, deadline_ms;               /* deadline_ms: what was left at delivery */
} thermo_link_call_ctx;

/* Answer SetInterval through tpp_link_reply_msg: status 0 sends rep, another status sends no payload. */
static inline int32_t thermo_link_reply_set_interval(
        const thermo_link_call_ctx *cx, int32_t status, const acme_thermo_v1_SetIntervalResponse *rep, uint64_t now_ms) {
    uint8_t scratch[THERMO_LINK_SET_INTERVAL_RESPONSE_MAX_SIZE];
    return tpp_link_reply_msg(cx->link, cx->call_id, status, &cx->codecs->set_interval_response,
                              status == 0 ? rep : 0, scratch, sizeof scratch, now_ms);
}

/* Handlers of the side that receives; a NULL member means no handler (TPP_LINK_E_NO_HANDLER). */
typedef struct thermo_link_handlers {
    uint32_t struct_size;
    const thermo_link_codecs *codecs;
    void *user;                                  /* passed to the handlers */
    int32_t (*reading)(void *user, const acme_thermo_v1_Reading *m);
    int32_t (*set_interval)(void *user, const thermo_link_call_ctx *cx, const acme_thermo_v1_SetIntervalRequest *req);
} thermo_link_handlers;

/* Set cfg->user to a thermo_link_handlers and cfg->on_message, cfg->on_request to these. */
int32_t thermo_link_on_message(void *user, const tpp_link_message *m);
int32_t thermo_link_on_request(void *user, const tpp_link_request *r);
#endif
```

The dispatch functions are written in NAME.link.c. Each one switches on the id, decodes the payload with the codec of that id into a local message, and calls the typed handler; a decode error returns TPP_LINK_E_INVALID_ARGUMENT. For a call the dispatch builds a thermo_link_call_ctx from the request and the codecs, and the handler answers through thermo_link_reply_set_interval, which calls tpp_link_reply_msg, before it returns OK or later. If that returns WOULD_BLOCK the handler has done nothing yet and returns TPP_LINK_E_BUSY (the caller sends it again). Callbacks carry no clock (api.md section 2: no callback struct has a time field), so the handler passes now_ms to the reply function. An id that is removed (34 here), or that is not in the table, returns TPP_LINK_E_UNKNOWN_ID; a kind that does not fit (a call id in on_message) returns TPP_LINK_E_UNSUPPORTED. The core needs no removed bitmap.

With role=device the host-only parts (call_set_interval, the Reading handler) are not written. The dispatch functions still list every live id of the table, so that the answer tells why nothing ran. An id that this role does not receive returns TPP_LINK_E_NO_HANDLER, not UNKNOWN_ID: with role=device the Reading id (a topic the device publishes) in on_message, with role=host the SetInterval id (a call the host makes) in on_request. UNKNOWN_ID is only for removed ids and ids that are not in the table; a kind that does not fit (a call id in on_message, a topic id in on_request) returns UNSUPPORTED whatever the role. With role=both every id is received. The wrappers are thin: they pass the id, channel and flags that the lock and link.yaml fixed. The scratch buffer of NAME_MAX_SIZE bytes lives on the stack of the wrapper; nothing is allocated.

### 7.3 C++: hand-written and generated
Hand-written, against tpp::link (api.md 1.2):

```cpp
template <> struct tpp::link::CodecFor<acme::thermo::v1::Reading> { /* encode, decode over nanopb */ };
template <> struct tpp::link::CodecFor<acme::thermo::v1::SetIntervalRequest> { /* ... */ };
template <> struct tpp::link::CodecFor<acme::thermo::v1::SetIntervalResponse> { /* ... */ };

constexpr tpp::link::Topic<Reading> kReading{.id = 32, .channel = 1};
constexpr tpp::link::Method<SetIntervalRequest, SetIntervalResponse> kSetInterval{.id = 33, .channel = 2};
auto r = link.publish(kReading, msg, now_ms);
```

Generated NAME.link.hpp (shortened, from the golden file, which has a doc comment on every name that this text leaves out):

```cpp
// GENERATED by protoc-gen-link. DO NOT EDIT. Source: acme/thermo/v1/thermo.proto
#pragma once
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <tpp/link.hpp>
#include "acme/thermo/v1/thermo.pb.h"
namespace acme::thermo::v1::link {
inline constexpr std::size_t kTableSize = 3;
inline constexpr std::uint32_t kNamesDigest = 0x14bbbe7fu;
inline constexpr std::uint32_t kSchemaDigest = 0xbca9afe5u;
inline constexpr std::array<std::uint32_t, 4> kPrefixDigests{0x00000000u, 0x09e263a3u, 0x38efee64u, 0x14bbbe7fu};
inline constexpr std::array<std::uint32_t, 1> kRetired{34};   // removed ids: pass each to link.retire
inline constexpr std::uint32_t kChannelsNeeded = 3;
inline constexpr std::size_t kReadingMaxSize = 10;
inline constexpr std::size_t kSetIntervalRequestMaxSize = 4;
inline constexpr std::size_t kSetIntervalResponseMaxSize = 4;

// Topic Reading: device to host, channel 1, best effort.
inline constexpr tpp::link::Topic<::acme::thermo::v1::Reading> kReading{.id = 32, .channel = 1};

// Call SetInterval: host to device, channel 2, acknowledged.
inline constexpr tpp::link::Method<::acme::thermo::v1::SetIntervalRequest, ::acme::thermo::v1::SetIntervalResponse> kSetInterval{.id = 33, .channel = 2};
inline constexpr std::chrono::milliseconds kSetIntervalDeadline{2000};
}  // namespace acme::thermo::v1::link
```

The include and the type names. The header includes the payload header of every message it names, by the rule of the C target: the c_include pair for the declaring proto file, else foo/bar.proto becomes foo/bar.pb.h (the include of the example is derived, since no c_include is given). The payload types are written fully qualified, ::package::Name, with nested messages as ::package::Outer::Inner; so the included header must declare them in the proto namespace. Buffers will; nanopb generates C structs only (acme_thermo_v1_Reading), so a nanopb user supplies the aliases in the included header (using Reading = ::acme_thermo_v1_Reading; in namespace acme::thermo::v1, as tests/e2e/include does) or names another header with c_include. The constants are k plus the method name as written (kReading), k plus Deadline for a call, and k plus the message name and MaxSize for each payload message (nested names joined).

The caller gives the numbers to the link as in api.md 1.2: `.names = {.count = kTableSize, .digest = kNamesDigest}` and `.schema_digest = kSchemaDigest`. Id 34 is removed: the generated header lists the removed ids (kRetired) and the caller passes each to link.retire (api.md section 5.1), so the link rejects a send of it and answers it UNKNOWN_ID, not NO_HANDLER (spec.md section 9.3, Names); the core keeps no table of them. The CodecFor<T> specialisations are not generated (the payload encoders are out of scope, section 1); nanopb or Buffers adapters supply them. Ids are plain constexpr values, not template arguments, so a topic or method value carries its id and channel together with its types, and the by-hand version writes the same line with the numbers typed by hand.

### 7.4 Kotlin: generated
Target kotlin writes one file per service, for the typed layer of the Kotlin runtime (package dev.tpp.link of runtime-kotlin: Topic, Method, Codec, and the extensions publish, subscribe, call and serve; LinkConfig of dev.tpp.link.core). The Model decides everything, as for c and cpp: what is a topic and what a method (the kind of the item), the ids, channels, deadlines and sizes. There is no second reading of the proto, and no payload code.

Output path: the package as directories, then NAME.kt; with the defaults acme/thermo/v1/link/ThermometerLink.kt. The package is services[].kotlin_package, else the proto package plus .link; NAME is services[].kotlin_name, else the service name plus Link. The file is the same under kiln, protoc and buf, and link.lock is the same with and without this target.

Generated ThermometerLink.kt (shortened, from the golden file of tests/cases/thermometer):

```kotlin
// GENERATED by protoc-gen-link. DO NOT EDIT. Source: acme/thermo/v1/thermo.proto
package acme.thermo.v1.link

import dev.tpp.link.Codec
import dev.tpp.link.Method
import dev.tpp.link.Topic
import dev.tpp.link.core.LinkConfig

public object ThermometerLink {
    public const val NAMES_COUNT: Int = 3
    public val NAMES_DIGESTS: List<UInt> = listOf(0x00000000u, 0x09e263a3u, 0x38efee64u, 0x14bbbe7fu)
    public const val SCHEMA_DIGEST: UInt = 0xbca9afe5u
    public const val CHANNELS_NEEDED: Int = 3
    public const val HOST_TO_DEVICE_MAX_SIZE: Int = 4
    public const val DEVICE_TO_HOST_MAX_SIZE: Int = 10
    public const val MAX_MESSAGE: Int = 10
    public const val RETIRED_ID_34: Int = 34
    public val RETIRED: List<Int> = listOf(RETIRED_ID_34)
    public const val READING_ID: Int = 32            // topic Reading
    public const val READING_CHANNEL: Int = 1
    public const val SET_INTERVAL_ID: Int = 33       // call SetInterval
    public const val SET_INTERVAL_CHANNEL: Int = 2
    public const val SET_INTERVAL_DEADLINE_MS: Int = 2000

    public fun config(base: LinkConfig = LinkConfig()): LinkConfig =
        base.copy(channels = maxOf(base.channels, CHANNELS_NEEDED), maxMessage = MAX_MESSAGE, namesCount = NAMES_COUNT,
                  namesDigests = NAMES_DIGESTS, schemaDigest = SCHEMA_DIGEST, codecs = listOf(1))
}

public class ThermometerLinkCodecs<TReading : Any, TSetIntervalRequest : Any, TSetIntervalResponse : Any>(
    readingCodec: Codec<TReading>,
    setIntervalRequestCodec: Codec<TSetIntervalRequest>,
    setIntervalResponseCodec: Codec<TSetIntervalResponse>,
) {
    public val reading: Topic<TReading> = Topic(ThermometerLink.READING_ID, ThermometerLink.READING_CHANNEL, readingCodec)
    public val setInterval: Method<TSetIntervalRequest, TSetIntervalResponse> = Method(/* id, channel, both codecs */)
}
```

(The golden file has a KDoc comment on every public name, and the lines are wrapped as ktlint wants them.) What the caller writes, with protobuf-kotlin or any other codec that implements Codec:

```kotlin
val codecs = ThermometerLinkCodecs(ReadingCodec, IntervalCodec, IntervalCodec)   // each is a Codec<T> of the caller
val link = Udp.connect("192.0.2.7:4000", ThermometerLink.config(LinkConfig(maxPacket = 244)), scope)   // api.md 1.4
// for a transport of your own: Link(scope, config, transport, clock, nonces)
link.publish(codecs.reading, Reading(...))
val echoed = link.call(codecs.setInterval, Interval(2000), ThermometerLink.SET_INTERVAL_DEADLINE_MS.milliseconds)
```

| Emitted | Rule |
| --- | --- |
| NAMES_COUNT, NAMES_DIGESTS, SCHEMA_DIGEST | n, d(0)..d(n) as the list LinkConfig.namesDigests takes, and the schema digest: the same numbers as the c target (tests/kotlin.rs compares them in every case) |
| CHANNELS_NEEDED | as c and cpp: the highest channel of the run plus one |
| HOST_TO_DEVICE_MAX_SIZE, DEVICE_TO_HOST_MAX_SIZE, MAX_MESSAGE | the largest payload of each direction (a request travels in the direction of its item, a reply the other way); MAX_MESSAGE is the larger of the two and at least 1, because LinkConfig.maxMessage is 1..65535 (more is an error of the generator) |
| RETIRED, RETIRED_ID_n | the ids of removed entries; the Kotlin Link has no retire call yet, so they are only listed. Each id has its own const because detekt takes a number inside listOf for a magic number |
| NAME_ID, NAME_CHANNEL | each live item, NAME the upper case of the snake_case method name (as the C macros) |
| NAME_DEADLINE_MS | each call, in ms |
| NAME_ACKNOWLEDGED | each topic that link.yaml makes acknowledged: pass it as the acknowledged argument of publish |
| config(base) | base with channels (at least CHANNELS_NEEDED), maxMessage, namesCount, namesDigests, schemaDigest and codecs = [1] (protobuf) set; every other field (packet size, timers, slots) is the caller's |
| NAMELinkCodecs class | one type parameter T plus the message name and one constructor parameter MESSAGEcodec per payload type of the service (the same set as the C codec struct: each input and each call reply, google.protobuf.Empty included; the reply of a topic, Empty or a message with no fields, is never sent and has no codec); one val per item in lower camel case: Topic<T> or Method<Q, R>. A name that is a Kotlin keyword gets Topic or Method after it (objectMethod). The class is not emitted for a service with no items |

Size of a file. A service gets its own file, and a file grows by about 13 lines for each call, so a service of more than about 10 methods gives a file above 200 lines (the thermometer: 99 lines for two). The limit of 200 lines is for hand-written files; the generator does not split one service over several files. A list of digests that does not fit in 110 characters is written one number per line.

Roles. The parameter role changes nothing in this flat object: a Topic or a Method serves the side that publishes, calls, subscribes or serves; the Kotlin runtime decides by which function it is given to. The service class of section 12.5 does use it.

Not emitted, and why:
| Not emitted | Why |
| --- | --- |
| Message classes and codecs | out of scope for every target (section 1). The file names no payload class and imports none, so it compiles without protobuf-kotlin; the caller passes a Codec for each type, and the generated class infers the types from them. This also means the Kotlin file has no kotlin_include: nothing to import |
| A subscribe, serve or call wrapper per method | not in this file: the extensions of dev.tpp.link already take the Topic and Method values. The service object of api=service (12.5) is that wrapper, made of the generic classes of dev.tpp.link.ports and not copied into each file |
| Per-message size constants | the C and C++ files carry them for buffers; the Kotlin runtime allocates by itself, and the two directions are enough to size the link |
| A call to retire the removed ids | the Kotlin Link has none; RETIRED waits for it |
| A package or name that is a Kotlin keyword | an error naming the service (the proto package acme.object.v1 needs kotlin_package, because backticks fail ktlint package-name and detekt VariableNaming) |

Errors only this target has (all name the service, in the order of section 3, after the lock): a Kotlin keyword in the package or the name; two services with the same file (set kotlin_package or kotlin_name for one); two payload types of a service with the same simple name; an item whose member name is the name of a codec parameter; a payload above 65535 bytes. link.yaml checks the shape of kotlin_package and kotlin_name (identifiers, with dots in a package) with its line number.

Lint. The golden files pass the settings of runtime-kotlin as they are: kotlinc with warnings as errors and explicit API mode, ktlint (ktlint_official) and detekt with the committed detekt.yml, KDoc on every public name included. Nothing is excluded or suppressed. link/tests/generated of runtime-kotlin compiles the Kotlin golden files of every case against //link (one library per case, because the cases declare the same names), runs ktlint and detekt on them, and runs the golden file of tests/cases/thermometer end to end: two links over an in-memory pair, a publish and a call, with hand-written codecs. The files reach it through the Bazel package link/plugin (exports_files of the golden .kt files), not by copying; a cargo test checks that every golden .kt is listed in link/tests/generated/BUILD.bazel when that checkout is next to this one.

## 8. Buffer sizes, nanopb and Buffers
Max encoded size per message, computed in model/sizes from the buf.validate bounds (the same bounds as aip.bounds). Tag = varint of number x 8 + wire type: 1 byte for numbers up to 15, 2 up to 2047. The length prefix of a length-delimited value is a varint of its size. A bound that is given twice (len and max_len, gt and gte) counts as the tighter one; an exclusive bound counts as the inclusive one next to it (lt 10 is lte 9). Presence does not change a size: singular, optional and required fields count the same. The size of a message does not include the length prefix it gets when it is a field of another message, and does not include unknown fields.

| Field type | Maximum bytes of value (the tag is added once per field, or per element when the elements carry their own tag) |
| --- | --- |
| bool | 1 |
| enum | the varint of the largest value number of the enum; 10 when any value number is negative (open and closed enums alike) |
| int32, int64 | the varint of the max bound when min and max are both given and min >= 0; else 10 (a negative number takes 10 bytes) |
| uint32, uint64 | the varint of the max bound when given; else 5 (uint32) or 10 (uint64) |
| sint32, sint64 | the varint of the larger zigzag of min and max when both are given; else 5 (sint32) or 10 (sint64) |
| fixed32, sfixed32, float | 4 |
| fixed64, sfixed64, double | 8 |
| string | length prefix + n, where n is the bytes bound (max_bytes, len_bytes) if given, else the character bound (len, max_len) x 4 (UTF-8); no bound is an error |
| bytes | length prefix + the max_len bound; no bound is an error |
| message | length prefix + its max size; a group (delimited) has no length prefix but the end tag, one more tag of the field; recursion is an error |
| repeated, packed (numbers, bool, enum) | tag + varint(n x e) + n x e, with n = max_items and e = the element size by the rows above, using the each bounds; no max_items is an error |
| repeated, expanded, string, bytes or message | n x (tag + e) |
| map | n x (tag + varint(entry) + entry), n = max_pairs, entry = 2 + key size + value size (the entry tags are 1 byte each), with the keys and values bounds; no max_pairs is an error |
| oneof | only the largest member of a real oneof counts, once |

A size of 0 is a size: the constant stays `NAME_MAX_SIZE 0u` (google.protobuf.Empty, a message with no fields), but the generated C never declares a zero-length array, which C11 does not have (clang -std=c11 -pedantic-errors refuses it). The wrapper of such a message declares `uint8_t scratch[1]` and passes sizeof scratch (1) as the capacity. A NULL scratch is not an option: tpp_link_publish_msg and tpp_link_call_msg return INVALID_ARGUMENT for scratch == NULL, and tpp_link_reply_msg does so for a non-NULL reply; the codec check max_size (0) <= capacity (1) passes, and the encoder writes 0 bytes. The generated C++ has no scratch array (std::array of size 0, as kRetired, is legal C++).

Sizes are upper bounds, never promises of equality. The constant NAME_MAX_SIZE is emitted per message; the generator checks every input and output of a live entry against max_message (default 1024, link.yaml may lower it), see "How the errors are reported" in section 3. A message with no fields is fixed (size 0) and is the only fixed one.

Boundary: the generator computes the size to size the Link buffers, and, when the target nanopb is on, writes the nanopb .options files that make nanopb's structs as large as the bounds allow and no larger (8.1). It does not write the encoders and decoders (section 1), and it includes no nanopb header except through c_include for the type names. Buffers will own the .options file later (proposal 0029); the emitter is one module, src/emit/nanopb_options.rs, and nothing else uses it, so it moves to Buffers as it is. Open decision 10.3.

### 8.1 The nanopb options file
Why. Nanopb makes a string, bytes or repeated field of a message a callback unless an option gives it a size. The bounds of section 3 are already in the proto, so the file is derived from them and nobody writes it by hand.

How it is asked for. A target, `target=c+nanopb` (2.3). A target says which files a run writes (c, contract and kotlin are files too); a parameter changes how the files are written, and none of them would change this file: it depends on the proto and its bounds only, not on role, api, c_include or the lock, so a device run and a host run write the same bytes. Without the target nothing is written, and nanopb needs nothing of the plugin: the core and the generated code do not depend on nanopb (13.3).

Name and place. One file for each proto file `PATH.proto` that declares a message the link carries (below), named `PATH.options` in the output of the run: acme/thermo/v1/thermo.proto gives acme/thermo/v1/thermo.options. Nanopb reads the options of every proto it sees from `PATH.options`, searching the working directory, every `-I` of its own options and the directory of the first file; so one `--nanopb_opt=-IOUT`, with OUT the output directory of the plugin, finds every file of every package, for one proto or several. The `-f FILE` of nanopb is not used: it applies one file to every proto and nanopb then prints "did not match any fields" for each other file. A file to generate that declares a message the link carries always gets its file (with no line when it needs none, as the starter's); an imported file gets one only when it has lines. A file with no message of the link gets none. A later worker passes to nanopb: `--nanopb_opt=-IOUT` (and its usual -x for the proto files that need no code, such as buf/validate/validate.proto).

What a line says. A line is the full proto name of a field (package, nested messages, field) and the options. Two nanopb options could be misread, so only these are used: `max_length` for a string, `max_size` for bytes, `max_count` for repeated fields and maps. Nanopb's `max_size` on a string counts the terminating zero (max_size 5 is 4 characters); `max_length` does not (max_length 4 is char[5]), so the number in the file is the largest number of bytes the string may hold, the same number as in section 8 above. It counts bytes, not characters: a string with `max_len: 16` gives `max_length:64` (4 bytes a character, as the size does), a string with `max_bytes` gives that number.

| Field | Line |
| --- | --- |
| string (singular, optional, in a oneof) | `P.M.f max_length:N`, N = the bytes bound (max_bytes, len_bytes) if given, else the character bound x 4 |
| bytes | `P.M.f max_size:N`, N = max_len |
| repeated number, bool, enum or message | `P.M.f max_count:n`, n = max_items |
| repeated string | `P.M.f max_count:n max_length:N`, N from the `items` bound |
| repeated bytes | `P.M.f max_count:n max_size:N` |
| map | `P.M.f max_count:n`, n = max_pairs, then one line for the entry: `P.M.FEntry.key max_length:N` for a string key, `P.M.FEntry.value max_length:N` or `max_size:N` for a string or bytes value. FEntry is protoc's name for the entry (the field name in CamelCase, then Entry: labels gives LabelsEntry) |
| number, bool, enum, message | no line |

Not used: `fixed_length` and `fixed_count` (they change the C type and make the encoder write the full length, so a shorter value no longer round trips), and `int_size` (a numeric bound is not turned into a narrower C type; section 8 below tells what that costs).

Which messages. The messages the link carries: the input of every live item, the output of every live item that is not a topic, and every message reachable from them through a field or the value of a map (so google.protobuf.Duration is covered, and has no line). The other messages of a covered file are not covered: nanopb gives their strings, bytes, repeated fields and maps callbacks, and the file says so in a comment line that lists those of them that have such a field. The checks of section 3 apply to the covered messages only, so a message that nothing carries may stay unbounded.

Deterministic bytes. Lines come sorted by message full name, in field order inside a message (the line of a map is followed by its entry lines), one line each, with `\n` ends and no time or path. The file begins with comment lines (`#`, which nanopb ignores): its own name, "Generated by protoc-gen-link from PATH.proto; do not edit it, change the buf.validate bounds of the proto", the meaning of max_length and max_size, the not-covered line, and when there is no line "No line: ...". Comments of the proto are not copied. The starter writes only comments:

```
# acme/thermo/v1/thermo.options
# Generated by protoc-gen-link from acme/thermo/v1/thermo.proto; do not edit it, change the buf.validate bounds of the proto.
# max_length is the most bytes of a string without its terminating zero; max_size is the most bytes of a bytes value.
# No line: the messages the link carries have no string, bytes, repeated field or map.
```

Tests. tests/cases/nanopb_options (goldens: every kind of line, a nested message, a oneof, a map with string sides, a message nothing carries) and tests/cases/starter_nanopb. tests/nanopb.rs runs the real nanopb on both (LINK_NANOPB and LINK_NANOPB_PYTHON; one SKIPPED line when they are not set, a failure under LINK_NANOPB_REQUIRE=1): no `pb_callback_t` in the struct of a covered message, and one in the message that nothing carries; the C of tests/nanopb compiled with -Wall -Wextra -Werror; a message with every bounded field full encodes into exactly NAME_MAX_SIZE bytes, fails into one byte less, and decodes to the same values.

### 8.2 Sizes: nanopb and the generated bound
The size of nanopb (`TYPE_size`) is computed from the C struct: the options of 8.1 and numbers at the full width of their type. The generated bound (`NAME_MAX_SIZE`) is computed from the buf.validate bounds, numbers included. So with a correct options file nanopb's size is equal to ours, or larger where ours is tighter, and never smaller. Measured with nanopb 0.4.9.3 by tests/nanopb.rs (the table is printed by the test; the plugin's value is the `max_size` of the contract):

| Message | nanopb TYPE_size | NAME_MAX_SIZE | Why they differ |
| --- | --- | --- | --- |
| acme.logbook.v1.ConfigureLogbookRequest | 42 | 42 | equal: a string of at most 10 characters is 40 bytes, tag and prefix 2 |
| acme.logbook.v1.ConfigureLogbookResponse | 42 | 42 | equal |
| acme.logbook.v1.PublishEntryRequest | 527 | 525 | 2 more: `values` is a packed repeated sint32 of 4; ours is tag + length + 4 x 5 = 22, nanopb counts a tag for each element, 4 x 6 = 24 |
| acme.logbook.v1.PublishEntryResponse | 0 | 0 | equal: no fields |
| acme.thermo.v1.PublishReadingRequest | 32 | 30 | 2 more: centi_celsius is sint32 in -5000..15000, 3 bytes for us, 5 for nanopb |
| acme.thermo.v1.Reading (not a payload; ours is the 30 minus its tag and length) | 30 | 28 | the same 2 |
| acme.thermo.v1.PublishReadingResponse | 0 | 0 | equal |
| acme.thermo.v1.ConfigureReportingRequest | 24 | 24 | equal: the Duration bounds are not used by the size, and a Duration is 22 for both (int64 and int32 at 10 bytes) |
| acme.thermo.v1.ConfigureReportingResponse | 24 | 24 | equal |
| acme.thermo.v1.ReplayReadingsRequest | 11 | 2 | 9 more: count is int32 in 1..60, 1 byte for us, 10 for nanopb |
| acme.thermo.v1.ReplayReadingsResponse | 32 | 30 | the 2 of Reading |

The differences have two causes, and only two: a numeric bound or a packed repeated number makes ours tighter (nanopb does not read the bounds of numbers, and counts a tag for every element of an array because it cannot know that the element was packed); strings, bytes, maps, messages, oneofs and enums are equal (nanopb computes the size of an enum from its values, as we do). The same test fills every bounded field to its bound and encodes: the bytes written are exactly NAME_MAX_SIZE (525 for PublishEntryRequest, 30 for PublishReadingRequest, 2 for ReplayReadingsRequest), so ours is the tight one, and nanopb's is the size of the struct, not of the message.

The rule that follows. The buffer that an adapter encodes into is NAME_MAX_SIZE bytes. A message that is outside the bounds of the proto (a sint32 of 20000, a number that the struct holds but the proto does not allow) may encode to more, and then it fails with BUFFER_TOO_SMALL; it never writes past the buffer. The check at compile time goes the other way: `TYPE_size >= NAME_MAX_SIZE`, so that the struct can hold every message the proto allows; an options file that is too small, or a missing line, fails to compile (a missing line gives a callback and no TYPE_size at all). The check `TYPE_size <= NAME_MAX_SIZE` that earlier drafts of 13.1 and 13.3 had is wrong: it fails for correct input whenever a numeric bound or a packed repeated number is in the proto (32 > 30 for the starter). There is no `nanopb_assert` parameter and never was in the code: an unknown parameter is an error (2.3), so the generated C writes no assertion; the adapter owns it (13.3).

## 9. How it runs
### 9.1 Under kiln, protoc and buf
| Runner | Call | Input source |
| --- | --- | --- |
| kiln | kiln --emit=link=out -C link.target=c -C link.config=link.yaml -C link.lock=link.lock proto | the Context rides in the request (field 536870911) |
| protoc | protoc --link_out=out --link_opt=target=c,lock=link.lock proto/thermo.proto | the request alone: protoc attaches no Context, so facts=context is an error under protoc, and facts=PATH (a file made with kiln --emit=facts) or no facts are the choices; kiln need not be installed |
| buf | a buf.gen.yaml plugin entry with opt: target=c,... | same as protoc |

The -C form is NAME.KEY=VALUE, repeatable, as kiln --help and the kiln README ("Generating code") give it; kiln's docs/plugins.md does not say how parameters reach a plugin (its tests only show a params file holding the parameter string), so how several -C values are joined into the request parameter is not documented; kiln 0.3.0 joins them with commas (observed), which is why targets are joined with + (2.3). Pin the kiln release in CI (the lowest that passes the tests is in 11.3). Set KILN_PLUGIN_CACHE=off in tests (plugin/tests/support/compilers.rs does). plugin/README.md says that kiln is needed only for facts=context. There is no crate to pin: the plugin has no dependencies (section 1), and the YAML subset and SHA-256 are written by hand.

### 9.2 Lock update and check
A plugin cannot rewrite a committed file; it can only emit files in its response. So:

| lock_mode | Behaviour |
| --- | --- |
| update | the plugin reads lock=PATH (a missing file is a first run), computes the new lock, and emits link.lock as an output file. The developer runs the generator with the output directory set to the lock's directory (or copies the file) and commits it |
| check | the plugin computes the new lock and compares it with the committed text, byte for byte. Equal: no lock output. Different: error "link.lock is stale: entry 35 acme.thermo.v1.Thermometer.Calibrate would be added; run the generator in update mode and commit link.lock" (or "entry 33 would be marked removed"). Nothing is written |

CI runs check mode on every pull request. The job that generates code uses check too, so generated code can never be built from a lock that the proto does not match. A merge conflict in link.lock is resolved by regenerating on the merged protos: if both branches added entries at the same position, the result is a diverged lock and the author must decide the order; ids already shipped by either branch must not move (they are in the committed file of the branch that shipped first). The reviewer rule: an id that shipped in a release must not change.

### 9.3 Build systems
| System | Notes |
| --- | --- |
| cargo | plugin/Cargo.toml, edition 2024, rust-version pinned; no dependencies (see section 1). kiln plugin test builds and runs it from plugin/testdata (one case without parameters that need a path); the other cases are plugin/tests/cases, run by cargo test |
| Bazel | built: plugin/BUILD.bazel only exports the Kotlin golden files to runtime-kotlin (exports_files); the plugin itself is built with cargo. Design, not built: a rust_binary protoc-gen-link over the same sources with no crate_universe (there are no dependencies), and a rule link_generate that wraps the plugin (lock as a declared input, generated files as outputs, check mode as a test); plugin/README.md, "What a later Bazel rule needs", lists what it takes. kiln plugin test accepts BUILD.bazel only with a C binary, so it stays a cargo and CI job |

### 9.4 Tests
| Test | Checks |
| --- | --- |
| Golden | each case under testdata/cases is generated for every target and compared with golden/<target>/; KILN_UPDATE=1 rewrites; the diff is read before committing |
| Determinism | each case runs twice, and once with the cache off; outputs equal; also kiln vs protoc output equal |
| Lock | cases for first run, append, removal, rename with and without renamed_from, kind change, collision, limit, edited digest, stale check |
| Digest | unit tests with the numbers of 5.3 and 5.4 (the golden values; there is no other script) |
| Errors | one case per row of the error tables in section 3 and 5, comparing the message text |
| Kotlin | tests/kotlin.rs: the digests and the count of every Kotlin golden file equal those of the c target, link.lock does not change with the target, no .kt without it; link/tests/generated of runtime-kotlin compiles and lints the golden .kt files and runs the thermometer end to end (7.4) |
| Compile | every golden .c, .h and .hpp of tests/cases and testdata compiles: C with -std=c11 -Wall -Wextra -Wpedantic -Werror (and c17, c23 as syntax checks), C++ with -std=c++20 and the same warnings, over a snapshot of the runtime and stand-in payload headers (tests/compile.rs); LINK_E2E_SKIP=1 skips it without the runtime checkout |
| Warnings | the Empty-default warning is in golden/stderr.txt of empty_warn and empty_glob (printed); empty_topic_rule and empty_call_rule have none |
| Cases | thermometer, bounds (proto3, proto2 and edition 2023 files; every row of section 8), and the editions cases of section 11 (ed2023_presence, ed2023_enums, ed2023_delimited, ed2023_delimited_file, ed2023_oneof, ed2023_equal with its twin proto3_equal, ed2023_error, ed2024_visibility, ed2024_features) |
| Compilers | tests/compilers.rs: every case under protoc and under kiln, output byte equal; facts of the Context against facts of a file; services in edition 2023 and 2024 files. A missing compiler skips with a message, LINK_COMPARE_REQUIRE=1 fails; PROTOC and LINK_KILN name the programs |
| Editions, lint | tests/editions.rs: the editions claim of a response; tests/lint.rs: the edition cases under kiln -D warnings (11.4) |
| Go | the cases go_* (12.15): golden files gofmt-clean (tests/go_table.rs, when gofmt is on PATH); the Go table unit has the ids, count and digests of the Kotlin and C ones (tests/go_table.rs); go vet of the goldens (tests/go_vet.rs) and a device and a host over the memory transport (tests/go_e2e.rs, fixtures in tests/e2e/go), both against runtime-go at LINK_GO_RUNTIME (one SKIPPED line without it, a failure under LINK_GO_REQUIRE=1) |
| Rust | the cases rust_* (12.16): golden files rustfmt-clean (tests/rust_table.rs, when rustfmt is on PATH); the Rust table unit has the ids, count and digests of the Go, Kotlin and C ones (tests/rust_table.rs); `cargo check` of the goldens with stand-in payload types (tests/rust_check.rs) and a device and a host over the memory transport (tests/rust_e2e.rs, fixtures in tests/e2e/rust), both against runtime-rs at LINK_RUST_RUNTIME (one SKIPPED line without it, a failure under LINK_RUST_REQUIRE=1) |
| Swift | the cases swift_* (12.17); the goldens compile against runtime-swift with warnings as errors, and a device and a host run over the memory transport (tests/swift_e2e.rs, fixtures in tests/e2e/swift), at LINK_SWIFT_RUNTIME (one SKIPPED line without it, a failure under LINK_SWIFT_REQUIRE=1) |
| Service API | cases with api=service in their params, generated for c, cpp and kotlin, with golden files of their own: starter, two_services_one_package, two_services_two_packages, cpp_acme, cpp_stream, kotlin_acme, kotlin_stream and stream_service, most of them also for role=device and role=host; the error cases clash_*, cpp_member_clash, subset_run* and imported_only, and removed_service_ok and removed_service_live, which run under api=flat (the removals are checked in both). They compile (tests/compile.rs, C11 and C++20) and lint like the flat ones; the C service API runs end to end in tests/service_e2e.rs, the C++ headers are checked against the runtime in tests/cpp_service.rs, and the Kotlin goldens are compiled by runtime-kotlin (link/tests/generated). The tests for several services are listed in 12.13.6 |

No spans, no timestamps, sorted maps in every output; .gitattributes pins eol=lf for protos and goldens.

### 9.5 Layout under plugin/
Each file has at most 200 lines; tools/check_line_count.sh enforces it.

```text
plugin/
  Cargo.toml  BUILD.bazel  rust-toolchain.toml  README.md
  src/
    main.rs        entry: read request, call generate, write response
    opts.rs        parameters (2.3)
    generate.rs    dispatch to targets, collects errors
    config/        mod.rs  rules.rs  glob.rs  validate.rs      link.yaml
    model/         mod.rs  build.rs  names.rs  bounds.rs  sizes.rs  schema.rs
    lock/          mod.rs  parse.rs  assign.rs  digest.rs  render.rs  check.rs
    target/
      c/           header.rs  source.rs  names.rs
      cpp/         header.rs  names.rs
      contract.rs
  tests/           golden.rs  determinism.rs  lock.rs  digest.rs  errors.rs
  testdata/cases/<case>/{proto/, params, link.yaml, link.lock, golden/<target>/}
```

The layout that was built differs in the details (a flat src/ with emit/, model/ and lock/, and tests under tests/cases); plugin/README.md lists it.

Targets build text with plain string writers split by section; no template engine and no crate (section 1), so each emitter file stays small and a change shows in the golden diff.

## 10. Open decisions
| No | Decision | Proposal |
| --- | --- | --- |
| 10.1 | Streaming methods: allow server streaming as a topic marker? | no: the three shapes are calls with kinds of their own (12.3); the plugin accepts them since 2026-12-27 (section 3) |
| 10.2 | Schema digest in link.lock? | no: a field change would force a lock change on every proto edit; the digest is visible in the generated header diff |
| 10.3 | Who writes nanopb options | Buffers (0029) later; until then the plugin, with the target nanopb (8.1). The check at compile time is TYPE_size >= NAME_MAX_SIZE (8.2); there is no nanopb_assert parameter |
| 10.4 | Longest common prefix search in the handshake | not in v1; costs a second SETUP round |
| 10.5 | One lock per run covers all services of the run; per-service locks? | one lock per run, and all services of one application that share a link are generated in one run over all their protos, with one link.yaml and one link.lock (12.13.1); a project with several links (several device protocols) uses one run, one link.yaml and one lock for each link, and two table names when both tables are in one program |
| 10.6 | Runtime names (tpp_link_*, tpp::link, codec struct, tpp_link_publish_msg, tpp_link_reply_msg) | api.md decides; generated code follows |
| 10.7 | A topic is written as a unary method that returns google.protobuf.Empty or a message with no fields | yes in v1, because link.yaml marks it with kind: topic and the proto stays plain. The AIP rules ask for a named Response message on every method (AIP-136), so a lint-clean service (examples/starter) replies a message with no fields, and the plugin accepts both since 2026-12-27 (plugin/tests/cases/topic_reply_message, and topic_reply_error for the error). The size of the reply is 0 in both cases. Existing services are untouched: their lock entries hold google.protobuf.Empty and a hash is fixed at creation (5.1); a new service's entry and schema digest carry the real name of the reply. Alternative: events as messages, proposal 0024, where a topic would not need a fake response type |
| 10.8 | Does the Empty-default warning of 2.4 also fire for a method whose reply is a message with no fields? | open, no today: the warning is for google.protobuf.Empty only, so a lint-clean service says `kind: topic` in link.yaml for its topic, as the starter does. A warning for every reply with no fields would also fire for every call with an empty reply and no rule |
| 10.9 | Rust: a deadline argument for one call of a streaming member (`call` of a server, client or bidi stream), as the ctx of Go and the timeout of Kotlin have | not decided. Today a streaming call has none and a caller that wants another deadline for one call builds a Method of its own and calls the runtime function (12.16). A parameter of `call` would change the line that the other Rust members keep; a second method needs a name that the proto does not give (12.12.31); a timeout around the future of `call` bounds the opening only (12.16) |

## 11. Editions and compilers
Checked on 2026-12-27 with protoc 37.0 and kiln v0.4.5 (built from the tag), 0.3.0, 0.2.0 and 0.1.0.

### 11.1 Which editions
Every response, an error one too, says supported_features = 3 (FEATURE_PROTO3_OPTIONAL and FEATURE_SUPPORTS_EDITIONS), minimum_edition = EDITION_PROTO2 (998) and maximum_edition = EDITION_2024 (1001). An error response without the claim made protoc print "has not been updated to support editions yet" in place of the real error; tests/editions.rs holds the claim and the golden case ed2023_error holds the real text. protoc 37.0 and kiln accept proto2, proto3, edition 2023 and edition 2024 files, with the service in the edition file as well (tests/compilers.rs writes such files).

### 11.2 What each feature means for the generated code
The plugin reads the descriptors, not kiln's IR, and resolves features itself: the defaults of the syntax or edition, then the file, then the field (an enum takes its own enum_type; the other features have no message target, so a message's features reach nothing but json_format, which is ignored). Neither protoc nor kiln resolves them in the request.

| Feature or syntax | What the plugin does | Schema digest (5.4) | Largest size (section 8) |
| --- | --- | --- | --- |
| field_presence EXPLICIT (default of 2023 and 2024, proto2 optional, proto3 optional) | cardinality optional | yes | none |
| field_presence IMPLICIT (proto3 default) | cardinality singular | yes | none |
| field_presence LEGACY_REQUIRED (proto2 required) | cardinality singular and flag required | yes | none |
| a message field, a oneof member | optional whatever the file says | yes | a oneof counts its largest member once |
| enum_type CLOSED / OPEN | E line says closed or open; a closed enum needs explicit presence | yes | by the declared values, open or closed |
| repeated_field_encoding EXPANDED / PACKED | flag expanded; proto2 repeated numbers are expanded | yes | one tag for each element, or one tag, one length and the elements |
| message_encoding DELIMITED (group) | flag delimited; a map field never has it, whatever the file says: a map value is length prefixed | yes | a start and an end tag in place of the length prefix |
| utf8_validation, json_format, enforce_naming_style | ignored | no | none |
| symbol visibility (2024 local, export, default_symbol_visibility) | ignored: protoc and kiln refuse a use of a local message from another file, so the plugin never meets one | no | none |

The digest follows the wire format and no more: a file in edition 2023 with the features of a proto3 file has the same ids, names digest, schema digest, link.lock and generated code as the proto3 file (the cases ed2023_equal and proto3_equal have equal golden trees, and a test compares them). Where a feature changes the wire format (presence, closed enums, DELIMITED, EXPANDED) the schema digest changes, so a peer that reads the field another way does not pass the handshake. A closed enum differs from an open one in the digest only: Link does not decode, the codec does.

### 11.3 Compilers and the lowest kiln
| Question | Answer |
| --- | --- |
| protoc | 37.0 runs every case, edition 2023 and 2024 included |
| kiln | v0.4.5 passes every case. Lowest version: v0.1.0, the first tag, passes tests/compilers.rs (28 cases with protoc and kiln byte equal, facts of the Context equal to facts of a file, services in edition 2023 and 2024 files). kiln plugin test needs v0.2.0: v0.1.0 asks for a Go module |
| What the plugin reads from kiln | the parameters (-C link.KEY=VALUE, joined with commas) and, with facts=context, the Context (field 536870911): its facts_format (field 4, kiln.facts.v1) and facts (field 5), from which the five method keys aip.method_class, aip.idempotent, aip.read_only, aip.resource and aip.summary. It does not read the IR, the files ranges or kiln_version |
| Changes from 0.3.0 to v0.4.5 | none in name or shape of what is read. The facts gained aip.pagination (methods), aip.wire_required (fields) and aip.parents (resources), which are not read. The Context is the same in both |
| Still as in 0.3.0 | a relative path in a parameter is not found by kiln plugin test (its working directory is a temporary one); kiln run directly opens it relative to its working directory |

Under protoc nothing is attached, so facts=context is an error there; facts=PATH with a file made by kiln --emit=facts gives the same output as facts=context under kiln (tests/compilers.rs).

### 11.4 Lint of the test protos
tests/lint.rs runs kiln -D warnings, with no rule turned off, on every case of tests/cases that is not listed in tests/not_linted.txt: today the ed2023_* cases and proto3_equal. The test fails when a case is in neither set (a new case cannot escape lint), when a listed entry no longer exists, and when a listed case now passes (it leaves the list). core::0191::proto-version asks every file for proto3; kiln leaves it out for a file that extends google.protobuf.FeatureSet, so each edition 2023 payload file defines a feature of its own (LampFeatures, unused) and the service sits in a proto3 file. A service in an edition file cannot pass at all, so tests/compilers.rs writes those files at run time.

The listed cases are protos that exist to break rules, and the reason of each is one line in tests/not_linted.txt, the only place that explains them. They fall in three groups: shapes the AIP rules refuse and the generator must handle (every scalar type in bounds, Empty replies and empty messages, RPC names such as Set or Object in the kotlin_* cases); the thermometer family (thermometer, thermometer_facts, the lock_*, facts_*, removed and rename cases), which keeps a topic with a google.protobuf.Empty reply (10.7: the plugin accepts Empty, which the lock entries of existing services hold, and a message with no fields) and uint32 fields for the bounds, so it cannot pass without changing what it tests; and the two edition 2024 cases, which kiln v0.4.5 cannot lint cleanly (it does not compile the FeatureSet extension in an edition 2024 file, "mismatched types"; protoc does). No rule is turned off for a real proto: the lint-clean example is examples/starter, which replies a message with no fields (12.2), and the thermometer family stays in the list for the shapes it tests.

## 12. Service API
Status: built (2026-12-27), with the exceptions of "Not done yet" at the end of this document. The plugin writes the service API under api=service for c, cpp, kotlin, go, rust and swift (the cases of 9.4; the Go target is 12.15, the Rust target 12.16, the Swift target 12.17), and the runtimes hold what the generated code relies on: runtime-cpp the hub (link/include/tpp/link_hub.h, link/hub), the ports and Binding (link/include/tpp/link/cpp/service.hpp, ports*.hpp) and `Step::Ended`; runtime-kotlin the port classes (dev.tpp.link.ports) and `Link.config`. This section was written as a design first; where the code differs from what it said, the text now says what the code does, and the places that say "the plugin" or "the runtime" name the file. Several services on one link (a general device service, the application's own service, later an updates service) are in 12.13; the examples of 12.11 use two.

The flat output of section 7 is a set of constants and functions: the application passes the link, the codecs, the ids and the channel to each call. This section designs one object per service on top of it. The application writes `thermometer.publishReading(request)` (Kotlin), `thermometer.PublishReading().Send(request, now)` (C++) or `thermo_link_publish_reading(&thermometer, &request, now)` (C) and no id appears in its code.

### 12.1 Rules
1. One factory per service, named Use (Kotlin `use`, C++ `Use`, C `thermo_link_use`; C also has `thermo_link_attach`, before the link exists, 12.7). It borrows the link, as Use does in api.md 1.4: the service never owns the link, never closes it, never opens a transport, and never sends a byte by itself. There is no Connect on a service: Connect opens and owns, and that is what the drivers do.
2. The service object is made from the flat constants of section 7 (ids, channels, deadlines, sizes) and from the typed layer of the runtime (Topic, Method, the three streaming descriptors, Incoming, Reply, StreamReply, the Kotlin flows). The generated code holds no protocol logic. The by-hand version is the same member written with the runtime's own Topic and Method: the independence rule of section 1 holds.
3. A member exists for each live method, named from the proto method (12.4). Which operations a member has depends on its kind and on the parameter role (12.4): the operations of the other side do not exist, so a wrong call does not compile.
4. Lifetime. A service object must not outlive its link (in C the hub and the attached services must also stay where they are while the link runs: the hub keeps a list of them, 12.13.3). Dropping it does nothing to the link (in C++ a closed Connection ends it too). What it installed on the link (handlers, a subscription) stays until the link ends; C++ and C have no call that removes a handler, and Kotlin returns the Job of `serve` to cancel.
5. Memory. Kotlin uses the heap of the JVM as the runtime does. C and C++ allocate nothing: 12.6 and 12.7 say where each handler and each open call is stored and who supplies that storage.
6. Roles do not change the wire. Both sides of a link may be generated with different roles, in different languages, from the same proto and the same link.lock.
7. One application, one run, one table. All services of one application that share a link are generated in ONE run over all their service protos (a library proto such as updates is a file to generate, not only an import), with one link.yaml and ONE link.lock: one id table, one names digest and one schema digest for the link. Each service object covers its part of the table. 12.13.1.
8. One shape with one service or many. Under api=service every run writes a table unit with the per-link numbers (12.13.2), the service files hold only what belongs to the service, and a run with one service gives the same ids, digests and link.lock as a run before the service API existed.

### 12.2 The example service
The example is the starter, examples/starter: its proto (examples/starter/proto/acme/thermo/v1/thermo.proto) and its link.yaml. It passes `kiln -D warnings` with no rule turned off, so what its names look like is what a lint-clean service looks like: every method is a verb and a noun, and every request and every reply is a message of its own, named after the method (AIP-136). The member names of 12.4 are made from these names and from nothing else. The service has the three shapes: a topic (PublishReading, device to host), a unary call (ConfigureReporting, host to device, with a google.protobuf.Duration inside) and a server stream (ReplayReadings, host to device). The flat layer of section 7 and the test cases of section 9 keep the older thermometer, whose method names the AIP rules refuse (tests/not_linted.txt); sections 12 to 14 use the starter.

Shortened: the google.api.http options, the field_behavior and buf.validate options and the file options are left out. They change no name and no number here except the sizes, which come from the buf.validate bounds (section 8).

```proto
// A thermometer on a device. ...
service Thermometer {
  // Publishes one temperature reading. The device sends it; the host gets no answer.
  rpc PublishReading(PublishReadingRequest) returns (PublishReadingResponse);
  // Sets how often the device publishes a reading.
  rpc ConfigureReporting(ConfigureReportingRequest) returns (ConfigureReportingResponse) {
    option idempotency_level = IDEMPOTENT;
  }
  // Sends the last stored readings, oldest first, one message each.
  rpc ReplayReadings(ReplayReadingsRequest) returns (stream ReplayReadingsResponse);
}
message Reading { sint32 centi_celsius = 1; google.protobuf.Duration uptime = 2; }
message PublishReadingRequest { Reading reading = 1; }
message PublishReadingResponse {}                                   // no fields: the reply of a topic, never sent
message ConfigureReportingRequest { google.protobuf.Duration interval = 1; }
message ConfigureReportingResponse { google.protobuf.Duration interval = 1; }
message ReplayReadingsRequest { int32 count = 1; }                  // 1..60
message ReplayReadingsResponse { Reading reading = 1; }
```

The topic replies PublishReadingResponse, a message with no fields. Since 10.7 a topic may reply google.protobuf.Empty or a message with no fields; a topic has no reply on the wire, so the reply is never sent, its size is 0 in both cases, and no codec, no type parameter and no codec field is written for it. The lock keeps the real name of the reply (below). The sizes, from the rules of section 8 (computed by hand): Duration 22 bytes (seconds 1 + 10, nanos 1 + 10; a buf.validate bound on a Duration is not read), Reading 28 (tag 1 + 3, then tag 1 + length 1 + 22), PublishReadingRequest 30, ConfigureReportingRequest and ConfigureReportingResponse 24, ReplayReadingsRequest 2, ReplayReadingsResponse 30, PublishReadingResponse 0.

The link.yaml of the starter, without its comments:

```yaml
version: v1
max_message: 256
services:
  - match: "acme.thermo.v1.Thermometer"
    c_prefix: thermo_link
methods:
  - match: "acme.thermo.v1.Thermometer.PublishReading"
    kind: topic
    direction: device_to_host
  - match: "acme.thermo.v1.Thermometer.ConfigureReporting"
    kind: call
    deadline_ms: 2000
  - match: "acme.thermo.v1.Thermometer.ReplayReadings"
    channel: 3
    deadline_ms: 10000      # covers the whole call, the stream included (spec.md 7.7)
```

A streaming method is a call: its default is the call default, and a stream should have a channel of its own (spec.md 7.7), which is why the last rule names channel 3. Since 2026-12-27 the plugin has streaming methods as items of its model, with the lock kind word and, in the flat output, their id and sizes only (the service API of 12.5 to 12.7 writes their members); the golden case plugin/tests/cases/starter is generated from the starter, ReplayReadings included.

The lock of a first run over the starter alone. New entries are appended sorted by full name (4.2), so the ids are 32 ConfigureReporting, 33 PublishReading and 34 ReplayReadings. Each hash and digest is computed as in section 5, with the method of 5.3 (python3 and hashlib; the same commands give the numbers of 5.3 and the schema digest of 5.4), from creation texts such as `33|topic|acme.thermo.v1.Thermometer.PublishReading|acme.thermo.v1.PublishReadingRequest|acme.thermo.v1.PublishReadingResponse`. These numbers were computed by hand from 5.3, and the golden lock of plugin/tests/cases/starter has the same three entries with the same hashes and digests (2026-12-27).

```yaml
entries:
  - id: 32
    kind: call
    name: acme.thermo.v1.Thermometer.ConfigureReporting
    input: acme.thermo.v1.ConfigureReportingRequest
    output: acme.thermo.v1.ConfigureReportingResponse
    hash: 5015d47b
    digest: 3526f6df
  - id: 33
    kind: topic
    name: acme.thermo.v1.Thermometer.PublishReading
    input: acme.thermo.v1.PublishReadingRequest
    output: acme.thermo.v1.PublishReadingResponse     # the real name of the reply; a lock made before 10.7 holds google.protobuf.Empty here
    hash: 85d90d91
    digest: 03f21461
  - id: 34
    kind: server_stream
    name: acme.thermo.v1.Thermometer.ReplayReadings
    input: acme.thermo.v1.ReplayReadingsRequest
    output: acme.thermo.v1.ReplayReadingsResponse
    hash: e6781c2a
    digest: a91d6df9
```

| id | Member | Kind | Channel | Direction | Request | Reply |
| --- | --- | --- | --- | --- | --- | --- |
| 32 | ConfigureReporting | call | 2 | host to device | ConfigureReportingRequest | ConfigureReportingResponse |
| 33 | PublishReading | topic | 1 | device to host | PublishReadingRequest | none (PublishReadingResponse, no fields, never sent) |
| 34 | ReplayReadings | server_stream | 3 | host to device | ReplayReadingsRequest | a stream of ReplayReadingsResponse |

The numbers of this table (computed by hand from 5.3 and 5.4, and equal to those of the golden files of plugin/tests/cases/starter: the lock, the names digest, the schema digest, the channels, the sizes): n = 3, d(3) = 0xf96d1da9 (bytes a91d6df9), the schema digest 0x2dd3c53d (bytes 3dc5d32d, from the canonical text of 5.4 with the six messages of the three entries and the two that they reach, Reading and google.protobuf.Duration), channels needed 4, the largest payload 30 bytes.

### 12.3 Method shapes in the model
The plugin accepts streaming methods since 2026-12-27 (it refused them before); this section says how it models them. The model has three more kinds; the shape is decided by the two flags of the method and by nothing else:

| client_streaming | server_streaming | Kind (model, lock, contract) | REQUEST payload | Kotlin descriptor | C++ descriptor |
| --- | --- | --- | --- | --- | --- |
| false | false | topic or call, as in section 2.4 | the request | Topic, Method | Topic, Method |
| true | false | client_stream | none; ITEMs then END | ClientStreamMethod | RequestStreamMethod |
| false | true | server_stream | the request; RITEMs, no END | ServerStreamMethod | ReplyStreamMethod |
| true | true | bidi_stream | none; ITEMs then END, RITEMs | BidiStreamMethod | BothStreamsMethod |

The column REQUEST payload comes from the MUST table of spec.md 7.7 (which also says what the REPLY holds). The generator writes no bytes: it picks the descriptor, and the runtime follows the table. C has no descriptor type; the generated C code follows the table itself (12.7).

Rules:
1. The kind word is part of the creation text of the entry (5.1), so a method that changes shape (unary to streaming, or one stream shape to another) is a kind change: the old entry is removed, a new entry with a new id is appended, and a warning is printed (4.2). This is the point of the new words: the shape is not on the wire, so only the names digest can make two peers that disagree on it refuse each other. Existing entries, and so every existing digest, do not change.
2. A streaming method is always an acknowledged call (spec.md 5.4, step 2: ITEM and the other stream kinds need ACKREQ). `kind: topic` on it is an error, and `delivery: best_effort` on it is an error as for any call. `kind: skip` works. `deadline_ms` is the deadline of the whole call, streams included.
3. The input and the output message of the entry are the type of the request (or of each request item) and the type of the reply (or of each reply item). Both are checked against max_message as in section 3, as the size of one item.
4. The Model item gets the field shape (unary, client_stream, server_stream, bidi_stream), the contract (`NAME.link.json`) writes the kind word in its member kind, and the model has stream_window_needed = 1 when any live item streams, else 0; it is written to the contract and to the constants of each language (12.5 to 12.7).
5. A warning, stderr only: a streaming method on a channel that another live method also uses (spec.md 7.7: a stream holds the in-flight position of its channel while an item is in flight, so other acknowledged messages of that channel get WOULD_BLOCK).
6. The error that exists only with streams takes the place of the streaming error in the order of section 3 (first): "acme.thermo.v1.Thermometer.ReplayReadings: a streaming method cannot be a topic".

### 12.4 Members and roles
The direction of an item (section 2.4) says who publishes, or who calls. The parameter role (device, host, both; default both) says which side this file is for. A member has the operations of its side, and with role=both of both sides:

| Kind | Direction | role=device | role=host | role=both |
| --- | --- | --- | --- | --- |
| topic | device_to_host | publish | subscribe | publish and subscribe |
| topic | host_to_device | subscribe | publish | publish and subscribe |
| call, client_stream, server_stream, bidi_stream | host_to_device | serve | call | call and serve |
| call, client_stream, server_stream, bidi_stream | device_to_host | call | serve | call and serve |

The role is a parameter of the run, so every service of one run has the same role; the host side and the device side of an application are two runs over the same protos, the same link.yaml and the same link.lock. A member that a role has no operation for is not emitted at all for that role (no accessor, no property). The constants of section 7, the digests and the table are always complete: every role has the whole table, because the names digest covers all of it. The role also decides the limits that the service needs on the link (12.6, 12.7): a side that serves needs handler entries, and a side that calls or serves a stream needs a window.

Names of a member. A member is named exactly after its proto method, in the case of the language: lower camel case in Kotlin (`publishReading`), upper camel case in C++ (`PublishReading`), snake case in C (`publish_reading`). Nothing is stripped from the name (no verb is cut off) and nothing is added (no suffix, no `Port`, no `Service`). The one change that is not a change of case is the keyword escape of Kotlin in 7.4, which a lint-clean name never needs: a keyword is one word, and the lint rules ask for a verb and a noun. A method name is a verb phrase, so the operations must not repeat it: there is no `publishReading.publish(...)` and no `configureReporting.call(...)` in Kotlin. The publisher is the member itself (the `invoke` operator, `thermometer.publishReading(request)`); a caller is the member itself too; the other operations are the words `subscribe` and `serve`. In C++ the operations are `Send`, `Subscribe`, `Call` and `Serve`. In C the function is the prefix and the snake case of the method for the side that publishes or starts a call, and the prefix, one word and the snake case of the method for the other operations.

The names of the starter (12.2). A role writes only the rows of its side; role=both writes both rows of a member. The service objects are `thermometer` and, for the Device of 12.11, `device`:

| Member (kind, direction) | Side | Kotlin | C++ | C |
| --- | --- | --- | --- | --- |
| PublishReading (topic, device to host) | publisher (device) | `thermometer.publishReading(request)`, a `TopicPublisher` | `thermometer.PublishReading().Send(request, now)` | `thermo_link_publish_reading(&thermometer, &request, now_ms)` |
| | subscriber (host) | `thermometer.publishReading.subscribe()`, a `Flow` | `thermometer.PublishReading().Subscribe(handler)` | `thermo_link_on_publish_reading(&thermometer, handler, user)` |
| ConfigureReporting (call, host to device) | caller (host) | `thermometer.configureReporting(request, timeout = default)` | `thermometer.ConfigureReporting().Call(request, on_reply, now)` | `thermo_link_configure_reporting(&thermometer, &request, on_reply, user, deadline_ms, &call_id, now_ms)`, and `thermo_link_cancel_configure_reporting(&thermometer, call_id, now_ms)` |
| | callee (device) | `thermometer.configureReporting.serve { request -> response }` | `thermometer.ConfigureReporting().Serve(handler)` | `thermo_link_serve_configure_reporting(&thermometer, handler, user)`, and the answer `thermo_link_reply_configure_reporting(cx, status, &response, now_ms)` |
| ReplayReadings (server stream, host to device) | caller (host) | `thermometer.replayReadings(request)`, a `Flow` | `thermometer.ReplayReadings().Call(request, on_item, on_done, now)` | `thermo_link_replay_readings(&thermometer, &request, on_item, on_done, user, deadline_ms, &call_id, now_ms)`, and `thermo_link_cancel_replay_readings(&thermometer, call_id, now_ms)` |
| | callee (device) | `thermometer.replayReadings.serve { request -> flow }` | `thermometer.ReplayReadings().Serve(handler)` | `thermo_link_serve_replay_readings(&thermometer, &steps, user)`, then `thermo_link_send_replay_readings(cx, &item, now_ms)` for each item, and `thermo_link_finish_replay_readings(cx, now_ms)` or `thermo_link_fail_replay_readings(cx, status, now_ms)` |
| ReportUptime of Device (call, host to device) | caller (host) | `device.reportUptime(request)` | `device.ReportUptime().Call(request, on_reply, now)` | `device_link_report_uptime(&device, &request, on_reply, user, deadline_ms, &call_id, now_ms)`, and `device_link_cancel_report_uptime(&device, call_id, now_ms)` |
| | callee (device) | `device.reportUptime.serve { request -> response }` | `device.ReportUptime().Serve(handler)` | `device_link_serve_report_uptime(&device, handler, user)`, `device_link_reply_report_uptime(cx, status, &response, now_ms)` |

The types of the Kotlin members, by role: role=device `TopicPublisher`, `UnaryCallee`, `ServerStreamCallee`; role=host `TopicSubscriber`, `UnaryCaller`, `ServerStreamCaller`; role=both the Port of the shape, which has the operations of both sides (12.5). The Kotlin and C++ publisher sends the request message of the topic (PublishReadingRequest), not the message inside it. The C finish and fail of a served reply stream: finish ends it with status OK and no payload; fail ends it with a status other than OK (fail with the status 0 sends nothing and returns INVALID_ARGUMENT). For the shapes the starter has no method of, the C functions are `PREFIX_METHOD` to start a call (the caller of a client or bidi stream gets `PREFIX_put_METHOD(svc, call_id, &item, now_ms)` and `PREFIX_end_METHOD(svc, call_id, now_ms)` for its request items), `PREFIX_serve_METHOD`, `PREFIX_reply_METHOD` (a unary or client stream reply), `PREFIX_cancel_METHOD` (the caller ends its own call) and `PREFIX_send_METHOD`, `PREFIX_finish_METHOD`, `PREFIX_fail_METHOD` (a served reply stream). The caller's request items are not `send_`, because a bidi method in role=both would then have two functions of one name.

In C++ the operation `Call` has the name of the type `tpp::link::Call`. Inside a generated port class a member function named Call that returns `Result<Call>` changes the meaning of Call, and GCC rejects it. So the return types of the ports are written qualified: `tpp::link::Call`, `tpp::link::RequestStreamCall<...>` (12.6). The same holds for the generated code of the service class, which writes every type of the runtime with its namespace.

Clashes of this scheme. A scheme that adds no suffix can make two names one. The plugin builds the full list of names that a service writes, for role=both (so that a proto that generates for one role generates for all), and refuses a run in which two entries of the list are one name; nothing is written. The plugin does not rename anything to resolve a clash, and no key of link.yaml resolves one inside a service: the method is renamed in the proto, which is a lock change (4.2).

| Where | What meets | Example | What happens |
| --- | --- | --- | --- |
| C, inside one service | a name of the form PREFIX + snake(method) and one of the form PREFIX + word + snake(method) (word: on, serve, reply, send, finish, fail, put, end, done, cancel), or two of the second form | methods PublishReading and OnPublishReading: the subscriber of the first and the publisher of the second are both `thermo_link_on_publish_reading`; ReplayReadings and SendReplayReadings: `thermo_link_send_replay_readings` | refused, with the text of 12.13.4 (5) (case clash_c_methods) |
| C, the names kept from the flat layer | the service output keeps `PREFIX_reply_METHOD`, `PREFIX_call_ctx` and `PREFIX_codecs` (7.2), and writes `PREFIX_attach`, `PREFIX_use`, `PREFIX_poll` and the types `PREFIX_METHOD_steps` | a method named ReplyConfigureReporting meets the answer function of ConfigureReporting; a method named Attach, Use, Poll, CallCtx or Codecs meets the function or the type of that name; Pull and PullSteps meet in the steps type | refused, with the text of 12.13.4 (5) (case clash_c_reserved) |
| C, the flat wrappers of 7.2 | the flat output writes `PREFIX_publish_METHOD` and `PREFIX_call_METHOD` (api=flat only). With the scheme of this section the service name of PublishReading, `thermo_link_publish_reading`, is the flat name of a method called Reading, and the flat name of PublishReading is `thermo_link_publish_publish_reading` | a run writes one layer, so the two never meet in one file | nothing to do; two runs with one prefix in one program are the clash of 12.13.4 (3) |
| C, two spellings of one snake case | GetURL and GetUrl are `get_url`; also two methods of two services that have one C prefix | the check of section 3, "Two methods, same C name" (the text "PREFIX_NAME: produced by A and B"), which stays | refused as today |
| C++, inside the service class | the accessors `PublishReading()` and the other members of the class: `Use`, `Fits`, `Codecs`, `status`, the constants `kMaxMessage`, `kStreamWindowNeeded` and `kHandlersNeeded`, the private `kHandled` and `bound_`, and the name of the service | a method named Use | refused: error of 12.13.4 (5) (cases cpp_member_clash, clash_cpp_members) |
| C++, the constants of one namespace | `kNAME`, `kNAMEDeadline` and `kXMaxSize` of a payload message, and the constants of the table unit when it has the namespace of a service | methods Read and ReadDeadline (`kReadDeadline`); a method named SampleMaxSize beside the message Sample; a method named Names or MaxMessage in the namespace of the table unit | refused: error of 12.13.4 (5) (cases clash_constants, clash_table_cpp) |
| Kotlin | property names in lower camel case, the codec parameters (7.4) | an item whose name is the name of a codec parameter | refused as today (7.4), and two methods that write one member or constant of the Kotlin object are refused too (Object and ObjectMethod: `objectMethod`, case clash_constants); a name that is a keyword is escaped by 7.4 |

Nothing meets by default in the starter: no method name is a word of the scheme, and `Call`, `Send` and the other operation words are members of a port, not of the service.

What is checked (2026-12-27; plugin commit 1fd1a35, src/model/clash.rs with the lists c_names.rs, other_names.rs and cpp_names.rs, run by unit_names.rs): every row above except the flat wrappers, whose two layers are never written in one file, and the row of the two spellings of one snake case, which keeps the check of section 3. The check runs for each service and each target that is on: the C names for the target c (the flat header always, the service files under api=service), the C++ names for cpp, the Kotlin names for kotlin. It ignores the role: the lists are built for role=both, so a proto that clashes for one role is refused for all of them, also for a role whose files would not have the two names. A method that meets a name of the plugin (`attach`, `use`, `poll`, a steps type, a size macro, a constant of the table unit) is refused as well as two methods that meet each other, and between services the clashes of 12.13.4 (3) stay. The exact texts are in 12.13.4 (5).

### 12.5 Kotlin
Files. Under api=service the kotlin target writes one file per service with the path and the name that it had under api=flat (`PACKAGE/NAME.kt`, 7.4), so the service file takes the place of the flat file and no flat Kotlin file is written beside it, and once for the run the table object (12.13.2). Under api=flat the file is the object of 7.4 as before.

Built (2026-12-27). Runtime: package dev.tpp.link.ports in runtime-kotlin (link/src/main/kotlin/dev/tpp/link/ports), one small class for each pair of shape and side. Each wraps a Link and a descriptor of the runtime (Topic, Method, ClientStreamMethod, ServerStreamMethod, BidiStreamMethod) and calls the typed functions that exist (`publish`, `subscribe`, `call`, `serve`, `callStream`). They hold no state of their own. The operation of a caller and of a publisher is `invoke`, so that the member named after the verb (`thermometer.publishReading(request)`) is the call and nothing is said twice (12.4). The constructors: a publisher `TopicPublisher(link, topic, acknowledged = false)`, a subscriber `TopicSubscriber(link, topic)`; a caller `XCaller(link, method, deadline: Duration)`, a callee `XCallee(link, method)`, and the port of both sides `XPort(link, method, deadline)` for each shape X (Unary, ClientStream, ServerStream, BidiStream); `TopicPort(link, topic, acknowledged = false)`. The generated service class passes the deadline of the method (`NAME_DEADLINE_MS.milliseconds`) and, for an acknowledged topic, its flag.

| Class (both sides: the same name ending in Port) | Operation |
| --- | --- |
| `TopicPublisher<T>` | `suspend operator fun invoke(value: T)` (acknowledged when the table says so) |
| `TopicSubscriber<T>` | `fun subscribe(): Flow<T>` |
| `UnaryCaller<Q, R>`, `UnaryCallee<Q, R>` | `suspend operator fun invoke(request: Q, timeout: Duration = default): R`; `fun serve(handler: suspend (Q) -> R): Job` |
| `ClientStreamCaller<Q, R>`, `ClientStreamCallee<Q, R>` | `suspend operator fun invoke(requests: Flow<Q>, timeout = default): R`; `fun serve(handler: suspend (Flow<Q>) -> R): Job` |
| `ServerStreamCaller<Q, R>`, `ServerStreamCallee<Q, R>` | `operator fun invoke(request: Q, timeout = default): Flow<R>`; `fun serve(handler: suspend (Q) -> Flow<R>): Job` |
| `BidiStreamCaller<Q, R>`, `BidiStreamCallee<Q, R>` | `operator fun invoke(requests: Flow<Q>, timeout = default): Flow<R>`; `fun serve(handler: suspend (Flow<Q>) -> Flow<R>): Job` |

The default timeout is the deadline of the item (`NAME_DEADLINE_MS` of 7.4). Its KDoc says what the number covers: for a stream it covers the whole stream, from the REQUEST to the final REPLY, and not each item (as `deadline_ms` of 12.2 does):

```kotlin
/**
 * @param timeout the deadline of the whole call, by default the deadline of the method in the table. For a unary call it is the wait for the reply;
 *   for a stream it covers the whole stream (every request item, every reply item and the final reply), not one item.
 */
```

A class with Port at the end (`UnaryPort`, `TopicPort`, ...) is the class of both sides and has the operations of both. The generated file gets, for the starter, with role=both (shortened; each public name has its KDoc, as now):

```kotlin
public object ThermometerLink {
    // the constants of 7.4 that belong to the service (ids, channels, deadlines, NAME_ACKNOWLEDGED, the sizes of its messages), for example for the stream:
    public const val REPLAY_READINGS_ID: Int = 34
    public const val REPLAY_READINGS_CHANNEL: Int = 3
    public const val REPLAY_READINGS_DEADLINE_MS: Int = 10000
    public const val STREAM_WINDOW_NEEDED: Int = 1          // of this service: 0 when none of its live methods streams

    // NAMES_COUNT, NAMES_DIGESTS, SCHEMA_DIGEST, CHANNELS_NEEDED, RETIRED and config(base) are per link: they are in the table unit (12.13.2)

    public fun <TPublishReadingRequest : Any, TConfigureReportingRequest : Any, TConfigureReportingResponse : Any,
        TReplayReadingsRequest : Any, TReplayReadingsResponse : Any> use(
        link: Link,
        codecs: ThermometerLinkCodecs<TPublishReadingRequest, TConfigureReportingRequest, TConfigureReportingResponse,
            TReplayReadingsRequest, TReplayReadingsResponse>,
    ): ThermometerService<TPublishReadingRequest, TConfigureReportingRequest, TConfigureReportingResponse,
        TReplayReadingsRequest, TReplayReadingsResponse> {
        AcmeTable.check(link)        // IllegalArgumentException when the link was not made with the table of this run (12.13.3)
        return ThermometerService(link, codecs)
    }
}

// ThermometerLinkCodecs has one val for each method, in the order of the proto: publishReading: Topic<TPublishReadingRequest>,
// configureReporting: Method<..>, and the new replayReadings: ServerStreamMethod<TReplayReadingsRequest, TReplayReadingsResponse>.
// There is no codec for PublishReadingResponse: a topic has no reply on the wire.

public class ThermometerService<TPublishReadingRequest : Any, TConfigureReportingRequest : Any, TConfigureReportingResponse : Any,
    TReplayReadingsRequest : Any, TReplayReadingsResponse : Any>(
    link: Link,
    codecs: ThermometerLinkCodecs<TPublishReadingRequest, TConfigureReportingRequest, TConfigureReportingResponse,
        TReplayReadingsRequest, TReplayReadingsResponse>,
) {
    public val publishReading: TopicPort<TPublishReadingRequest> = TopicPort(link, codecs.publishReading)
    public val configureReporting: UnaryPort<TConfigureReportingRequest, TConfigureReportingResponse> =
        UnaryPort(link, codecs.configureReporting, ThermometerLink.CONFIGURE_REPORTING_DEADLINE_MS.milliseconds)
    public val replayReadings: ServerStreamPort<TReplayReadingsRequest, TReplayReadingsResponse> =
        ServerStreamPort(link, codecs.replayReadings, ThermometerLink.REPLAY_READINGS_DEADLINE_MS.milliseconds)
}
```

With role=device the three properties have the types `TopicPublisher<TPublishReadingRequest>`, `UnaryCallee<..>` and `ServerStreamCallee<..>`; with role=host `TopicSubscriber<TPublishReadingRequest>`, `UnaryCaller<..>` and `ServerStreamCaller<..>`. `use` checks the table of the link (12.13.3) and remembers the link; it does not call `serve`. The table unit `AcmeTable` (table.name is acme in the examples of 12.11; the default is link and the object LinkTable, 12.13.2) holds `config(base)`, which also sets `streamWindow = maxOf(base.streamWindow, STREAM_WINDOW_NEEDED)` when the table needs the window; under api=flat the object of 7.4 keeps its own `config`, byte for byte. An acknowledged topic passes its flag to the publisher (`NAME_ACKNOWLEDGED` of 7.4).

`use` can be called any number of times on one link, for any number of services, in any order; it throws `IllegalArgumentException` (a programming error, not a LinkException) when the link was not made with the table: the count, the names digests or the schema digest of `Link.config` differ from the table unit's (`check` reads `link.config`, which runtime-kotlin offers since 2026-12-27). A second `serve` of an id on one link throws `IllegalArgumentException` too (runtime-kotlin, Registry.kt: "channel C id I is already served"; tests/services SetupTest). The sketch above is shortened; the exact text is in the golden files (plugin/tests/cases/kotlin_acme, starter, kotlin_stream), which runtime-kotlin compiles with ktlint and detekt (link/tests/generated). The layout is that of ktlint_official: the imports are sorted with `kotlin.` last, and the table object is imported only when it is in another package; a declaration is on one line when it is at most 110 characters wide, and otherwise is broken by the rules of src/emit/kotlin_service_fmt.rs (the type parameters one to a line, the descriptors of the codecs class always one argument to a line). The proto comment of a method is in the KDoc of its constants. The constants of the service object are per service (the ids, channels, deadlines, the sizes of its messages, `STREAM_WINDOW_NEEDED`); the numbers of the whole link are in the table unit (12.13.2).

Credit and consume: the runtime layer, and nothing in the generated code. A flow of the caller is cold; a send suspends while the peer has no room; an item counts as consumed when its collector has taken it, so a slow collector holds the sender back (TypedStreams.kt). The generated file never calls `consume` and never sets a window; the `config` of the table unit raises `streamWindow` to 1 only so that the link can stream.

### 12.6 C++
Files. Under api=service the cpp target writes, for each service, `NAME.service.hpp` (NAME is the file stem, 2.4) AND the flat `NAME.link.hpp` beside it, written as under api=flat: the service header does not replace the flat one, so no existing output changes. It writes once for the run `NAME.table.hpp` (12.13.2), which every service header includes. The two headers of one service declare the same constants in the same namespace (`kPublishReading`, the `kXMaxSize` of the payloads, the deadlines), so a program includes one of them for a service; unlike C (12.7) there is no `#error` for it, the compiler refuses the second declaration of a constant. `kMaxMessage` and `kStreamWindowNeeded` of a service are not among those constants: they are static members of its class (listing below), so that two services of one namespace (case two_services_one_package) can be included in one program. `SERVICE_SUFFIX` in src/emit/cpp_service.rs is the one place that names the infix.

Built (2026-12-27). Runtime: `tpp/link/cpp/ports.hpp` (with ports_topic.hpp, ports_unary.hpp and ports_stream.hpp) and `tpp/link/cpp/service.hpp` in runtime-cpp. The ports are the templates `TopicPublisher<T>`, `TopicSubscriber<T>`, `TopicPort<T>`, `UnaryCaller<Req, Rep>`, `UnaryCallee<Req, Rep>`, `ClientStreamCaller<Item, Rep>`, `ServerStreamCaller<Req, Item>`, `BidiStreamCaller<ReqItem, RepItem>` and the same four ending in Callee, and the Port forms of both sides. Each is a small value: a `Binding` (the link and the result of `Use`), a descriptor of the flat layer (`kPublishReading`, `kConfigureReporting`, ...) and, for a caller, the default deadline; it owns nothing. It calls the member functions of LinkBase that exist: `publish`, `on`, `call`, `serve` and the streaming overloads of 5.1 of api.md. service.hpp holds `Binding`, `Bind` (the check that every `Use` does on its link, below), the concept `LinkHandle` (a type with `operator->` that gives a LinkBase*, such as Connection; a `Link<Limits>` is not one and goes to the other overload) and `deadline_ms`.

The generated header gets, for the starter and role=both (shortened; each name has its doc comment):

```cpp
namespace acme::thermo::v1::link {
// the constants of 7.3 that belong to the service (ids, channels, deadlines, the sizes of its messages), and for the stream;
// kTableSize, kNamesDigest, kSchemaDigest, kPrefixDigests, kRetired and kChannelsNeeded are per link: they are in the table unit (12.13.2)
inline constexpr tpp::link::ReplyStreamMethod<::acme::thermo::v1::ReplayReadingsRequest, ::acme::thermo::v1::ReplayReadingsResponse> kReplayReadings{.id = 34, .channel = 3};
inline constexpr std::chrono::milliseconds kReplayReadingsDeadline{10000};
// kMaxMessage and kStreamWindowNeeded of the service are static members of the class below, not names of the namespace: two services of one package can be included together

/// The payload codecs of Thermometer: a witness, no data (13.1).
struct ThermometerCodecs { static constexpr tpp::link::Codec kId = tpp::link::Codec::Protobuf; };

/// The service Thermometer on a link that the caller owns.
class Thermometer {
 public:
  using Codecs = ThermometerCodecs;
  /// The largest payload of this service, in bytes.
  static constexpr std::uint32_t kMaxMessage = 30;
  /// The stream window this service needs: 1, ReplayReadings streams.
  static constexpr std::uint32_t kStreamWindowNeeded = 1;
  /// Handler table entries this service takes on the link: the handlers it installs. The retired ids are counted once, in the table unit.
  static constexpr std::uint32_t kHandlersNeeded = 3;     // role=both: 1 subscribe + 2 serve
  /// True when limits are enough for this service: channels, max_message, stream_window (the handlers: kHandlersNeeded of the table unit).
  static constexpr bool Fits(const tpp::link::Limits& limits);
  [[nodiscard]] static Thermometer Use(tpp::link::LinkBase& link, const Codecs& codecs);                     // a Link<Limits>, or *connection
  template <tpp::link::LinkHandle Handle> [[nodiscard]] static Thermometer Use(const Handle& link, const Codecs& codecs);   // a Connection: takes its operator->
  tpp::link::Status status() const;            // Ok, or why Use failed (the table of the link, the handler table); every member then answers it
  tpp::link::TopicPort<::acme::thermo::v1::PublishReadingRequest> PublishReading() const;
  tpp::link::UnaryPort<::acme::thermo::v1::ConfigureReportingRequest, ::acme::thermo::v1::ConfigureReportingResponse> ConfigureReporting() const;
  tpp::link::ServerStreamPort<::acme::thermo::v1::ReplayReadingsRequest, ::acme::thermo::v1::ReplayReadingsResponse> ReplayReadings() const;
};
}  // namespace acme::thermo::v1::link
```

The payload types are written fully qualified, as in 7.3, so that no member name can hide a message. The operations of the ports, for a callable `f` stored as in api.md 5.1 (trivially copyable, at most four pointers, checked at compile time) and `now` in milliseconds; the optional last argument of each `Call` is the deadline, `std::chrono::milliseconds`, default the `kXDeadline` of the member:

| Shape | Caller | Callee |
| --- | --- | --- |
| topic | `Status Send(const T&, now)`; `Status Send(const T&, now, done)` for an acknowledged topic | `Status Subscribe(f)` with f(const T&) |
| unary | `Result<tpp::link::Call> Call(const Req&, done, now)` with done(const Outcome<Rep>&) | `Status Serve(f)` with f(const Req&, Reply<Rep>) |
| client_stream | `Result<tpp::link::RequestStreamCall<Item>> Call(done, now)`; the handle has `send` and `end` | `Status Serve(f)` with f(Incoming<Item>&, Reply<Rep>) |
| server_stream | `Result<tpp::link::Call> Call(const Req&, items, done, now)` with items(Incoming<Item>&) and done(Rpc) | `Status Serve(f)` with f(Incoming<Req>&, StreamReply<Item>) |
| bidi_stream | `Result<tpp::link::RequestStreamCall<ReqItem>> Call(items, done, now)` | `Status Serve(f)` with f(Incoming<ReqItem>&, StreamReply<RepItem>) |

Each is a call of LinkBase with the descriptor filled in (`Send` is `publish`, `Subscribe` is `on`, `Call` is `call`, `Serve` is `serve`); the callable types and the Step, keep and Busy rules are those of api.md 5.1, Streaming calls in C++. Both `Use` overloads are `[[nodiscard]]`: the object that Use returns carries the status of its table check and of the claim of its handlers (`status()`), and a program that drops it never learns that the table was too small. The return types of the ports are written qualified because a member function named Call, with `Call` as its return type, changes the meaning of the name, and GCC rejects it (12.4).

Ended. A served stream must learn that its call ended without it. Step has one more value, `Step::Ended`, after `Failed`: the handler of a served stream (all three shapes) is run with it once, with `in.status` the Rpc that ended the call: `Cancelled` (the caller cancelled), `DeadlineExceeded` (the deadline of the call passed) or `Unavailable` (the session was lost). It is run only for a call that the handler did not end itself (an accepted `finish()`, `fail()` or reply is the end it already knows), it is the last step of the call, and the handler frees what it kept for the call: the StreamReply, the position, any item it holds with `keep()`. After it, `send`, `finish` and `fail` of the StreamReply return NotFound, and a handler treats NotFound from any of them as the end of the call too (the second signal, for a copy of the StreamReply that lives outside the handler's state). Without this step a handler that keeps a flag such as "a replay is active" never clears it for a cancelled call, and refuses every later request with Busy.

Implemented in runtime-cpp (2026-12-27): `Step::Ended` is in link/include/tpp/link/cpp/types.hpp (commit a35aa63), and `LinkBase` runs the handler of a served stream with it, once the slot is freed, for Ev::CallCancelled (status Cancelled), Ev::CallExpired (DeadlineExceeded) and, for every served stream still open, the loss, the close or the take-down of the session (Unavailable). The C service layer has the matching `ended` step (12.7).

Where the storage is, and who supplies it. The service object holds only a `Binding`: a pointer to the LinkBase (taken from the Connection, when one was given) and the `Status` of `Use`; no handler, no call. The Connection is in link/drivers/conn, not in tpp/link.hpp, so the generated header does not include it; a closed Connection ends the service, as a destroyed link does. Everything else is in the link, whose size the application fixed in its Limits:
- A handler (`Subscribe`, `Serve`) is one entry of the handler table, `Limits::handlers`. The service needs `Thermometer::kHandlersNeeded` of them: one for each topic it subscribes and one for each method it serves. `Use` takes them at once, before any `Subscribe` or `Serve`: it calls `Bind(link, names, schema_digest, handled, retired)` of service.hpp, which checks the table (below) and then `LinkBase::reserve(handled, retired)`: every id of the private `kHandled` array is claimed as `Reserved` (the room is counted and every id checked before anything is written, so a refused `Use` changes nothing), and every id of `kRetired` of the table unit is retired (a second retire of the same id is Ok and takes no entry). So the first `Use` takes the entries of the retired ids, `status()` says when the table is too small (`BufferTooSmall`), and a second `Use` of the same service, or of another that claims one of its ids, is `InvalidArgument` (a reserved id answers `Unimplemented` to the peer until `Serve` or `Subscribe` takes it). `acme_table::kHandlersNeeded` is the sum of the `kHandlersNeeded` of all services of the run plus the number of retired ids. `Serve` of an id that has a handler already is refused with `InvalidArgument` and keeps the first handler (12.13.3); `Subscribe` of a topic replaces its subscriber (12.12.29).
- A call in flight is an entry of the table of results awaited: `Limits::max_calls` and, for an acknowledged publish, `Limits::tx_slots` (the formula of link_bytes in link.hpp). A stream in flight takes one of the two slots for each max_calls entry (stream_table.hpp).
- `Fits(limits)` is constexpr. `Thermometer::Fits` checks the needs of the service: the channel of every method (whatever the role), its `kMaxMessage` and its `kStreamWindowNeeded`; `acme_table::Fits(kLimits)` of the table unit checks those of the whole link at compile time: `channels` ≥ `kChannelsNeeded`, `max_message` ≥ `kMaxMessage` of the table, `handlers` ≥ `kHandlersNeeded` (the sum) and `stream_window` ≥ `kStreamWindowNeeded`. The example of 12.13.3 has the `static_assert` that keeps `Limits::handlers` in step with the services.
- The Config of the link is the application's, as in api.md 1.2: the constants of the table unit (`acme_table::kNames`, which holds the count, the names digest and the prefix digests, and `kSchemaDigest`) go into it. The service does not build it, and `Use` refuses a link made with another table (12.13.3): `Bind` compares `LinkBase::names_count()`, `names_digest()` and `schema_digest()`, which tell the numbers the link was made with, with those of the table unit, and answers `InvalidArgument` when any differs; a closed Connection is `BadState`.


What the author of the C++ starter found unclear (2026-12-27), each checked against the generated `thermo.service.hpp` of the case starter_device and the headers of runtime-cpp link/include/tpp/link/cpp:

- `Limits::scratch` is the buffer that every typed send encodes into (a publish, a call's request, a reply, an item), so it must hold the largest payload the device sends, `kMaxMessage` of the service or the table (30 in the starter), and a payload that does not fit is `TooLarge`. `kMaxReplySize` (24) is the largest reply of the unary and request-stream methods the role serves: it sizes the kept replies (`min(scratch, max_message)` per entry) and is not a bound for `scratch`, although its comment suggests one. Leave `scratch` at 0, which means `max_message`, unless the memory is short.
- `Thermometer::Fits(limits)` checks the channels, `max_message` and `stream_window` and not the handler count; `link_table::Fits(limits)` checks all four, `handlers` included. A handler table that is too small is found by `status()` after `Use` (`BufferTooSmall`) at run time, so `static_assert` both, as the starter does (`link_table::Fits(kLimits) && Thermometer::Fits(kLimits)`).
- The `CodecFor<T>` specialisation of every message the role sends or receives must be declared before the first use of the port that needs it (`Send`, `Serve`, `Call`, `Subscribe`), in the same translation unit: include the codec header before the service header. The service header itself does not use `CodecFor`; the ports do, in members that the compiler instantiates at the end of the unit, so a specialisation declared a few lines after the call also compiles with clang and with GCC 15, and only a check that comes first breaks it (a `static_assert(Encodable<T>)` or a concept test before the specialisation is declared: the satisfaction is decided once, and GCC then says that it "changed from 'false' to 'true'"). With no specialisation at all, the first error is `static assertion failed: specialise CodecFor<T> with encode` (or `... with decode`) at typed.hpp, and below it the note `implicit instantiation of undefined template 'tpp::link::CodecFor<acme::thermo::v1::PublishReadingRequest>'`; the name in the last note is the message that lacks its codec, and the line that names your call comes last in the chain of "in instantiation of" notes.
- `StreamReply<T>` has no default constructor, only `StreamReply(LinkBase*, call_id)`, so a member cannot be declared without a value. A device holds the right to answer between steps in one of two ways: a placeholder `StreamReply<T> out{nullptr, 0}` that is assigned in `Step::Start` (the starter, with a flag `active` that says when it may be used, because a send on the placeholder would dereference a null link), or a `std::optional<StreamReply<T>>` that is set in `Step::Start` and reset in `Step::Ended` (examples/streams/count.cc). The copy is cheap (a pointer and an id) and stays valid until the call ends: after that its `send` answers `NotFound`.
- `Limits::parked` of the starter is 2, not the default 1 (commit 9c2d259 of runtime-cpp; 44 bytes more on a 32-bit target). A device can have two replies to keep at once: the answer of a unary `ConfigureReporting`, which the core refuses while the channel's position is held, and the end of the replay, `finish()`. With one entry the second of them finds none free: the finish answers `WouldBlock` and the call ends only when `Step::Ready` runs and the handler finishes again (`cpp/replay_stall_test.cc` ends the replay Ok with a lost acknowledgement that keeps a `ConfigureReporting` reply at the moment of the finish, in both orders), and with two entries the finish is kept at once and needs no second try.

Credit and consume: the runtime layer (api.md 5.1). A handler that returns Ok for an item has taken it, and `LinkBase::receive` consumes it as soon as the core has counted it; `in.keep()` defers it; the generated header does not call `consume`. Kept replies: a reply that the core refuses with `WouldBlock` is kept in the Link (one of `Limits::parked`) and sent at the next `Ev::CanSend`, oldest first; `Reply::ok` is `Ok` for a kept reply and `WouldBlock` when no entry is free (12.8, rule 2). A `StreamReply::finish` or `fail` that finds no entry free is `WouldBlock` too, and then the handler of the stream is run with `Step::Ready` at the next `Ev::CanSend` and ends the call again there (below, and 12.8); a finish that was kept gets no `Ready`.

### 12.7 C
Built (2026-12-27); the untested parts are in "Not done yet". No heap. The service API of C is the output of the parameter `api` (2.3). It is written as `NAME.service.h` and `NAME.service.c` for each service (NAME is the file stem, 2.4), next to the flat `NAME.link.h` and `NAME.link.c`, which `api=flat` writes exactly as in 7.2, byte for byte, and which stay as the lower layer: the service functions are thin calls to `tpp_link_publish_msg`, `tpp_link_call_msg` and `tpp_link_reply_msg` of link_typed.h, which do what the flat wrappers did in one line each. Both headers declare the same macros and types, so a program includes one of them. The rule is in the service header, which says (golden file plugin/tests/cases/starter/golden/acme/thermo/v1/thermo.service.h): `#ifdef ACME_THERMO_V1_THERMO_LINK_H` then `#error "include thermo.service.h or thermo.link.h, not both: they declare the same names"`; the guard is the path of the flat header in capitals, and the names in the text are the two file names without their directory. The check is one way: the flat header does not look at the service guard, so a program that includes the service header first and the flat one second gets the repeated definitions from the compiler and not this text. A run writes, for each service, `NAME.service.h`, `NAME.service.c` AND the flat `NAME.link.h` and `NAME.link.c` beside them, and once for the run the table unit (12.13.2); the C service header does not include the table unit. C has no overloading, so the service functions take the service as their first argument: `thermo_link_publish_reading(&thermometer, &request, now)`, `thermo_link_configure_reporting(&thermometer, &request, on_reply, user, now)`. Their names are those of the scheme of 12.4, which is not the flat scheme: the flat wrappers of the same methods are `thermo_link_publish_publish_reading` and `thermo_link_call_configure_reporting`, and they are in the flat file only. The service file does not have them, nor `thermo_link_handlers`, `thermo_link_on_message` and `thermo_link_on_request`, which the service object and `thermo_link_attach` replace (the dispatch functions are the `ops` of the hub, 12.13.3). What is the same as in 7.2: the macros of ids, sizes and deadlines (`PREFIX_ID_*`, `_MAX_SIZE`, `_DEFAULT_DEADLINE_MS`), `thermo_link_reply_configure_reporting(cx, status, rep, now)` and `thermo_link_call_ctx` (a served call's context already names the link and the codecs, and has one more private member, the service that holds the call), and the codecs struct with its CODEC macros (it gets two fields, `struct_size` and `codec_id`, 13.2). What is not in the service file: the numbers of the whole link (`THERMO_LINK_N`, the digests, `thermo_link_prefix_digests`, `thermo_link_fill_config`), which are in the table unit (12.13.2); it has `PREFIX_STREAM_WINDOW_NEEDED` of its own.

The service object is caller storage, defined in the header so that it can be a static, and zero before `attach`. Its fields are private: a node of the hub (two pointers: the next service of the hub and the function table of this service, 12.13.3), the link, the codecs, one handler pointer and one user pointer for each member that the role receives, and an array of slots, `THERMO_LINK_SLOTS` long (`#ifndef` in the header, default 8, two tables of the default max_calls of 4). A slot holds one open call of this side, and it is keyed by two values together: the side (caller, for a call this side issued; callee, for a call it serves) and the call id. The two call tables of the core number their calls separately, so the same call id can be open at once as an issued call and as a served call, and an item carries only its call id and no method id (`tpp_link_item`): a search by call id alone could find the slot of the other side. The generated `on_item` (an ITEM reaches a callee) looks up (callee, call id), `on_ritem` (an RITEM reaches a caller) looks up (caller, call id), the slot names the member, and the poll of the service hands the side of the slot to `tpp_link_consume`. A slot holds, for a call issued, its done function and its user; for a stream, also the member and the number of items the handler has taken but not yet consumed. A service with no call and no stream member has no slots. When no slot is free, a call returns `TPP_LINK_E_WOULD_BLOCK` and a served stream's REQUEST is answered BUSY (the peer sends it again). A slot is freed when the done function has run, when the call ends, and at the loss of the session. The slots of one service are its own: a service with no free slot does not take one from another service of the link (12.13.3).

Kept replies (built 2026-12-27; plugin commits b37aa1d to 2dc8cf6, src/emit/c_service_keep.rs and c_service_step.rs; tests plugin/tests/twoway_e2e.rs, pump_e2e.rs, service_nostream.rs and cpp_pump.rs, see 12.13.6). The core refuses a reply with WOULD_BLOCK while the position of its channel holds this side's own message, or when no tx slot is free (spec.md 6.7). The service does not give that refusal to the handler: `PREFIX_reply_METHOD`, `PREFIX_finish_METHOD` and `PREFIX_fail_METHOD` try the core, and on WOULD_BLOCK they keep the encoded reply (at most `PREFIX_REPLY_MAX_SIZE` bytes, the largest reply that this side serves with one reply) in a slot of the service: the slot of the served stream, or, for a unary call, a free one of `PREFIX_SLOTS`, which the calls issued by this side use as well. The function returns TPP_LINK_OK for a reply that was kept. `PREFIX_poll` sends the kept replies after TPP_LINK_EV_CAN_SEND, oldest first. A kept reply that the core refuses again holds back the newer ones of its channel, and a reply given later on that channel goes behind it, never ahead. `PREFIX_poll` reports progress, so that the loop steps again, only for a reply that the core accepted: a refusal does not keep the loop spinning. A call that ends before its reply is sent (cancel, deadline, loss of the session) drops the kept reply, which is never sent, and a served stream whose finish or fail is kept gets no `ended` step. The function returns TPP_LINK_E_NOT_FOUND for a call that is over or whose reply is kept already, and TPP_LINK_E_WOULD_BLOCK, with nothing kept, when no slot is free or the reply is longer than `PREFIX_REPLY_MAX_SIZE`: then the handler keeps the reply itself (12.8, rule 2); that is a unary reply: the finish and the fail of a served stream are always kept, in the slot of the call, so they never need a free one. The storage, as measured on a 64-bit machine: a slot grows from 40 to 80 bytes (`reply` is 24 bytes in the starter, the other new fields 16; the `blocked` mark of the ready step fits in the padding that was there, so the numbers did not change with it), and with the 8 slots of the default the device object of the starter grows from 384 to 712 bytes; a service that serves nothing (role host) does not change. Define `PREFIX_SLOTS` before the include to lower it, as long as the issued calls, the served streams and the replies that can be kept at once fit. The file-level helpers of the service file (`PREFIX_over`, `_waiting`, `_keep`, `_offer`, `_answer`, `_step`, `_ready`, `_on_event`, `_owns`, `_poll`) and the functions `PREFIX_cancel_METHOD` (a method named like `cancel_x` of another is refused the same way) and the macros `PREFIX_REPLY_MAX_SIZE` and `PREFIX_STEP_*` are in the list of names of src/model/c_names.rs, so a method named Keep, Offer or Answer is refused (case clash_c_reserved); tests/c_clash_names.rs fails when the generated C writes a file-level name that the list does not have.

Setup takes four steps, because tpp_link_config holds the callbacks and the core copies it at init. Two services or ten, the steps are the same:

1. `tpp_link_hub_on_event(&hub, fn, user)`, if the application wants its own events (12.13.5).
2. `X_link_attach(&hub, &service)` for each service, before the link exists. The order does not matter.
3. `tpp_link_hub_fill(&hub, &cfg)`: the numbers of the table, the codec list, the callbacks and `cfg.user` go into the config, and the hub is frozen.
4. After connect, `X_link_use(&service, link, &codecs)` for each service, and the `serve` and `subscribe` functions of its members.

The generated functions of a service, and the runtime functions of the hub (12.13.3):

```c
/* GENERATED (api=service, role=both) */
int32_t thermo_link_attach(tpp_link_hub *hub, thermo_link *svc);   /* before the link exists: puts svc in the list of hub. INVALID_ARGUMENT for a NULL, for a service that is already
                                                                         attached, for a frozen hub (tpp_link_hub_fill ran), and for a service generated from
                                                                         another table than the first service of the hub (12.13.3: the count, the names digest or the schema digest differ) */
int32_t thermo_link_use(thermo_link *svc, tpp_link *link, const thermo_link_codecs *codecs);   /* after connect: remembers both; INVALID_ARGUMENT for a NULL, a codecs struct that is too short, for a service that
                                                                         is not attached, or a codec_id other than TPP_LINK_CODEC_PROTOBUF; nothing is sent */
```

A service has no public poll: `tpp_link_hub_poll(&hub, now_ms)` runs the poll of every service (12.9). The application calls it after every `tpp_link_conn_step` (12.9).

Several services on one link. The hub is the only owner of the callbacks of the config: `tpp_link_hub_fill` refuses (INVALID_ARGUMENT, config untouched) a config that already has an `on_message`, `on_request`, `on_item`, `on_ritem`, `on_event` or `user`, so nothing is replaced silently, and it routes every message, call, item and event to the service that owns it (12.13.3). This replaces the earlier rule of one service for each config: the updates capability puts its updater next to the application's own service on one link.

The members, with role=both. Types are those of the payload header. Every callback that the service calls ends with `uint64_t now_ms`, the time of the call into the runtime that led to it (below, "Time"); `done` functions get the status of the call (TPP_LINK_STATUS_*, 0 is OK) and the decoded reply, which is valid until the function returns and is NULL unless the status is 0. Every function that starts a call takes `deadline_ms` (0 means `PREFIX_METHOD_DEFAULT_DEADLINE_MS`, the deadline of link.yaml) and gives the id of the call in `*call_id` (NULL is allowed); every call has a cancel function:

| Member | Function |
| --- | --- |
| topic, publisher | `int32_t thermo_link_publish_reading(thermo_link*, const PublishReadingRequest *m, uint64_t now_ms)` |
| topic, subscriber | `int32_t thermo_link_on_publish_reading(thermo_link*, int32_t (*fn)(void *user, const PublishReadingRequest *m, uint64_t now_ms), void *user)` |
| unary, caller | `int32_t thermo_link_configure_reporting(thermo_link*, const Req *req, void (*done)(void *user, int32_t status, const Rep *rep, uint64_t now_ms), void *user, uint32_t deadline_ms, uint32_t *call_id, uint64_t now_ms)` and `int32_t thermo_link_cancel_configure_reporting(thermo_link*, uint32_t call_id, uint64_t now_ms)` |
| unary, callee | `int32_t thermo_link_serve_configure_reporting(thermo_link*, int32_t (*fn)(void *user, const thermo_link_call_ctx *cx, const Req *req, uint64_t now_ms), void *user)`; answer with `thermo_link_reply_configure_reporting(cx, status, &rep, now_ms)` |
| server_stream, caller | `thermo_link_replay_readings(thermo_link*, const Req *req, int32_t (*on_item)(void *user, uint32_t call_id, const Item *item, uint64_t now_ms), void (*done)(void *user, int32_t status, uint64_t now_ms), void *user, uint32_t deadline_ms, uint32_t *call_id, uint64_t now_ms)` and `thermo_link_cancel_replay_readings(thermo_link*, call_id, now_ms)` |
| server_stream, callee | `thermo_link_serve_replay_readings(thermo_link*, const thermo_link_replay_readings_steps *steps, void *user)`; the steps are `start(user, cx, req, now_ms)`, `failed(user, cx, status, now_ms)` (optional), `ended(user, cx, status, now_ms)` (optional; below) and `ready(user, cx, now_ms)` (optional; below); then `thermo_link_send_replay_readings(cx, &item, now_ms)` for each item, and `thermo_link_finish_replay_readings(cx, now_ms)` for the REPLY with status OK (no payload) or `thermo_link_fail_replay_readings(cx, status, now_ms)` for a status other than OK |
| client_stream, caller | `thermo_link_upload_samples(thermo_link*, done(user, status, rep, now_ms), ready(user, call_id, now_ms), user, deadline_ms, uint32_t *call_id, now_ms)`, then `thermo_link_put_upload_samples(thermo_link*, call_id, &item, now_ms)`, `thermo_link_end_upload_samples(thermo_link*, call_id, now_ms)` and `thermo_link_cancel_upload_samples(thermo_link*, call_id, now_ms)`; `ready` may be NULL |
| client_stream, callee | steps `start(user, cx, now_ms)`, `item(user, cx, const Item*, now_ms)`, `end(user, cx, now_ms)`, `failed`, `ended`; the handler answers `end` with `thermo_link_reply_upload_samples(cx, status, &rep, now_ms)` |
| bidi_stream, caller | `thermo_link_exchange_samples(thermo_link*, on_item(user, call_id, item, now_ms), done(user, status, now_ms), ready(user, call_id, now_ms), user, deadline_ms, uint32_t *call_id, now_ms)`, `thermo_link_put_exchange_samples`, `thermo_link_end_exchange_samples`, `thermo_link_cancel_exchange_samples` |
| bidi_stream, callee | steps as client_stream (`ended` included) and `ready(user, cx, now_ms)`, and `thermo_link_send_exchange_samples(cx, ...)` for each reply item, `thermo_link_finish_exchange_samples(cx, now_ms)` and `thermo_link_fail_exchange_samples(cx, status, now_ms)` |

(Return type int32_t where none is written. UploadSamples and ExchangeSamples are not in the starter; they stand for a client_stream method and a bidi_stream method, as ReplayReadings stands for server_stream.) The arguments of a function that starts a call are in one order for every shape: the service, the request (unary and server stream), the callbacks (`on_item`, `done`, `ready`, those the shape has), `user`, `deadline_ms`, `call_id`, `now_ms`. With a role, only the functions of its side are written. The words are those of 12.4: no word for the side that publishes or starts a call, `on_` for a subscriber, `serve_`, `reply_`, `send_`, `finish_`, `fail_`, `cancel_` for the caller that ends its own call, and `put_` and `end_` for the request items of a caller (not `send_`, which a bidi method would then have twice); two names that meet are refused (12.4, 12.13.4 (5)). A function of a caller returns `TPP_LINK_E_UNSUPPORTED` before it sends the REQUEST when the peer's stream_window is 0 (tpp_link_get_peer_info, as the C++ layer does); the core cannot know the method classes (spec.md 7.7). The own window needs no check: `tpp_link_hub_fill` raises it to what the services need.

What the code does where the first design said otherwise (2026-12-27; the golden files of plugin/tests/cases/stream_service and starter are the exact text):
- `failed` returns void and is not retried; only the END of a request stream is, by the poll, after CAN_SEND, when the handler answered BUSY.
- Required steps: `start` for a server stream, `item` and `end` for a client stream, `item` for a bidi stream. A `serve_` that leaves one NULL returns `TPP_LINK_E_INVALID_ARGUMENT`, as it does for a NULL service or handler; `failed` and `ended` are optional.
- A call, a publish or a stream function before `PREFIX_use` returns `TPP_LINK_E_NOT_OPEN`. A second `serve_` of a member returns `TPP_LINK_E_INVALID_ARGUMENT` and keeps the first handler; a second `on_` replaces the handler (as the C++ `Subscribe`).
- `PREFIX_attach` and `PREFIX_use` are the two setup functions of the service; the hub's `tpp_link_hub_attach` is called by the first, never by the application (12.13.3).
- With the build option `--//link:streaming=false` the hub leaves the item callbacks and the window alone (12.13.3); the generated C builds and runs in that build with the topic and the unary members, and a stream method is refused with UNSUPPORTED (plugin/tests/service_nostream.rs).

Ended. A served stream must learn that its call ended without it. The step `ended(user, cx, status, now_ms)` is run once, with status TPP_LINK_STATUS_CANCELLED (1, EV_CALL_CANCELLED: the caller cancelled), TPP_LINK_STATUS_DEADLINE_EXCEEDED (4, EV_CALL_EXPIRED) or TPP_LINK_STATUS_UNAVAILABLE (14, the loss of the session, for every served stream still open). It is run only for a call that the handler did not end itself (a `finish`, a `reply` or a `fail` that returned OK is the end it knows), it is the last step of the call, and the generated code frees the slot after it. The handler frees its state in it. After it, `thermo_link_send_*` and `thermo_link_finish_*` on that context return TPP_LINK_E_NOT_FOUND, and a handler treats NOT_FOUND from either as the end of the call too. The generated `on_event` makes the step from the three events (arg is the call id, looked up as (callee, call id)); the core needs nothing new. The C++ layer has the matching `Step::Ended` (12.6): implemented in runtime-cpp. The C service layer has the same step (plugin/tests/e2e/service runs the cancel and the loss of the session; the deadline reaching `ended` has no test yet).

Time, deadline, cancel, ready and fail (built 2026-12-27, plugin commits a67b2fc, 6636250 and 0ba6ba7, runtime-cpp c7d0fcf for `tpp_link_now_ms`, src/emit/c_service_sig_call.rs and c_service_ready.rs; the golden files of stream_service, starter, twoway and two_services_one_package are the exact text). These four points came from the starter device, whose author found the first design awkward; the C++ and Kotlin layers have most of them already (the table in 12.8).

- Time. A handler used to get no time, although `reply_`, `send_`, `finish_` and `fail_` need one. Now every callback that the generated layer calls ends with `uint64_t now_ms`: the handler of a topic, the handler of a unary call, every step of a served stream (`start`, `item`, `end`, `failed`, `ended`, `ready`), and `on_item`, `done` and `ready` of a caller. The value is the now_ms of the call of the application into the runtime that led to the callback: the receive that delivered the message, request or item, the tick or the cancel that ended the call, the step that raised the event. The core's own callbacks carry no time, so the generated dispatch functions read it with `tpp_link_now_ms(link)`, the one function that was added to the core for this (api.md section 2, functions.h; ABI 1.2, because the repository's rule is that a new function raises the minor number, api.md section 4 rule 8; no struct changed and the wire is the same). The core records the time at every entry point, never lets it go back (spec.md section 1), and the callbacks run inside the entry point, so the value is the time the core itself works at. A step that the poll runs (`ready`, and the END step that is run again after CAN_SEND) gets the now_ms of the `tpp_link_hub_poll` that ran it. A handler gives its now_ms to `reply_`, `send_`, `finish_`, `fail_`, `put_`, `end_` and `cancel_`, and needs no clock of its own; a program that wants the time outside a handler (the device, to take a reading) keeps its own, as the starter does.
- The calls of the host. Every function that starts a call (unary and the three stream shapes) takes `uint32_t deadline_ms`: 0 is the default of the method (`PREFIX_METHOD_DEFAULT_DEADLINE_MS`, from link.yaml), any other value is the deadline of this call, for the whole call, the stream included, counted from the call; a value above 2097151 ms (TPP_LINK_MAX_DEADLINE_MS) is INVALID_ARGUMENT from the core, with nothing sent and the slot freed. It gives the id of the call in `*call_id` (NULL is allowed), for the unary call too. `PREFIX_cancel_METHOD(svc, call_id, now_ms)` cancels an open call of that method that this side issued: `tpp_link_cancel` runs the `done` function inside it with CANCELLED (the slot is free after), and the device's served call gets its `ended` step with CANCELLED when the CANCEL arrives. NOT_FOUND for an id that is not an open call of this method (already ended, never issued, or the call of another method: the function does not cancel a call it does not own); INVALID_ARGUMENT for a NULL service; NOT_OPEN before `PREFIX_use`. Cancel from inside `done` finds the call over: NOT_FOUND.
- Ready. A sender that is told WOULD_BLOCK for lack of credit, of the channel's position or of a transmit slot is told when it can try again, once, and never when nothing was blocked. The senders are the `send_` of a served reply stream and the `put_` and `end_` of a caller. A refusal marks the slot of the call as blocked. The core raises TPP_LINK_EV_CAN_SEND once for the refusals since the last one (spec.md 6.7); the event function of the service, which already had it for the kept replies, turns every blocked slot into a due one, and the next `PREFIX_poll` clears the mark and runs the `ready` step of the member once for each: `ready(user, cx, now_ms)` in the steps of a served stream, `ready(user, call_id, now_ms)` that the caller gave to the call function (NULL for none). `ready` is a signal to try again, not a promise: a send in it can answer WOULD_BLOCK again, and then `ready` runs again after the next CAN_SEND. It does not run for a call that is over, for a served stream whose finish or fail is kept (the call has ended for its handler), or after a refusal that the service keeps itself (a reply, finish or fail: the poll offers them after CAN_SEND, as before). A start function that answers WOULD_BLOCK (no slot is free) has no call to mark, and the application asks again at its own turn (12.8, rule 1). `PREFIX_poll` returns non-zero when it ran a `ready` step, so the loop steps the link again. The starter device sends its replay from `start` and from `ready` and has no periodic retry.
- Fail and reply with a status that makes no sense. `PREFIX_fail_METHOD(cx, status, now_ms)` with status OK (0) sends nothing and returns TPP_LINK_E_INVALID_ARGUMENT: a fail with OK would be a finish, and the function that ends a call with OK is `finish_` (the doc comment of the function says so; plugin/tests/service_e2e.rs runs it, with a fail of 17 and a reply of 17 and of -1). A status outside 0..16 is INVALID_ARGUMENT for `fail_` and for `reply_`, and nothing is sent. What the reply function of a unary call (and of a request stream) does with the statuses that look odd, found in c_service_keep.rs: status 0 with rep NULL answers OK with an empty payload, the message with every field at its default, which is a valid reply and is not refused; a status other than 0 ignores rep, since a REPLY with an error has no payload (the core accepts an optional detail, the service does not send one). Neither case changed.

An item handler, and the on_item of a caller, returns `TPP_LINK_OK` for an item it has taken, or `TPP_LINK_E_BUSY` to have it sent again, as on_message does. The steps and the handlers get the item decoded into a local message of the payload type (zeroed first, as the dispatch of 7.2 does), valid until they return.

Credit and consume are in the generated code, not in the core and not in a typed layer, because the C typed layer (link_typed.h) has no streaming and the core never consumes by itself (spec.md 7.7, rule 2). The generated on_item and on_ritem find the slot of the call, decode and call the handler; for an item that the handler took (result OK) they raise the slot's count. They cannot call `tpp_link_consume` there: the core counts an item only after the callback returns, and consume is not among the entry points that a callback may call (section 2 of api.md). The poll of a service (the hub calls it, `tpp_link_hub_poll`, 12.13.3) calls `tpp_link_consume` for the counted items of every slot, then, after EV_CAN_SEND, offers the kept replies to the core (above) and runs again the steps (END, failed) that a handler refused with BUSY and that wait for EV_CAN_SEND, and frees the slots of calls that are over. It returns non-zero when it consumed or retried anything, or when the core accepted a kept reply, zero when it did nothing, and `tpp_link_hub_poll` returns non-zero when any service did. Consume only queues the GRANT: the next step of the link sends it, and the time that the last step gave (`next_ms`) was computed before poll ran. So the loop of the application runs `tpp_link_conn_step` again while `tpp_link_hub_poll` returns non-zero, and waits only after a step that was not followed by work (12.9, and the loops of 12.11). The generated code builds no GRANT: the core does, from consume. The application keeps its own events through `tpp_link_hub_on_event(&hub, fn, user)`, registered before `tpp_link_hub_fill`: the hub gives every event to the services and then calls fn, last, once for every event (12.13.5). The generated `on_event` of a service makes the `ended` step from the events of its own calls and from the loss of the session; it is a function of the service's `ops`, not a callback of the config.

### 12.8 Errors
Where the three kinds of failure reach the application. A local rejection means nothing was sent. The final status is the status of spec.md 7.5 (google.rpc.Code), which the callee gave or the link made (deadline, loss of the session).

| What happened | Kotlin | C++ | C | Go | Rust |
| --- | --- | --- | --- | --- | --- |
| Local rejection: NOT_OPEN, UNKNOWN_ID, TOO_LARGE, NO_CODEC, the encoder failed, streaming unusable, the link is closed | the call throws a LinkException: NotOpen, UnknownId, TooLarge, CodecMismatch, the exception of the codec, StreamingUnsupported, LinkClosed. WOULD_BLOCK does not exist: the call suspends | the Status of the member (inside the Result of a Call): NotOpen, UnknownId, TooLarge, NoCodec, the Status of the codec (BufferTooSmall becomes TooLarge), Unsupported, BadState. WouldBlock is normal: the data is the caller's, try again after Ev::CanSend | the negative code returned, as in api.md 6.1 (TPP_LINK_E_NOT_OPEN, ..., TPP_LINK_E_UNSUPPORTED, TPP_LINK_E_WOULD_BLOCK) | the call returns the error: `link.ErrNotOpen`, `ErrUnknownID`, `ErrTooLarge`, `ErrNoCodec`, the error of the codec, `ErrUnsupported`, `ErrClosed` (`errors.Is`). WOULD_BLOCK does not exist: the call waits | `LinkError::Core(Error::NotOpen)`, `UnknownId`, `TooLarge`, `NoCodec`, `Unsupported`; `LinkError::Codec(text)` when the codec failed; `LinkError::Closed` for a closed link. WOULD_BLOCK does not exist: the runtime queues the send |
| Final status other than OK | `CallFailed(status, detail)` thrown by the invoke, or by collecting the flow | `Outcome<Rep>::status` (an `Rpc`) in the done callable of a call; `done(Rpc)` of a stream with a reply stream | the `status` argument of the done function (TPP_LINK_STATUS_*) | `*link.StatusError{Code, Detail, Op}` from the call, from `Recv` or as the last pair of `All`; `errors.Is` matches `link.ErrUnavailable` and the other targets, `context.DeadlineExceeded` and `context.Canceled` | `LinkError::Status(Status)` from the call, from `recv` or from `close_and_recv` |
| The reply cannot be decoded | `DecodeFailed` (the call is complete: no CallFailed) | the Outcome has `Rpc::Internal` | status TPP_LINK_STATUS_INTERNAL (13), reply NULL | an error of the call that is not a `*StatusError` (the call is complete: no CANCEL) | `LinkError::Codec` (the call is complete: no CANCEL) |
| The request cannot be decoded (callee) | the handler does not run; the REPLY is INVALID_ARGUMENT | the handler does not run; ACK MALFORMED, so the caller's status is INVALID_ARGUMENT | the dispatch returns TPP_LINK_E_INVALID_ARGUMENT: the same | the handler does not run; the REPLY is INVALID_ARGUMENT (`link.Serve`) | the handler does not run; the REPLY is INVALID_ARGUMENT (`serve_typed`) |
| A published payload cannot be decoded (subscriber) | the collector skips it and goes on; MALFORMED only when every collector failed | the handler does not run; ACK MALFORMED | the dispatch returns TPP_LINK_E_INVALID_ARGUMENT | the subscription skips it and goes on; MALFORMED only when no other subscriber of the topic took it | the subscription skips it and counts it (`dropped()`); the publisher was told OK when the message reached the subscription, so MALFORMED is never answered |
| A stream item cannot be decoded | reply item: `DecodeFailed` from the flow and the call is cancelled; request item: the call ends INVALID_ARGUMENT | the item is answered MALFORMED; its sender's call ends INVALID_ARGUMENT, or the callee's step is Failed for a reply item (spec.md 7.7) | the same as C++ (the failed step) | callee: `Recv` returns a `*StatusError` INVALID_ARGUMENT; caller: the error of the codec from `Recv` | `recv` returns `LinkError::Codec` (the `?` of a handler turns it into INVALID_ARGUMENT); the runtime does not cancel the call |
| The handler cannot take it now | not applicable (a coroutine) | `Status::Busy`: the peer sends it again | `TPP_LINK_E_BUSY` | not applicable for a handler (a goroutine); a full subscription channel (`SubscribeBuffer`) answers BUSY and the publisher sends again | not applicable for a handler (a task); a full subscription (16 messages) answers BUSY for an acknowledged message, and a best-effort message loses its copy for that subscription |
| A set-up that is refused: a second serve of an id, a link or a service of another table, a frozen hub (12.13.3) | `IllegalArgumentException` from `serve` or `use` (a programming error, not a LinkException) | `Status::InvalidArgument` from `Serve`, and in `status()` after `Use` (also `BufferTooSmall` for a handler table that is too small, `BadState` for a closed Connection) | `TPP_LINK_E_INVALID_ARGUMENT` from `attach`, `tpp_link_hub_fill`, `tpp_link_hub_on_event`, `use` or a second `serve_`; `fill` leaves the config untouched (`TPP_LINK_E_ABI_MISMATCH` for a config of another version) | `Serve` returns `link.ErrInvalidArgument` for a second serve of an id; `UseNAME` does not check the table (the runtime has no accessor for the Config of a link): `Check` of the table unit does, on an open session | `LinkError::AlreadyServed` from `serve` for a second serve of an id; `using` does not check the table (it has no session): `check` of the table unit does, on an open session |
| The session is lost | `CallFailed(UNAVAILABLE)`; the flows throw it | done with `Rpc::Unavailable`; a served stream gets `Step::Ended` with Unavailable (12.6) | done with status UNAVAILABLE (14); a served stream gets its `ended` step with 14; the slots are freed | `*StatusError` UNAVAILABLE (`errors.Is(err, link.ErrUnavailable)`); the streams return it; `Close` ends the calls with `link.ErrClosed` or UNAVAILABLE | `LinkError::Status(UNAVAILABLE)`; the streams return it; a closed link answers `LinkError::Closed` |

Abilities of the three layers (2026-12-27). What each language gives a program for the calls of one method, with the member that offers it, read from the sources: C++ runtime-cpp link/include/tpp/link/cpp (ports_unary.hpp, ports_stream.hpp, call.hpp, stream_call.hpp) and Kotlin runtime-kotlin link/src/main/kotlin/dev/tpp/link (ports, Sends.kt, Served.kt, LinkException.kt). MISSING means that the layer has no such ability. Three cells that were MISSING (C++: a sender told when it can send again, and failing with OK; Kotlin: failing with OK) were filled the same day (runtime-cpp: `Step::Ready`, which a refused `finish` or `fail` of a `StreamReply` marks too, `RequestStreamCall::ready()`, the refusal in `Reply::fail` and `StreamReply::fail`; runtime-kotlin: the refusal in `CallFailed`); two cells are still MISSING, both in Kotlin: the call id, and the reason a served call ended (the last row). The smallest change that would fill each, not built: for the id, an `invoke` and a flow that show the id the core gave the call (its cancel stays the cancel of the coroutine); for the reason, `Served.cancel` cancelling the coroutine with a `CancellationException` of its own for each of CALL_CANCELLED, CALL_EXPIRED and the end of the session, in place of one message.

| Ability | C (generated service, 12.7) | C++ | Kotlin | Go | Rust |
| --- | --- | --- | --- | --- | --- |
| A handler knows the time | every callback ends with `uint64_t now_ms` (topic handler, unary handler, each step, `on_item`, `done`, `ready`) | offered without a value: `Reply::ok(rep)`, `StreamReply::send/finish/fail`, `Call::cancel()`, `RequestStreamCall::send(v)/end()` use the time of the latest entry point (`LinkBase::now_`, private); a handler cannot read it, and none needs it | not needed and not offered: the handler is a coroutine, and every send reads the clock of the Link (`clock.nowMs()` in Sends.kt and Submitter.kt) | not needed and not offered: a handler is a goroutine, and the runtime reads the clock of the Config (`Config.Clock`) | not needed and not offered: a handler is a task, and the runtime reads its own clock |
| The caller sets a deadline | `deadline_ms` argument of every call function, 0 is the default of the method | `Call(..., now, std::chrono::milliseconds deadline)` of every Caller port | `timeout: Duration = deadline` of `invoke` of every Caller | the deadline of `ctx`, else `NAMEDeadline` of the table (the `Deadline` of the Method), else `Config.Deadline` | no parameter: the `Method` of the table (`NAME_DEADLINE`, else 30 s); a shorter one is `tokio::time::timeout` around the call, whose drop cancels it |
| The caller cancels | `PREFIX_cancel_METHOD(svc, call_id, now_ms)` | `Call::cancel()` and `cancel(now)` of the handle that the call returns; the destructor cancels too | cancelling the coroutine that calls, or the collector of the flow (`callStream` cancels the call in the core); no member named cancel | cancelling the `ctx` of the call (the runtime sends a CANCEL and returns `ctx.Err()`); `Close()` of a stream handle | dropping the call future, or `close()` of a stream (dropping the stream cancels too) |
| The caller learns the call id | `*call_id` of every call function | `Call::id()` | MISSING: `invoke` and the flows show no id | MISSING: `Call` and the stream types show no id | MISSING: the `Stream` of the runtime and the typed streams show no id |
| A sender is told when it can send again | the `ready` step (served stream) and the `ready` callback of the call function (caller), run by `PREFIX_poll` once for each blocked sender | `Step::Ready` for the handler of a served reply stream (and of both streams) after a `StreamReply::send` answered `WouldBlock`, or a `finish` or `fail` that answered `WouldBlock` because no `Limits::parked` entry was free (runtime-cpp commit 260f40b), run once from `Ev::CanSend`, after the kept replies were offered; a finish or fail that was kept (answered Ok) gets no `Ready`, and the handler tries the finish again in it; `RequestStreamCall::ready()` for the caller of a request stream or both streams (true once after a refused `send` or `end`, then cleared); the `Ev::CanSend` of the event handler is still there for all senders | by suspension: `send` and the flow collect wait in the queue of the Link (Sends.kt) until there is room; no step and no callback is needed | by waiting: `Publish` and `Send` wait for a slot or for credit until `ctx` ends | by waiting: `send` waits for credit and a slot; an acknowledged `publish` waits for the peer |
| A served handler learns why its call ended | the `ended` step of a stream gets `status`: CANCELLED, DEADLINE_EXCEEDED or UNAVAILABLE (the session was lost) | `Step::Ended` with `in.status`: `Rpc::Cancelled`, `Rpc::DeadlineExceeded` or `Rpc::Unavailable` (12.6) | MISSING for cancel and deadline: the coroutine of the handler is cancelled for CALL_CANCELLED and CALL_EXPIRED alike (`Served.cancel`, Served.kt), so the handler cannot tell them apart; the end of the session cancels it with its own message | `context.Cause(ctx)`: `context.Canceled`, `context.DeadlineExceeded`, `link.ErrUnavailable` or `link.ErrClosed` (tests/e2e/go checks the first two) | a stream: `ended()` of the `Sender` and the `Receiver` resolves with `LinkError::Status` CANCELLED, DEADLINE_EXCEEDED or UNAVAILABLE (tests/e2e/rust checks the first, through the error of `send`); MISSING for a unary handler: its task is not stopped when the caller cancels or the deadline passes, and it is told nothing (tests/e2e/rust, the check cancel) |
| Failing with OK is refused | `PREFIX_fail_METHOD(cx, 0, now_ms)` sends nothing and returns `TPP_LINK_E_INVALID_ARGUMENT` | `StreamReply::fail(Rpc::Ok)` and `Reply::fail(Rpc::Ok)` send nothing and return `Status::InvalidArgument`; the call stays open | `CallFailed(LinkStatus.OK)` cannot be built: its constructor requires a status other than OK (`IllegalArgumentException`, LinkException.kt), so a handler that tries is answered INTERNAL (Served.kt) and never OK | a `*StatusError` with code OK returned by a handler is INTERNAL (`link.Handler`), never OK | an `Err(Status::OK)` of a handler is INTERNAL, never OK (route.rs of runtime-rs), as is a panic |

Two rules about WouldBlock that tests found (2026-12-27). Both are the specification at work (spec.md 6.7 and 7.4), not a defect of a layer, and the programs of 12.11 follow them.

1. A caller that issues more calls in one turn than it has transmit slots (`tx_slots` of the Limits, `Config` of the C core), or a second call on a channel whose position the first call holds, gets `WouldBlock` (C++), `TPP_LINK_E_WOULD_BLOCK` (C) for the rest. Nothing was sent and nothing was lost: the call is asked again at the next turn. The host programs of 12.11 issue each of their three calls on its own and ask again for one that answered `WouldBlock`, and treat any other refusal as final (the host of C++ in tests/service/host_program.hpp does so with its `Ask`). A Kotlin call suspends instead (`WouldBlock` does not exist there).
2. Two calls in opposite directions on one channel in the same turn: each side's REQUEST holds the position of the channel (spec.md 6.7, one acknowledged message in flight on a channel) from the moment it is queued until its final ACK (spec.md 7.4: the REQUEST holds it until its final ACK, not until its REPLY). The core therefore refuses a reply that a handler gives while its own side's REQUEST is in flight: `WouldBlock` (C: `TPP_LINK_E_WOULD_BLOCK`). A handler that answered that with `Busy` (C: `TPP_LINK_E_BUSY`) made the caller send the REQUEST again after 100 ms (spec.md 6.6); when both sides did so, each resend met the other side's in its slot again, and the two calls repeated in step until both deadlines passed and both ended with `DeadlineExceeded`. The layers now keep such a reply themselves (2026-12-27), and the handler does not have to:
- Kotlin: the runtime queues a send that the core refuses and retries it at the next CAN_SEND, in order for each channel (runtime-kotlin link/src/main/kotlin/dev/tpp/link, Sends.kt); a Kotlin handler never sees `WouldBlock`. A send that waits for stream credit holds only the later sends of its own call, never a send of another call of the channel (spec.md 7.7, "Queued sends and credit"); every layer that keeps a refused send has the same rule.
- C++: the Link keeps the reply in one of its `Limits::parked` entries (1 by default, cut to `max_calls`, 0 turns it off; each is 12 bytes plus the largest reply that can be refused, `min(scratch, max_message)` rounded up to 4) and sends it at the next `Ev::CanSend`, oldest first. `Reply::ok` (and `finish` and `fail` of a `StreamReply`) returns `Ok` when the reply went out or was kept, and `WouldBlock` only when no entry is free. For a `finish` or `fail` that signal is followed by one more: the call is marked, and the handler of the stream is run with `Step::Ready` at the next `Ev::CanSend` (after the kept replies were offered, so an entry may be free by then), from which it must try the finish again; a finish that was kept gets no `Ready`, and `Reply::ok` of a unary call gets none either (runtime-cpp commit 260f40b, link/tests/cpp/stream_finish_ready_test.cc). A call that ends first (cancel, deadline, loss of the session) drops its kept reply, which is never sent. The files are runtime-cpp link/include/tpp/link/cpp/parked.hpp and limits.hpp, the section "Generated services (C++)" of its README and the tests link/tests/cpp/park_test.cc and park_end_test.cc.
- C: built (2026-12-27), in the generator (12.7, "Kept replies"): the encoded reply waits in a slot of the service, `PREFIX_reply_METHOD` returns `TPP_LINK_OK` when it was kept, and `PREFIX_poll` sends it after `TPP_LINK_EV_CAN_SEND`, oldest first, and reports progress only for a reply that the core accepted.

What stays the application's part: when every entry is taken (C++: all `parked` entries; C: no slot is free; also `parked = 0`), the reply function returns `WouldBlock` (C: `TPP_LINK_E_WOULD_BLOCK`) and nothing was kept. For a unary reply the handler then keeps the reply itself (C++ `Reply` has a copy that can be answered later; C: the `call_ctx`) and asks again at the next turn, or, for the end of a served stream, finishes again in `Step::Ready` (C++, below). In C a served stream's `finish_` and `fail_` are always kept: the call has its own slot, which holds the end of the call, so they never answer `TPP_LINK_E_WOULD_BLOCK` for lack of room and need no second try. In C++ the end of a stream waits in one of the `Limits::parked` entries; when none is free `finish()` or `fail()` answers `WouldBlock`, nothing is kept, and the handler is run with `Step::Ready` at the next `Ev::CanSend` (after the kept replies were offered) and must try again there; the signal is not a promise, so the second try can answer `WouldBlock` too, and `Ready` follows the next `CanSend`. A handler that does not ask again in `Ready` leaves the call open until its deadline (runtime-cpp commit 260f40b gave the signal; before it, a finish that found no entry free told the handler nothing). A unary handler may also answer `Busy` before it did any work, which brings back the repeating resends above when both sides do it on one schedule. The other ways out are to give the two directions of a method two channels, to give the link more entries (`Limits::parked`, `PREFIX_SLOTS`), or to accept that two calls issued at the very same turn may take one resend more. Two calls one turn apart do not collide. The tests that pin the rule are runtime-cpp link/tests/calls/twoway_test.cc (the C core alone: the reply refused while the own REQUEST is queued, Busy repeating in step until the deadlines, a reply that the handler kept and answered at the next turn, and a call one turn apart or on another channel not refused) and link/tests/cpp/twoway_test.cc (the same with the typed API, over a wire that records every unit; with the kept reply of the layer both calls end Ok in one turn with no Busy on the wire). The example of 12.11 has no such case: the device calls nothing and the host only calls, so no handler answers while a REQUEST of its own side is in flight.

### 12.9 Credit and consume, in one place
| Language | Who consumes | Who grants |
| --- | --- | --- |
| Kotlin | the runtime layer: collecting an item consumes it | the core, from consume |
| C++ | the runtime layer: Ok from the handler, or `keep()` and a later `consume` | the core |
| C | the generated code: the poll of each service, run by `tpp_link_hub_poll`, calls `tpp_link_consume` for the items that handlers took | the core |

In no language does generated code build a GRANT or set a limit. A stream_window of 0 on either side makes a streaming call fail before the REQUEST (12.8).

Kept replies (a reply that the core refuses with WOULD_BLOCK; 12.8, rule 2):

| Language | Who keeps it | When it is sent | Room |
| --- | --- | --- | --- |
| Kotlin | the runtime layer: the send waits in its queue (Sends.kt) | at the next CAN_SEND, in order for each channel | the queue |
| C++ | the Link (`Limits::parked`, parked.hpp) | at the next `Ev::CanSend`, oldest first | 1 entry by default (2 in the starter); 12 bytes plus `min(scratch, max_message)` rounded up to 4 each |
| C | the generated service, in a slot (built, 2026-12-27; a slot is 80 bytes, 8 by default) | `PREFIX_poll` after `TPP_LINK_EV_CAN_SEND`, oldest first; progress is reported only for a reply the core accepted | one of the `PREFIX_SLOTS`, `PREFIX_REPLY_MAX_SIZE` bytes |

The core keeps nothing: it answers WOULD_BLOCK. When there is no room left, the C and C++ reply functions of a unary call return WOULD_BLOCK and the handler keeps the reply itself. The end of a served stream differs: in C `finish_` and `fail_` are always kept in the call's own slot, and in C++ a `finish()` or `fail()` that finds no `parked` entry free answers `WouldBlock` and the handler is run with `Step::Ready` at the next `Ev::CanSend`, from which it tries the finish again (a finish that was kept gets no `Ready`).

A send that finds no credit, no transmit slot or the channel's position taken is `WouldBlock` in C and C++, and a suspension in Kotlin. C and C++ also tell the sender when to try again: in C the `ready` step or callback, run once by `PREFIX_poll` after the CAN_SEND that follows the refusal (12.7, "Time, deadline, cancel, ready and fail"); in C++ `Step::Ready` for the handler of a served stream (after a refused `send`, `finish` or `fail`) and `RequestStreamCall::ready()` for a caller (12.6), so no program has to poll for credit; the two rules of 12.8 say when a program meets it with calls and with replies.

Why the C loop steps again after poll. `tpp_link_consume` does not send anything: it queues the GRANT, and only the next `tpp_link_conn_step` hands it to the transport. The time `next_ms` that the last step returned was computed before `tpp_link_hub_poll` ran, and it does not know about the new GRANT. A loop that does step, poll, wait then sleeps until its timer, the peer sends nothing more because it has no credit, and a reply stream stalls until its deadline. So `tpp_link_hub_poll` returns non-zero when any service consumed or retried something, and the documented loop runs the step again while it does (`do { step } while (tpp_link_hub_poll(...) != 0)`, the function `turn` of 12.11) and waits with the `next_ms` of the last step. The poll that finds nothing to do returns 0, so the loop ends after at most one extra step in the common case. C++ has no such loop: its runtime layer consumes inside `receive` (flush_consumes of base_core.hpp) and the same `pump` sends afterwards (12.6).

### 12.10 What does not change
| Kept | How |
| --- | --- |
| Wire bytes | the service layer calls the typed layer, which makes the messages of spec.md 7.7 |
| Ids, names, the names digest, the schema digest | every existing entry keeps its hash and digest (12.3, rule 1); only a new streaming entry has a kind word of its own, and the schema digest changes only by the messages that a new method adds |
| link.lock | the format of 4.1 and the rules of 4.2; a service without a streaming method gets a lock byte equal to today's, with or without the parameter api; a run with one service gives the ids, the digests and the link.lock of a run without the service API, byte for byte (12.13.1) |
| The flat names | `api=flat` (2.3) writes all of 7.2, 7.3 and 7.4 as they are, byte for byte, and the service API is built on that layer. C++: the Topic and Method values stay public for code by hand. Kotlin: the object, its constants and the codecs class stay. C: the macros of ids and sizes, the codecs struct and its macros, `call_ctx` and `reply_*` stay in the service output; the two typed wrappers and the handlers struct are not written there, and the per-link numbers move to the table unit (12.7, 12.13.2). Reason: C has no overloading, and the required names are the flat ones |
| What a service does not need to know | the clock, the transport, the nonce: the service takes them from the link it borrows |

### 12.11 Complete examples
One application with two services on one link: Thermometer (the starter, 12.2) and Device (below). The three languages, the device side and the host side of each. The files that two sides share are shown once. Both services are generated in one run, with one link.yaml and one link.lock, so the link has one table and one table unit (12.13.2); in these examples link.yaml has `table: {name: acme}`. The shared payload files of C and C++ hold a small hand-written codec for the messages of the example, written against the codec interface of 13.1, which needs nothing from nanopb; the nanopb adapter (13.3, built) is optional, and the starter of 12.14 uses it. The addresses and the ports are those of api.md 1.1 to 1.3.

What has run (2026-12-27). The programs are compiled and run by tests, and where the text below differs from a test, the difference is a line that a test cannot have (the wire, the clock, the logging) or a correction that the test made:
- C++: the two programs are runtime-cpp link/tests/service (device_program.hpp, host_program.hpp, payload.hpp), run over a wire in memory (memory::Connect) and a clock that the test moves, with the generated headers of the plugin's case cpp_acme (the three files of link/tests/service/acme are copies of its golden files, and plugin/tests/cpp_service.rs builds and runs the programs with the headers the plugin writes). The text below connects with udp::Connect, which no test of the example runs. The payload.hpp of the test is the one below with the doc comments that the repository's lint asks for and two changes: millis casts before it multiplies, and the codec of each message is a base class (`WireCodec<T>`) in place of the macro.
- Kotlin: link/tests/services of runtime-kotlin runs DeviceProgram.kt and HostProgram.kt against each other over a memory pair (Memory.connect, virtual time), with the generated files of the case kotlin_acme. The messages and the protobuf wire codec of that test are Kotlin classes written by hand (that test has no protobuf library), so the shared Codecs.kt below, which uses protobuf-java classes with a parser-only `protoCodec`, has not been compiled; the adapter of 13.3 exists (runtime-kotlin link/adapters/protobuf) with the longer `protoCodec(defaultInstance, maxSize)`.
- C: plugin/tests/e2e/service (device.c, host.c, main.c) runs the same two programs over a wire in memory (tpp_link_tick and a memory wire in place of tpp_link_conn_step and UDP), with the generated files of the case two_services_one_package (there both services are in one package, so their files are in acme/thermo/v1/, and the host has other prefixes so that both link into one process); tests/service_e2e.rs builds and runs it. payload.h of that test is the one below with `static inline` functions. The lines of the text below that connect with tpp_link_udp_connect have not been compiled, and `board_halt` is the board's own function.
The two payload files were also compiled with clang (`-std=c11 -Wall -Wextra -pedantic` and `-std=c++20 -Wall -Wextra`) against the headers of runtime-cpp and round-tripped on 2026-12-27; the largest message (PublishReadingRequest) encodes to 30 bytes, as 12.2 says.

The second service, in acme/device/v1/device.proto. It passes `kiln -D warnings` with no rule turned off (checked with kiln 0.3.0, the version on this machine, on 2026-12-27). Its method is ReportUptime and not GetUptime: a method that starts with Get is the standard method of AIP-131, which needs a resource as its reply (Uptime), a name field and an HTTP GET (the lint refused GetUptime with six errors), and the plain synonym Read is refused too (`core::0131::synonyms`). A custom verb such as Report is the right shape:

```proto
syntax = "proto3";

package acme.device.v1;

import "google/api/annotations.proto";
import "google/api/field_behavior.proto";
import "google/protobuf/duration.proto";

option java_multiple_files = true;
option java_outer_classname = "DeviceProto";
option java_package = "com.acme.device.v1";

// General facts of a device.
service Device {
  // Reports the time since the device started.
  rpc ReportUptime(ReportUptimeRequest) returns (ReportUptimeResponse) {
    option (google.api.http) = {
      post: "/v1/device:reportUptime"
      body: "*"
    };
    option idempotency_level = NO_SIDE_EFFECTS;
  }
}

// The request for the uptime.
message ReportUptimeRequest {}

// The uptime of the device.
message ReportUptimeResponse {
  // Time since the device started.
  google.protobuf.Duration uptime = 1 [(google.api.field_behavior) = OUTPUT_ONLY];
}
```

ReportUptime is a call, host to device, channel 2, deadline 5000 ms: the defaults of 2.4, so link.yaml needs no rule for it. The link.yaml of the run is the one of 12.2 plus `table: {name: acme}` (`c_prefix: thermo_link` for Thermometer is in it already; the default of Device is `device_link`). The lock of 12.2 gets one appended entry, because the new service is added to an existing lock (a first run over both services would sort the four names and give ids 32 to 35 in that order, ReportUptime first, 12.13.1). The hash and the digest are computed as in section 5 with the creation text `35|call|acme.device.v1.Device.ReportUptime|acme.device.v1.ReportUptimeRequest|acme.device.v1.ReportUptimeResponse`. These numbers were computed by hand from 5.3, and the golden lock of plugin/tests/cases/cpp_acme has the same entry:

```yaml
  - id: 35
    kind: call
    name: acme.device.v1.Device.ReportUptime
    input: acme.device.v1.ReportUptimeRequest
    output: acme.device.v1.ReportUptimeResponse
    hash: 8e506437
    digest: 350af7e9
```

The numbers of the table unit (computed by hand from 5.3 and 5.4, and equal to those of the golden files of plugin/tests/cases/cpp_acme): n = 4, d(4) = 0xe9f70a35 (bytes 350af7e9), the schema digest 0x8addc968 (bytes 68c9dd8a, from the canonical text of 5.4 with the added messages ReportUptimeRequest and ReportUptimeResponse), channels needed 4, the largest payload 30 bytes (PublishReadingRequest and ReplayReadingsResponse). ReportUptimeRequest is at most 0 bytes and ReportUptimeResponse at most 24. This lock has no removed entry, so `kRetired` is empty and counts no handler; a lock with a removed entry lists its id there (as `kRetired{34}` of 7.3) and the table unit counts one handler more for it. The run, for the device side (the host side says `role=host`):

```text
kiln --emit=link=out -C link.target=c+cpp+kotlin -C link.api=service -C link.role=device -C link.config=link.yaml -C link.lock=link.lock proto
```

| Target | Files of the run (the first is the table unit; the flat files, written beside the service files, are left out) |
| --- | --- |
| c | acme.table.h, acme.table.c, acme/thermo/v1/Thermometer.service.h and .c, acme/device/v1/Device.service.h and .c |
| cpp | acme.table.hpp, acme/thermo/v1/Thermometer.service.hpp, acme/device/v1/Device.service.hpp |
| kotlin | acme/AcmeTable.kt, acme/thermo/v1/link/ThermometerLink.kt, acme/device/v1/link/DeviceLink.kt |

Kotlin, shared (`Codecs.kt`):

```kotlin
import acme.device.v1.ReportUptimeRequest
import acme.device.v1.ReportUptimeResponse
import acme.device.v1.link.DeviceLinkCodecs
import acme.thermo.v1.ConfigureReportingRequest
import acme.thermo.v1.ConfigureReportingResponse
import acme.thermo.v1.PublishReadingRequest
import acme.thermo.v1.ReplayReadingsRequest
import acme.thermo.v1.ReplayReadingsResponse
import acme.thermo.v1.link.ThermometerLinkCodecs
import com.google.protobuf.Duration
import com.google.protobuf.MessageLite
import com.google.protobuf.Parser
import dev.tpp.link.Codec

// A Codec of a protobuf-java message class, written once (the adapter of 13.3 holds this, with a bound: protoCodec(defaultInstance, maxSize)). A parse failure is an exception of the codec,
// which Link takes as a decode failure (DecodeFailed, api.md 5.2).
fun <T : MessageLite> protoCodec(parser: Parser<T>): Codec<T> = object : Codec<T> {
    override fun encode(value: T): ByteArray = value.toByteArray()
    override fun decode(bytes: ByteArray): T = parser.parseFrom(bytes)
}

val thermoCodecs = ThermometerLinkCodecs(     // the payload codecs: protobuf-java classes
    protoCodec(PublishReadingRequest.parser()),    // no codec for PublishReadingResponse: a topic has no reply on the wire
    protoCodec(ConfigureReportingRequest.parser()),
    protoCodec(ConfigureReportingResponse.parser()),
    protoCodec(ReplayReadingsRequest.parser()),
    protoCodec(ReplayReadingsResponse.parser()),
)
val deviceCodecs = DeviceLinkCodecs(
    protoCodec(ReportUptimeRequest.parser()),
    protoCodec(ReportUptimeResponse.parser()),
)

fun durationOf(ms: Long): Duration = Duration.newBuilder().setSeconds(ms / 1000).setNanos((ms % 1000 * 1_000_000).toInt()).build()
fun Duration.toMillis(): Long = seconds * 1000 + nanos / 1_000_000
```

Kotlin, device (generated with role=device):

```kotlin
import acme.AcmeTable
import acme.device.v1.ReportUptimeResponse
import acme.device.v1.link.DeviceLink
import acme.thermo.v1.ConfigureReportingResponse
import acme.thermo.v1.PublishReadingRequest
import acme.thermo.v1.Reading
import acme.thermo.v1.ReplayReadingsResponse
import acme.thermo.v1.link.ThermometerLink
import dev.tpp.link.LinkState
import dev.tpp.link.core.LinkConfig
import dev.tpp.link.udp.Udp
import dev.tpp.link.udp.UdpOptions
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import java.net.InetSocketAddress

fun main(): Unit = runBlocking {
    val link = Udp.connect("192.0.2.9:4001", AcmeTable.config(LinkConfig(maxPacket = 244)), this,
                           UdpOptions(local = InetSocketAddress(4000)))     // owns the socket; the numbers of the whole table
    val thermometer = ThermometerLink.use(link, thermoCodecs)                // borrows the link; refuses a link of another table
    val device = DeviceLink.use(link, deviceCodecs)                          // a second service on the same link
    val started = System.currentTimeMillis()
    var intervalMs = 2000L
    val stored = ArrayDeque<Reading>()
    val events = launch { link.events.collect { println("event " + it) } }   // the application's events: a flow, with any number of collectors
    thermometer.configureReporting.serve { request ->                        // UnaryCallee
        intervalMs = request.interval.toMillis()
        ConfigureReportingResponse.newBuilder().setInterval(request.interval).build()
    }
    thermometer.replayReadings.serve { request ->                            // ServerStreamCallee: the flow is the reply stream
        flow { stored.takeLast(request.count).forEach { emit(ReplayReadingsResponse.newBuilder().setReading(it).build()) } }   // each emit waits while the host has no room
    }
    device.reportUptime.serve {                                              // UnaryCallee of the second service
        ReportUptimeResponse.newBuilder().setUptime(durationOf(System.currentTimeMillis() - started)).build()
    }
    try {
        link.state.first { it is LinkState.Open }                            // a publish before the link is open is rejected with NotOpen
        while (isActive) {
            val reading = Reading.newBuilder().setCentiCelsius(2150).setUptime(durationOf(System.currentTimeMillis() - started)).build()
            stored.addLast(reading)
            thermometer.publishReading(PublishReadingRequest.newBuilder().setReading(reading).build())   // TopicPublisher: invoke publishes
            delay(intervalMs)
        }
    } finally {
        events.cancel()
        withContext(NonCancellable) { link.close() }                         // the caller of connect closes the link, not a service; close suspends, so it runs even when this scope is cancelled
    }
}
```

Kotlin, host (role=host):

```kotlin
import acme.AcmeTable
import acme.device.v1.ReportUptimeRequest
import acme.device.v1.link.DeviceLink
import acme.thermo.v1.ConfigureReportingRequest
import acme.thermo.v1.ReplayReadingsRequest
import acme.thermo.v1.link.ThermometerLink
import dev.tpp.link.CallFailed
import dev.tpp.link.LinkException
import dev.tpp.link.LinkState
import dev.tpp.link.core.LinkConfig
import dev.tpp.link.udp.Udp
import dev.tpp.link.udp.UdpOptions
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withContext
import java.net.InetSocketAddress

fun main(): Unit = runBlocking {
    val link = Udp.connect("192.0.2.7:4000", AcmeTable.config(LinkConfig(maxPacket = 244)), this,
                           UdpOptions(local = InetSocketAddress(4001)))
    val thermometer = ThermometerLink.use(link, thermoCodecs)
    val device = DeviceLink.use(link, deviceCodecs)
    val events = launch { link.events.collect { println("event " + it) } }
    try {
        link.state.first { it is LinkState.Open }
        val readings = thermometer.publishReading.subscribe()                // TopicSubscriber: a Flow
        val watcher = launch { readings.collect { println(it.reading.centiCelsius) } }
        val echoed = thermometer.configureReporting(ConfigureReportingRequest.newBuilder().setInterval(durationOf(1000)).build())   // UnaryCaller
        println("interval " + echoed.interval.toMillis() + " ms")
        println("uptime " + device.reportUptime(ReportUptimeRequest.getDefaultInstance()).uptime.toMillis() + " ms")   // UnaryCaller of the second service
        thermometer.replayReadings(ReplayReadingsRequest.newBuilder().setCount(5).build())      // ServerStreamCaller: a Flow
            .collect { println("old " + it.reading.centiCelsius) }                              // collecting consumes the item
        watcher.cancel()
    } catch (e: CallFailed) {
        println("failed with status " + e.status)        // the final status of 12.8
    } catch (e: LinkException) {
        println("rejected: " + e)                        // a local rejection or a decode failure
    } finally {
        events.cancel()
        withContext(NonCancellable) { link.close() }
    }
}
```
C++, shared (`payload.hpp`): the messages in their namespaces, which the generated headers include through the derived names of 7.3 (`acme/thermo/v1/thermo.pb.h` and `acme/device/v1/device.pb.h`: two files of one line, `#include "payload.hpp"`), and their codecs, by hand, as `CodecFor<T>` specialisations of 13.1. There is no codec for PublishReadingResponse: a topic has no reply on the wire, and its type is not named in the generated code. The wire code is the little that these messages need: varint fields and one level of nested message of at most 127 bytes (the length is one byte); a message field is always written, which proto3 allows.

```cpp
#pragma once
// payload.hpp: the messages of the example and their protobuf codecs, by hand. The interface is CodecFor<T> of 13.1; no nanopb.
#include <cstddef>
#include <cstdint>
#include <span>
#include <tpp/link.hpp>

namespace google::protobuf {
struct Duration { std::int64_t seconds = 0; std::int32_t nanos = 0; };
}
namespace acme::thermo::v1 {
struct Reading { std::int32_t centi_celsius = 0; google::protobuf::Duration uptime; };
struct PublishReadingRequest { Reading reading; };
struct ConfigureReportingRequest { google::protobuf::Duration interval; };
struct ConfigureReportingResponse { google::protobuf::Duration interval; };
struct ReplayReadingsRequest { std::int32_t count = 0; };
struct ReplayReadingsResponse { Reading reading; };
}  // namespace acme::thermo::v1
namespace acme::device::v1 {
struct ReportUptimeRequest {};
struct ReportUptimeResponse { google::protobuf::Duration uptime; };
}  // namespace acme::device::v1

inline std::uint64_t millis(const google::protobuf::Duration& d) { return std::uint64_t(d.seconds) * 1000u + std::uint32_t(d.nanos) / 1000000u; }
inline google::protobuf::Duration from_ms(std::uint64_t ms) { return {.seconds = std::int64_t(ms / 1000), .nanos = std::int32_t(ms % 1000 * 1000000)}; }

namespace wire {  // the protobuf wire format, the little this example needs; a nested message is at most 127 bytes
using namespace acme::thermo::v1;
using namespace acme::device::v1;
using google::protobuf::Duration;
struct Out {
  std::span<std::byte> b; std::size_t n = 0; bool ok = true;
  void put(unsigned v) { if (n < b.size()) b[n++] = std::byte(v); else ok = false; }
  void varint(std::uint64_t v) { for (; v >= 0x80; v >>= 7) put(unsigned(v | 0x80)); put(unsigned(v)); }
  void field(unsigned num, std::uint64_t v) { put(num << 3); varint(v); }
  template <class M> void message(unsigned num, const M& m) {
    put(num << 3 | 2); const std::size_t at = n; put(0); enc(*this, m); if (ok) b[at] = std::byte(n - at - 1);
  }
};
struct In {
  std::span<const std::byte> b; bool ok = true;
  std::uint64_t varint() {
    for (std::uint64_t v = 0, s = 0; !b.empty() && s < 70; s += 7) {
      const unsigned c = unsigned(b[0]); b = b.subspan(1); v |= std::uint64_t(c & 0x7f) << s;
      if (!(c & 0x80)) return v;
    }
    ok = false; return 0;
  }
  unsigned next(unsigned& type) { if (b.empty() || !ok) return 0; const auto k = varint(); type = unsigned(k & 7); return unsigned(k >> 3); }
  std::span<const std::byte> bytes() { const auto n = varint(); if (n > b.size()) { ok = false; return {}; } auto r = b.first(n); b = b.subspan(n); return r; }
  template <class M> void message(M& m) { In in{bytes()}; dec(in, m); ok = ok && in.ok; }
  void skip(unsigned type) { if (type == 0) varint(); else if (type == 2) bytes(); else ok = false; }
};
inline std::uint64_t zig(std::int32_t v) { return std::uint32_t(v) << 1 ^ std::uint32_t(v >> 31); }
inline std::int32_t unzig(std::uint64_t v) { return std::int32_t(v >> 1) ^ -std::int32_t(v & 1); }
inline void enc(Out& o, const Duration& d) { o.field(1, std::uint64_t(d.seconds)); o.field(2, std::uint64_t(std::int64_t(d.nanos))); }
inline void enc(Out& o, const Reading& m) { o.field(1, zig(m.centi_celsius)); o.message(2, m.uptime); }
inline void enc(Out& o, const PublishReadingRequest& m) { o.message(1, m.reading); }
inline void enc(Out& o, const ConfigureReportingRequest& m) { o.message(1, m.interval); }
inline void enc(Out& o, const ConfigureReportingResponse& m) { o.message(1, m.interval); }
inline void enc(Out& o, const ReplayReadingsRequest& m) { o.field(1, std::uint64_t(std::int64_t(m.count))); }
inline void enc(Out& o, const ReplayReadingsResponse& m) { o.message(1, m.reading); }
inline void enc(Out&, const ReportUptimeRequest&) {}
inline void enc(Out& o, const ReportUptimeResponse& m) { o.message(1, m.uptime); }
inline void dec(In& i, Duration& d) {
  for (unsigned t, f; (f = i.next(t)) != 0;) {
    if (f == 1 && t == 0) d.seconds = std::int64_t(i.varint());
    else if (f == 2 && t == 0) d.nanos = std::int32_t(i.varint());
    else i.skip(t);
  }
}
inline void dec(In& i, Reading& m) {
  for (unsigned t, f; (f = i.next(t)) != 0;) {
    if (f == 1 && t == 0) m.centi_celsius = unzig(i.varint());
    else if (f == 2 && t == 2) i.message(m.uptime);
    else i.skip(t);
  }
}
inline void dec(In& i, PublishReadingRequest& m) { for (unsigned t, f; (f = i.next(t)) != 0;) { if (f == 1 && t == 2) i.message(m.reading); else i.skip(t); } }
inline void dec(In& i, ConfigureReportingRequest& m) { for (unsigned t, f; (f = i.next(t)) != 0;) { if (f == 1 && t == 2) i.message(m.interval); else i.skip(t); } }
inline void dec(In& i, ConfigureReportingResponse& m) { for (unsigned t, f; (f = i.next(t)) != 0;) { if (f == 1 && t == 2) i.message(m.interval); else i.skip(t); } }
inline void dec(In& i, ReplayReadingsRequest& m) { for (unsigned t, f; (f = i.next(t)) != 0;) { if (f == 1 && t == 0) m.count = std::int32_t(i.varint()); else i.skip(t); } }
inline void dec(In& i, ReplayReadingsResponse& m) { for (unsigned t, f; (f = i.next(t)) != 0;) { if (f == 1 && t == 2) i.message(m.reading); else i.skip(t); } }
inline void dec(In& i, ReportUptimeRequest&) { for (unsigned t; i.next(t) != 0;) i.skip(t); }
inline void dec(In& i, ReportUptimeResponse& m) { for (unsigned t, f; (f = i.next(t)) != 0;) { if (f == 1 && t == 2) i.message(m.uptime); else i.skip(t); } }
}  // namespace wire

// The codec of T from wire::enc and wire::dec: encode into the caller's buffer (BufferTooSmall when it is full), decode (InvalidArgument for bad bytes).
template <class T>
struct WireCodec {
  static tpp::link::Result<std::size_t> encode(const T& v, std::span<std::byte> out) {
    wire::Out o{out}; wire::enc(o, v);
    return o.ok ? tpp::link::Result<std::size_t>(o.n) : tpp::link::Result<std::size_t>(tpp::link::Status::BufferTooSmall);
  }
  static tpp::link::Result<T> decode(std::span<const std::byte> in) {
    wire::In i{in}; T v{}; wire::dec(i, v);
    return i.ok ? tpp::link::Result<T>(v) : tpp::link::Result<T>(tpp::link::Status::InvalidArgument);
  }
};
template <> struct tpp::link::CodecFor<acme::thermo::v1::PublishReadingRequest> : WireCodec<acme::thermo::v1::PublishReadingRequest> {};
template <> struct tpp::link::CodecFor<acme::thermo::v1::ConfigureReportingRequest> : WireCodec<acme::thermo::v1::ConfigureReportingRequest> {};
template <> struct tpp::link::CodecFor<acme::thermo::v1::ConfigureReportingResponse> : WireCodec<acme::thermo::v1::ConfigureReportingResponse> {};
template <> struct tpp::link::CodecFor<acme::thermo::v1::ReplayReadingsRequest> : WireCodec<acme::thermo::v1::ReplayReadingsRequest> {};
template <> struct tpp::link::CodecFor<acme::thermo::v1::ReplayReadingsResponse> : WireCodec<acme::thermo::v1::ReplayReadingsResponse> {};
template <> struct tpp::link::CodecFor<acme::device::v1::ReportUptimeRequest> : WireCodec<acme::device::v1::ReportUptimeRequest> {};
template <> struct tpp::link::CodecFor<acme::device::v1::ReportUptimeResponse> : WireCodec<acme::device::v1::ReportUptimeResponse> {};
```

C++, device (generated with role=device, so `kHandlersNeeded` is 2 for Thermometer (ConfigureReporting, ReplayReadings), 1 for Device (ReportUptime), and 3 in the table unit: the three, and no retired id):

```cpp
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include "acme.table.hpp"
#include "acme/device/v1/Device.service.hpp"
#include "acme/thermo/v1/Thermometer.service.hpp"
#include "link/drivers/udp/udp.hpp"
#include "link/platforms/os/os.h"
#include "payload.hpp"

namespace tl = acme::thermo::v1::link;
namespace dl = acme::device::v1::link;
using namespace tpp::link;
using acme::device::v1::ReportUptimeRequest;
using acme::device::v1::ReportUptimeResponse;
using acme::thermo::v1::ConfigureReportingRequest;
using acme::thermo::v1::ConfigureReportingResponse;
using acme::thermo::v1::PublishReadingRequest;
using acme::thermo::v1::Reading;
using acme::thermo::v1::ReplayReadingsRequest;
using acme::thermo::v1::ReplayReadingsResponse;

constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .channels = acme_table::kChannelsNeeded, .max_message = 256, .rx_slots = 1,
                         .tx_slots = 2, .max_calls = 3, .handlers = acme_table::kHandlersNeeded, .stream_window = 2};
static_assert(acme_table::Fits(kLimits));                       // channels, max_message, handlers (all services and the retired ids) and the window are enough
static constinit Storage<kLimits> storage;                      // all the memory: the link, its handlers, its calls

int main() {
    Config config{.names = acme_table::kNames, .schema_digest = acme_table::kSchemaDigest, .codecs = {Codec::Protobuf}};
    auto made = udp::Connect(storage, "192.0.2.9:4001", config, {.bind_port = 4000});     // owns the socket
    if (!made) return 1;
    Connection conn = made.value();
    auto thermometer = tl::Thermometer::Use(conn, tl::Thermometer::Codecs{});              // borrows the link; Use refuses a link of another table
    auto device = dl::Device::Use(conn, dl::Device::Codecs{});                             // a second service on the same link
    if (!thermometer.status() || !device.status()) return 2;                               // for example: the handler table is full
    conn->on_event([](const Event& e) { if (e.code == Ev::Lost) std::puts("session lost"); });   // the application's events: the services use none

    std::uint64_t interval_ms = 2000;
    thermometer.ConfigureReporting().Serve([&interval_ms](const ConfigureReportingRequest& req, Reply<ConfigureReportingResponse> reply) -> Status {
        if (!reply.ok(ConfigureReportingResponse{.interval = req.interval})) return Status::Busy;   // nothing done yet: the host sends it again
        interval_ms = millis(req.interval);
        return Status::Ok;
    });
    device.ReportUptime().Serve([](const ReportUptimeRequest&, Reply<ReportUptimeResponse> reply) -> Status {
        return reply.ok(ReportUptimeResponse{.uptime = from_ms(tpp_os_now_ms())}) ? Status::Ok : Status::Busy;
    });

    Reading store[16];                                           // the stored readings: no heap
    std::uint32_t stored = 0;
    struct Replay { StreamReply<ReplayReadingsResponse> out{nullptr, 0}; std::uint32_t at = 0, end = 0; bool active = false; } replay;
    thermometer.ReplayReadings().Serve([&replay, &stored](Incoming<ReplayReadingsRequest>& in, StreamReply<ReplayReadingsResponse> out) -> Status {
        if (in.step == Step::Start) {
            if (replay.active) return Status::Busy;              // one replay at a time: the host sends the REQUEST again
            const std::uint32_t n = std::min<std::uint32_t>(static_cast<std::uint32_t>(in.value->count), stored);
            replay = Replay{out, stored - n, stored, true};
        } else if (in.step == Step::Failed || in.step == Step::Ended) {
            replay.active = false;                                // Failed: a reply item failed for the host, the application decides. Ended: cancelled, expired or session lost
        }
        return Status::Ok;
    });

    std::uint64_t next_reading = 0;
    for (;;) {
        const std::uint64_t now = tpp_os_now_ms();
        if (now >= next_reading) {
            Reading r{.centi_celsius = 2150, .uptime = from_ms(now)};
            if (stored < 16) store[stored++] = r;
            next_reading = now + (thermometer.PublishReading().Send(PublishReadingRequest{.reading = r}, now) ? interval_ms : 50);   // an error (NOT_OPEN): retry soon
        }
        if (replay.active) {                                      // credit: a send says WouldBlock when the host has no room
            Status st = Status::Ok;
            if (replay.at < replay.end) { st = replay.out.send(ReplayReadingsResponse{.reading = store[replay.at]}); if (st) ++replay.at; }
            if (st && replay.at == replay.end) st = replay.out.finish();                    // the REPLY: status Ok, no payload
            if (st == Status::NotFound || (st && replay.at == replay.end)) replay.active = false;   // NotFound: the call ended without us; else: finished
        }
        conn.wait(std::min(conn.pump(now), next_reading));
    }
}
```

C++, host (role=host, `kHandlersNeeded` is 1 for Thermometer (PublishReading), 0 for Device, and 1 in the table unit):

```cpp
#include <cstdint>
#include <cstdio>
#include "acme.table.hpp"
#include "acme/device/v1/Device.service.hpp"
#include "acme/thermo/v1/Thermometer.service.hpp"
#include "link/drivers/udp/udp.hpp"
#include "link/platforms/os/os.h"
#include "payload.hpp"

namespace tl = acme::thermo::v1::link;
namespace dl = acme::device::v1::link;
using namespace tpp::link;
using acme::device::v1::ReportUptimeRequest;
using acme::device::v1::ReportUptimeResponse;
using acme::thermo::v1::ConfigureReportingRequest;
using acme::thermo::v1::ConfigureReportingResponse;
using acme::thermo::v1::PublishReadingRequest;
using acme::thermo::v1::ReplayReadingsRequest;
using acme::thermo::v1::ReplayReadingsResponse;

constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .channels = acme_table::kChannelsNeeded, .max_message = 256, .rx_slots = 1,
                         .tx_slots = 2, .max_calls = 3, .handlers = acme_table::kHandlersNeeded, .stream_window = 2};
static_assert(acme_table::Fits(kLimits));
static constinit Storage<kLimits> storage;

int main() {
    Config config{.names = acme_table::kNames, .schema_digest = acme_table::kSchemaDigest, .codecs = {Codec::Protobuf}};
    auto made = udp::Connect(storage, "192.0.2.7:4000", config, {.bind_port = 4001});
    if (!made) return 1;
    Connection conn = made.value();
    auto thermometer = tl::Thermometer::Use(conn, tl::Thermometer::Codecs{});
    auto device = dl::Device::Use(conn, dl::Device::Codecs{});
    if (!thermometer.status() || !device.status()) return 2;
    conn->on_event([](const Event& e) { if (e.code == Ev::Open) std::printf("open, %d names agreed\n", static_cast<int>(e.arg)); });
    thermometer.PublishReading().Subscribe([](const PublishReadingRequest& m) { std::printf("%d\n", static_cast<int>(m.reading.centi_celsius)); });

    tpp::link::Call configure, replay, uptime;   // a Call cancels its call when it is destroyed, without its callable: keep all three until done
    bool started[3] = {}, configure_done = false, replay_done = false, uptime_done = false;
    while (!(configure_done && replay_done && uptime_done)) {
        const std::uint64_t now = tpp_os_now_ms();
        if (conn->state() == State::Open) {
            // Each call on its own: with tx_slots = 2 the third call answers WouldBlock in this turn, and is asked again at the next one (12.8).
            // Any other refusal is final.
            if (!started[0]) {
                auto a = thermometer.ConfigureReporting().Call(ConfigureReportingRequest{.interval = from_ms(1000)},
                    [&configure_done](const Outcome<ConfigureReportingResponse>& o) {
                        std::printf("reporting: %s\n", o.ok() ? "configured" : "failed");
                        configure_done = true;
                    }, now);
                if (a) configure = std::move(a.value()), started[0] = true;
                else if (a.status() != Status::WouldBlock) return 3;
            }
            if (!started[1]) {
                auto b = thermometer.ReplayReadings().Call(ReplayReadingsRequest{.count = 5},
                    [](Incoming<ReplayReadingsResponse>& in) -> Status {                       // Ok: taken, and the layer consumes it
                        std::printf("old %d\n", static_cast<int>(in.value->reading.centi_celsius));
                        return Status::Ok;
                    },
                    [&replay_done](Rpc status) {
                        std::printf("replay ended: %d\n", static_cast<int>(status));
                        replay_done = true;
                    }, now);
                if (b) replay = std::move(b.value()), started[1] = true;
                else if (b.status() != Status::WouldBlock) return 3;
            }
            if (!started[2]) {
                auto c = device.ReportUptime().Call(ReportUptimeRequest{},                  // a call of the second service
                    [&uptime_done](const Outcome<ReportUptimeResponse>& o) {
                        std::printf("uptime: %llu ms\n", o.ok() ? static_cast<unsigned long long>(millis(o.value.uptime)) : 0ull);
                        uptime_done = true;
                    }, now);
                if (c) uptime = std::move(c.value()), started[2] = true;
                else if (c.status() != Status::WouldBlock) return 3;
            }
        }
        conn.wait(conn.pump(now));
    }
    conn.close();                                                           // the link was made by Connect: closing it is the application's
}
```
C, shared (`payload.h`): the messages as C structs and their codecs, by hand, in the shape of `tpp_link_codec` of 13.1: encode into a caller buffer, decode from bytes, no nanopb. The generated headers include it through the derived names of 7.3 (`acme/thermo/v1/thermo.pb.h` and `acme/device/v1/device.pb.h`: two files of one line, `#include "payload.h"`). A message is a table of fields (number, kind, size, offset), one table for each message, and one encode and one decode function for each message that a codec struct names; there is none for PublishReadingResponse, which a topic never sends. A nested message is at most 127 bytes (its length is one byte), and a message field is always written, which proto3 allows.

```c
/* payload.h: the messages of the example and their protobuf codecs, by hand. The interface is tpp_link_codec of 13.1; no nanopb. */
#ifndef PAYLOAD_H
#define PAYLOAD_H
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <tpp/link.h>

typedef struct google_protobuf_Duration { int64_t seconds; int32_t nanos; } google_protobuf_Duration;
typedef struct acme_thermo_v1_Reading { int32_t centi_celsius; google_protobuf_Duration uptime; } acme_thermo_v1_Reading;
typedef struct acme_thermo_v1_PublishReadingRequest { acme_thermo_v1_Reading reading; } acme_thermo_v1_PublishReadingRequest;
typedef struct acme_thermo_v1_ConfigureReportingRequest { google_protobuf_Duration interval; } acme_thermo_v1_ConfigureReportingRequest;
typedef struct acme_thermo_v1_ConfigureReportingResponse { google_protobuf_Duration interval; } acme_thermo_v1_ConfigureReportingResponse;
typedef struct acme_thermo_v1_ReplayReadingsRequest { int32_t count; } acme_thermo_v1_ReplayReadingsRequest;
typedef struct acme_thermo_v1_ReplayReadingsResponse { acme_thermo_v1_Reading reading; } acme_thermo_v1_ReplayReadingsResponse;
typedef struct acme_device_v1_ReportUptimeRequest { char dummy_field; } acme_device_v1_ReportUptimeRequest;
typedef struct acme_device_v1_ReportUptimeResponse { google_protobuf_Duration uptime; } acme_device_v1_ReportUptimeResponse;

static inline uint64_t millis(const google_protobuf_Duration *d) { return (uint64_t)d->seconds * 1000u + (uint64_t)d->nanos / 1000000u; }
static inline google_protobuf_Duration from_ms(uint64_t ms) { google_protobuf_Duration d = { (int64_t)(ms / 1000u), (int32_t)(ms % 1000u * 1000000u) }; return d; }

/* A message is a table of fields: number, kind (int32 or int64, sint32, nested message), size and offset in the struct. A nested message is at most 127 bytes. */
enum { PB_INT = 1, PB_SINT, PB_MSG };
typedef struct pb_desc pb_desc;
typedef struct pb_field { uint8_t num, kind, size; uint16_t off; const pb_desc *sub; } pb_field;
struct pb_desc { uint8_t n; const pb_field *f; };

static int32_t pb_enc(const pb_desc *d, const void *msg, uint8_t *o, uint32_t cap, uint32_t *len) {
    uint32_t n = 0;
    for (uint8_t i = 0; i < d->n; i++) {
        const pb_field *f = &d->f[i];
        const uint8_t *p = (const uint8_t *)msg + f->off;
        if (f->kind == PB_MSG) {
            uint32_t sub = 0;
            if (n + 2 > cap) return TPP_LINK_E_BUFFER_TOO_SMALL;
            o[n] = (uint8_t)(f->num << 3 | 2);
            if (pb_enc(f->sub, p, o + n + 2, cap - n - 2, &sub) != TPP_LINK_OK) return TPP_LINK_E_BUFFER_TOO_SMALL;
            o[n + 1] = (uint8_t)sub;
            n += 2 + sub;
        } else {
            uint64_t v;
            if (f->size == 8) { int64_t x; memcpy(&x, p, 8); v = (uint64_t)x; }
            else { int32_t x; memcpy(&x, p, 4); v = f->kind == PB_SINT ? ((uint32_t)x << 1 ^ (uint32_t)(x >> 31)) : (uint64_t)(int64_t)x; }
            if (n + 1 > cap) return TPP_LINK_E_BUFFER_TOO_SMALL;
            o[n++] = (uint8_t)(f->num << 3);
            do { if (n >= cap) return TPP_LINK_E_BUFFER_TOO_SMALL; o[n++] = (uint8_t)(v | (v >= 0x80 ? 0x80 : 0)); v >>= 7; } while (v != 0);
        }
    }
    *len = n;
    return TPP_LINK_OK;
}
static int32_t pb_dec(const pb_desc *d, const uint8_t *in, uint32_t len, void *msg) {
    uint32_t n = 0;
    while (n < len) {
        uint64_t k = 0, v = 0;
        for (int s = 0, more = 1; more; s += 7) { if (n >= len || s > 63) return TPP_LINK_E_INVALID_ARGUMENT; more = in[n] & 0x80; k |= (uint64_t)(in[n++] & 0x7f) << s; }
        const pb_field *f = NULL;
        for (uint8_t i = 0; i < d->n; i++) if (d->f[i].num == (k >> 3) && (d->f[i].kind == PB_MSG) == ((k & 7) == 2)) f = &d->f[i];
        for (int s = 0, more = 1; more && (k & 7) != 5 && (k & 7) != 1; s += 7) { if (n >= len || s > 63) return TPP_LINK_E_INVALID_ARGUMENT; more = in[n] & 0x80; v |= (uint64_t)(in[n++] & 0x7f) << s; }
        if ((k & 7) > 2) return TPP_LINK_E_INVALID_ARGUMENT;      /* fixed-size fields are not in this example */
        if (f == NULL) { if ((k & 7) == 2) { if (v > len - n) return TPP_LINK_E_INVALID_ARGUMENT; n += (uint32_t)v; } continue; }
        uint8_t *p = (uint8_t *)msg + f->off;
        if (f->kind == PB_MSG) {
            if (v > len - n || pb_dec(f->sub, in + n, (uint32_t)v, p) != TPP_LINK_OK) return TPP_LINK_E_INVALID_ARGUMENT;
            n += (uint32_t)v;
        } else if (f->size == 8) { int64_t x = (int64_t)v; memcpy(p, &x, 8); }
        else { int32_t x = f->kind == PB_SINT ? (int32_t)(v >> 1) ^ -(int32_t)(v & 1) : (int32_t)v; memcpy(p, &x, 4); }
    }
    return TPP_LINK_OK;
}
#define PB_FIELD(T, num, kind, size, name, sub) { num, kind, size, (uint16_t)offsetof(T, name), sub }
static const pb_field pb_duration_f[] = { PB_FIELD(google_protobuf_Duration, 1, PB_INT, 8, seconds, NULL), PB_FIELD(google_protobuf_Duration, 2, PB_INT, 4, nanos, NULL) };
static const pb_desc pb_duration = { 2, pb_duration_f };
static const pb_field pb_reading_f[] = { PB_FIELD(acme_thermo_v1_Reading, 1, PB_SINT, 4, centi_celsius, NULL), PB_FIELD(acme_thermo_v1_Reading, 2, PB_MSG, 0, uptime, &pb_duration) };
static const pb_desc pb_reading = { 2, pb_reading_f };
/* One descriptor, one encode and one decode function for each message that a codec struct names. */
#define PB_ONE(T, num, kind, size, name, sub) \
    static const pb_field T##_f[] = { PB_FIELD(T, num, kind, size, name, sub) }; static const pb_desc T##_d = { 1, T##_f }; \
    static int32_t T##_enc(const void *m, uint8_t *o, uint32_t cap, uint32_t *len) { return pb_enc(&T##_d, m, o, cap, len); } \
    static int32_t T##_dec(const uint8_t *in, uint32_t len, void *m) { return pb_dec(&T##_d, in, len, m); }
PB_ONE(acme_thermo_v1_PublishReadingRequest, 1, PB_MSG, 0, reading, &pb_reading)
PB_ONE(acme_thermo_v1_ConfigureReportingRequest, 1, PB_MSG, 0, interval, &pb_duration)
PB_ONE(acme_thermo_v1_ConfigureReportingResponse, 1, PB_MSG, 0, interval, &pb_duration)
PB_ONE(acme_thermo_v1_ReplayReadingsRequest, 1, PB_INT, 4, count, NULL)
PB_ONE(acme_thermo_v1_ReplayReadingsResponse, 1, PB_MSG, 0, reading, &pb_reading)
PB_ONE(acme_device_v1_ReportUptimeResponse, 1, PB_MSG, 0, uptime, &pb_duration)
static int32_t acme_device_v1_ReportUptimeRequest_enc(const void *m, uint8_t *o, uint32_t cap, uint32_t *len) { (void)m; (void)o; (void)cap; *len = 0; return TPP_LINK_OK; }
static int32_t acme_device_v1_ReportUptimeRequest_dec(const uint8_t *in, uint32_t len, void *m) { static const pb_desc none = { 0, NULL }; return pb_dec(&none, in, len, m); }
#endif
```

C, shared (`codecs.h`): the codec structs of the two services, made with the generated CODEC macros of 7.2 (they set `max_size` from the generated sizes) over the functions of `payload.h`:

```c
#include "acme.table.h"                    /* generated: the table unit */
#include "acme/device/v1/Device.link.h"    /* generated, api=service; it includes payload.h through device.pb.h */
#include "acme/thermo/v1/Thermometer.link.h"

static const thermo_link_codecs g_thermo_codecs = {
    .struct_size = sizeof(thermo_link_codecs),
    .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .publish_reading_request = THERMO_LINK_PUBLISH_READING_REQUEST_CODEC(acme_thermo_v1_PublishReadingRequest_enc, acme_thermo_v1_PublishReadingRequest_dec),
    .configure_reporting_request = THERMO_LINK_CONFIGURE_REPORTING_REQUEST_CODEC(acme_thermo_v1_ConfigureReportingRequest_enc, acme_thermo_v1_ConfigureReportingRequest_dec),
    .configure_reporting_response = THERMO_LINK_CONFIGURE_REPORTING_RESPONSE_CODEC(acme_thermo_v1_ConfigureReportingResponse_enc, acme_thermo_v1_ConfigureReportingResponse_dec),
    .replay_readings_request = THERMO_LINK_REPLAY_READINGS_REQUEST_CODEC(acme_thermo_v1_ReplayReadingsRequest_enc, acme_thermo_v1_ReplayReadingsRequest_dec),
    .replay_readings_response = THERMO_LINK_REPLAY_READINGS_RESPONSE_CODEC(acme_thermo_v1_ReplayReadingsResponse_enc, acme_thermo_v1_ReplayReadingsResponse_dec),
};
static const device_link_codecs g_device_codecs = {
    .struct_size = sizeof(device_link_codecs),
    .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .report_uptime_request = DEVICE_LINK_REPORT_UPTIME_REQUEST_CODEC(acme_device_v1_ReportUptimeRequest_enc, acme_device_v1_ReportUptimeRequest_dec),
    .report_uptime_response = DEVICE_LINK_REPORT_UPTIME_RESPONSE_CODEC(acme_device_v1_ReportUptimeResponse_enc, acme_device_v1_ReportUptimeResponse_dec),
};
```

C, device (role=device): two services, one hub, one link. The sequence is that of 12.7: the hook, attach for each service, fill, connect, use for each service, serve.

```c
#include "codecs.h"
#include "link/drivers/udp/connect.h"
#include "link/platforms/os/os.h"

static _Alignas(8) uint8_t g_mem[4096];
static tpp_link_conn g_conn;
static tpp_link_hub g_hub;                               /* caller storage, zero is the start state: no service, not frozen */
static thermo_link g_thermometer;                        /* the service objects: static, no heap; THERMO_LINK_SLOTS slots inside each */
static device_link g_device;
static uint64_t g_interval_ms = 2000;
static uint32_t g_lost;
static acme_thermo_v1_Reading g_store[16];
static uint32_t g_stored;
static struct { thermo_link_call_ctx cx; uint32_t at, end; int active; } g_replay;

/* The application's own events. The hub calls it last, after the services, once for every event (12.13.5). */
static void on_event(void *user, const tpp_link_event *e) {
    (void)user;
    if (e->code == TPP_LINK_EV_LOST) g_lost++;
}
static int32_t on_configure_reporting(void *user, const thermo_link_call_ctx *cx, const acme_thermo_v1_ConfigureReportingRequest *req, uint64_t now_ms) {
    acme_thermo_v1_ConfigureReportingResponse rep = { .interval = req->interval };
    (void)user;
    if (thermo_link_reply_configure_reporting(cx, 0, &rep, now_ms) != TPP_LINK_OK) return TPP_LINK_E_BUSY;   /* nothing done: sent again */
    g_interval_ms = millis(&req->interval);
    return TPP_LINK_OK;
}
static int32_t on_report_uptime(void *user, const device_link_call_ctx *cx, const acme_device_v1_ReportUptimeRequest *req, uint64_t now_ms) {
    acme_device_v1_ReportUptimeResponse rep = { .uptime = from_ms(now_ms) };
    (void)user; (void)req;
    return device_link_reply_report_uptime(cx, 0, &rep, now_ms) == TPP_LINK_OK ? TPP_LINK_OK : TPP_LINK_E_BUSY;
}
/* The items as far as the credit goes, then the end of the call. WOULD_BLOCK: the ready step goes on once the host has room; NOT_FOUND: the call ended without us. */
static void replay_pump(uint64_t now_ms) {
    int32_t rc = TPP_LINK_OK;
    while (g_replay.at < g_replay.end) {
        acme_thermo_v1_ReplayReadingsResponse item = { .reading = g_store[g_replay.at] };
        rc = thermo_link_send_replay_readings(&g_replay.cx, &item, now_ms);
        if (rc != TPP_LINK_OK) break;
        g_replay.at++;
    }
    if (rc == TPP_LINK_OK) rc = thermo_link_finish_replay_readings(&g_replay.cx, now_ms);
    if (rc != TPP_LINK_E_WOULD_BLOCK) g_replay.active = 0;
}
static int32_t on_replay_start(void *user, const thermo_link_call_ctx *cx, const acme_thermo_v1_ReplayReadingsRequest *req, uint64_t now_ms) {
    uint32_t n = (uint32_t)req->count < g_stored ? (uint32_t)req->count : g_stored;
    (void)user;
    if (g_replay.active) return TPP_LINK_E_BUSY;           /* one replay at a time: the host sends the REQUEST again */
    g_replay.cx = *cx;                                      /* a handler may copy the context (7.2) */
    g_replay.at = g_stored - n;
    g_replay.end = g_stored;
    g_replay.active = 1;
    replay_pump(now_ms);
    return TPP_LINK_OK;
}
static void on_replay_ready(void *user, const thermo_link_call_ctx *cx, uint64_t now_ms) {   /* once after each send that found no room, when the room is back */
    (void)user; (void)cx;
    if (g_replay.active) replay_pump(now_ms);
}
static void on_replay_failed(void *user, const thermo_link_call_ctx *cx, int32_t status, uint64_t now_ms) {
    (void)user; (void)cx; (void)status; (void)now_ms;
    g_replay.active = 0;                                    /* a reply item failed for the host: the application decides */
}
static void on_replay_ended(void *user, const thermo_link_call_ctx *cx, int32_t status, uint64_t now_ms) {
    (void)user; (void)cx; (void)status; (void)now_ms;
    g_replay.active = 0;                                    /* cancelled, expired or session lost: free the state, or every later request is BUSY */
}
static const thermo_link_replay_readings_steps g_replay_steps = { .start = on_replay_start, .failed = on_replay_failed, .ended = on_replay_ended, .ready = on_replay_ready };

/* One turn of the loop: step, then poll every service, and step again while a poll did something (its GRANTs and retries are sent by a step). 1 when the link ended. */
static int turn(uint64_t now, uint64_t *next_ms) {
    do {
        if (tpp_link_conn_step(&g_conn, now, next_ms) != TPP_LINK_OK) return 1;
    } while (tpp_link_hub_poll(&g_hub, now) != 0);
    return 0;
}

int main(void) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .max_packet = 244, .mtu = 244, .channels = ACME_TABLE_CHANNELS_NEEDED,
        .max_message = 256, .rx_slots = 1, .tx_slots = 2, .max_calls = 3, .stream_window = 2 };
    tpp_link_udp_options udp = { TPP_LINK_HEAD(tpp_link_udp_options), .bind_port = 4000 };
    uint64_t next_reading = 0, next_ms;
    if (tpp_link_hub_on_event(&g_hub, on_event, NULL) != TPP_LINK_OK) board_halt();   /* before fill: the hub is frozen after it */
    if (thermo_link_attach(&g_hub, &g_thermometer) != TPP_LINK_OK) board_halt();      /* in any order; a service of another table is refused */
    if (device_link_attach(&g_hub, &g_device) != TPP_LINK_OK) board_halt();
    if (tpp_link_hub_fill(&g_hub, &cfg) != TPP_LINK_OK) board_halt();                 /* the table's numbers, the codec list, the callbacks, cfg.user; the hub is frozen */
    if (tpp_link_udp_connect(&g_conn, "192.0.2.9:4001", &udp, &cfg, g_mem, sizeof g_mem) != TPP_LINK_OK) board_halt();
    if (thermo_link_use(&g_thermometer, tpp_link_conn_link(&g_conn), &g_thermo_codecs) != TPP_LINK_OK) board_halt();
    if (device_link_use(&g_device, tpp_link_conn_link(&g_conn), &g_device_codecs) != TPP_LINK_OK) board_halt();
    thermo_link_serve_configure_reporting(&g_thermometer, on_configure_reporting, NULL);
    thermo_link_serve_replay_readings(&g_thermometer, &g_replay_steps, NULL);
    device_link_serve_report_uptime(&g_device, on_report_uptime, NULL);
    for (;;) {
        uint64_t now = tpp_os_now_ms();
        if (now >= next_reading) {
            acme_thermo_v1_PublishReadingRequest pr = { .reading = { .centi_celsius = 2150, .uptime = from_ms(now) } };
            if (g_stored < 16) g_store[g_stored++] = pr.reading;
            next_reading = now + (thermo_link_publish_reading(&g_thermometer, &pr, now) == TPP_LINK_OK ? g_interval_ms : 50u);
        }
        if (turn(now, &next_ms)) break;                     /* step; the hub polls every service; step again while a poll did something */
        tpp_link_conn_wait(&g_conn, next_ms < next_reading ? next_ms : next_reading);
    }
    tpp_link_conn_close(&g_conn);                           /* the connect owned the socket; the services and the hub owned nothing */
    board_halt();
}
```

C, host (role=host):

```c
#include <stdio.h>
#include "codecs.h"
#include "link/drivers/udp/connect.h"
#include "link/platforms/os/os.h"

static _Alignas(8) uint8_t g_mem[4096];
static tpp_link_conn g_conn;
static tpp_link_hub g_hub;
static thermo_link g_thermometer;
static device_link g_device;

static void on_event(void *user, const tpp_link_event *e) {   /* the application's events: last, once for every event */
    (void)user;
    if (e->code == TPP_LINK_EV_OPEN) printf("open, %d names agreed\n", (int)e->arg);
}
static int32_t on_reading(void *user, const acme_thermo_v1_PublishReadingRequest *m, uint64_t now_ms) {
    (void)user; (void)now_ms;
    printf("%d\n", (int)m->reading.centi_celsius);
    return TPP_LINK_OK;
}
static void on_reporting(void *user, int32_t status, const acme_thermo_v1_ConfigureReportingResponse *rep, uint64_t now_ms) {
    (void)now_ms;
    printf("reporting: status %d, %llu ms\n", (int)status, rep != NULL ? (unsigned long long)millis(&rep->interval) : 0ull);   /* rep is NULL unless status is 0 */
    *(int *)user = 1;
}
static void on_uptime(void *user, int32_t status, const acme_device_v1_ReportUptimeResponse *rep, uint64_t now_ms) {
    (void)now_ms;
    printf("uptime: status %d, %llu ms\n", (int)status, rep != NULL ? (unsigned long long)millis(&rep->uptime) : 0ull);
    *(int *)user = 1;
}
static int32_t on_old(void *user, uint32_t call_id, const acme_thermo_v1_ReplayReadingsResponse *item, uint64_t now_ms) {
    (void)user; (void)call_id; (void)now_ms;
    printf("old %d\n", (int)item->reading.centi_celsius);
    return TPP_LINK_OK;                                     /* taken: the poll of the service consumes it and the credit flows back */
}
static void on_replay_done(void *user, int32_t status, uint64_t now_ms) {
    (void)now_ms;
    printf("replay ended: status %d\n", (int)status);
    *(int *)user = 1;
}

/* One turn of the loop: step, then poll every service, and step again while a poll did something (its GRANTs are sent by a step). 1 when the link ended. */
static int turn(uint64_t now, uint64_t *next_ms) {
    do {
        if (tpp_link_conn_step(&g_conn, now, next_ms) != TPP_LINK_OK) return 1;
    } while (tpp_link_hub_poll(&g_hub, now) != 0);
    return 0;
}

int main(void) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .max_packet = 244, .mtu = 244, .channels = ACME_TABLE_CHANNELS_NEEDED,
        .max_message = 256, .rx_slots = 1, .tx_slots = 2, .max_calls = 3, .stream_window = 2 };
    tpp_link_udp_options udp = { TPP_LINK_HEAD(tpp_link_udp_options), .bind_port = 4001 };
    int asked_configure = 0, asked_replay = 0, asked_uptime = 0, configure_done = 0, replay_done = 0, uptime_done = 0;
    uint64_t next_ms;
    if (tpp_link_hub_on_event(&g_hub, on_event, NULL) != TPP_LINK_OK) return 1;
    if (thermo_link_attach(&g_hub, &g_thermometer) != TPP_LINK_OK || device_link_attach(&g_hub, &g_device) != TPP_LINK_OK) return 1;
    if (tpp_link_hub_fill(&g_hub, &cfg) != TPP_LINK_OK) return 1;
    if (tpp_link_udp_connect(&g_conn, "192.0.2.7:4000", &udp, &cfg, g_mem, sizeof g_mem) != TPP_LINK_OK) return 1;
    if (thermo_link_use(&g_thermometer, tpp_link_conn_link(&g_conn), &g_thermo_codecs) != TPP_LINK_OK) return 2;
    if (device_link_use(&g_device, tpp_link_conn_link(&g_conn), &g_device_codecs) != TPP_LINK_OK) return 2;
    thermo_link_on_publish_reading(&g_thermometer, on_reading, NULL);
    while (!(configure_done && replay_done && uptime_done)) {
        uint64_t now = tpp_os_now_ms();
        if (tpp_link_get_state(tpp_link_conn_link(&g_conn)) == TPP_LINK_STATE_OPEN) {
            acme_thermo_v1_ConfigureReportingRequest cr = { .interval = from_ms(1000) };
            acme_thermo_v1_ReplayReadingsRequest rr = { .count = 5 };
            acme_device_v1_ReportUptimeRequest ur = { 0 };
            if (!asked_configure)
                asked_configure = thermo_link_configure_reporting(&g_thermometer, &cr, on_reporting, &configure_done, 0u, NULL, now) == TPP_LINK_OK;
            if (!asked_replay)
                asked_replay = thermo_link_replay_readings(&g_thermometer, &rr, on_old, on_replay_done, &replay_done, 0u, NULL, now) == TPP_LINK_OK;   /* 0u: the default deadline; NULL: no call id wanted (thermo_link_cancel_replay_readings needs it) */
            if (!asked_uptime)
                asked_uptime = device_link_report_uptime(&g_device, &ur, on_uptime, &uptime_done, 0u, NULL, now) == TPP_LINK_OK;
        }
        if (turn(now, &next_ms)) break;                     /* without the second step the GRANT of a consumed item waits for next_ms: the stream stalls */
        tpp_link_conn_wait(&g_conn, next_ms);
    }
    tpp_link_conn_close(&g_conn);
    return 0;
}
```

### 12.12 Open choices
Each choice I had to make, with the alternative I rejected.

| No | Choice | Rejected alternative |
| --- | --- | --- |
| 12.12.1 | The factory is called Use and borrows; a service has no Connect | A service Connect that opens the transport and owns the link: it mixes the two jobs that api.md 1.4 keeps apart |
| 12.12.2 | The generic ports (`TopicPublisher`, `UnaryCaller`, ...) live in the runtimes and the generated code only instantiates them | Generating the port classes in every service file: the same code in every service, and a by-hand user could not reuse it |
| 12.12.3 | The parameter role decides which members and which port types exist, at generation time | One class with every operation and a run-time check: a wrong call would compile |
| 12.12.4 | C++ `Use` returns the object, with `status()` (as Link does after a failed start) | `Result<Thermometer>`: the required line is `auto thermometer = ...Use(...)` followed by `thermometer.PublishReading()` |
| 12.12.5 | The C++ `codecs` argument is a witness with no data; the encoders stay `CodecFor<T>`, chosen at compile time | A codec object with function pointers, as in C: LinkBase takes CodecFor at compile time and its byte-level calls are private, so it needs a runtime change |
| 12.12.6 | C binds in two steps: `attach` on the hub before the link exists, `use` after connect | One `use` that takes the config: the callbacks are in tpp_link_config, which the core copies at init, so they must be there before the link exists |
| 12.12.7 | The service API is the default in every language once its golden tests pass; `api=flat` stays as the lower layer, and the document shows one way, the service API (2.3 says how the default is reached) | C: `api=flat` as the default until a later, announced change, with both ways described side by side in the document (the earlier text): nothing is released, so there is no existing user to protect and the document would describe a way that is not the target. Both layers in one header under different names (`thermo_link_svc_publish_reading`): two names for one thing, and not the required shape. `service` as the default from the start: it would change the output of every target before any golden test of the service output exists |
| 12.12.8 | C: the open calls are in a slot array inside the service object, sized by `THERMO_LINK_SLOTS` | A slot array that `use` takes from the caller: it changes the required `thermo_link_use(&thermometer, link, &codecs)`; a hidden global: not reentrant |
| 12.12.9 | C: the poll of each service consumes the items, after every step; `tpp_link_hub_poll` runs them all and returns non-zero when any consumed or retried something; the loop runs the step again while it does (12.9) | Consume inside the item callback: not allowed, and the core has not counted the item yet; a hook in the drivers' step function: changes every driver for one feature; a poll that returns nothing, followed by the wait: `next_ms` was computed before poll, the GRANT waits, and a reply stream stalls until its deadline |
| 12.12.10 | The shape of a stream is a kind word in the lock (client_stream, server_stream, bidi_stream) | Kind stays call and the shape is read from the proto each time: a change of shape would not change the names digest, so two peers could disagree on it without being told |
| 12.12.11 | A streaming method is never a topic | The old proposal of 10.1, a server stream as a topic marker: a topic has no call, no credit and no end |
| 12.12.12 | Kotlin: `invoke` has a default timeout, the deadline of the table; its KDoc says that for a stream it covers the whole stream | A required timeout: the required line is `thermometer.configureReporting(request)` |
| 12.12.13 | C: the unary call has no call id and no cancel in the service; a stream call returns the id | An id out argument on every call: the required line has none; code that cancels a unary call uses the lower layer |
| 12.12.14 | C: several services on one link through a hub in caller storage (`tpp_link_hub`): an intrusive list of the attached services, one `fill` that owns every callback of the config and refuses a config that already has one, routing by id and by (side, call id) (12.13.3) | One service for each tpp_link_config, a second `attach` refused (the earlier text): the application's own service and an updates service could not share a link, and the updates capability needs that. A generated chaining function for the services of a run: it would need its own rule for ids, handlers and events, and a service added later would change generated code. Letting the second `attach` overwrite the callbacks of the first: the first service would stop working without an error |
| 12.12.15 | `tpp_link_hub_fill` raises stream_window to what the attached services need and never lowers it | Leaving it to the application: a service that streams would fail at its first call |
| 12.12.16 | C++: the service holds a LinkBase pointer | Holding the Connection: it is in the drivers, and the generated header would include them |
| 12.12.17 | C and C++: a served stream gets a last step, `ended(status)` (`Step::Ended` in C++ and the `ended` step in C, both implemented), from the events CALL_CANCELLED and CALL_EXPIRED and from the loss of the session; a send or finish that returns NOT_FOUND is also the end of the call | Leaving it to NOT_FOUND from a send alone: a stream that has nothing to send at that moment never tries, its state stays set and every later request is answered BUSY |
| 12.12.18 | C: a slot is found by the side and the call id together | The call id alone: the two call tables number their calls separately, so one id can be open on both sides. The method id: an item does not carry it |
| 12.12.19 | C++: the return types of the ports are written qualified (`tpp::link::Call`, `tpp::link::RequestStreamCall<...>`) | The plain `Result<Call> Call(...)`: GCC rejects it (it changes the meaning of Call). Renaming the member: the member is named after the proto method (12.12.31) |
| 12.12.20 | C++: both `Use` overloads are `[[nodiscard]]` | Plain functions: a dropped result loses `status()`, and a handler table that was too small is never noticed |
| 12.12.21 | The per-link numbers are written once, in a table unit named by the top-level key `table:` of link.yaml (default name `link`), under api=service only; api=flat is unchanged (12.13.2) | Writing the numbers into every service file, as today: the same numbers twice, and application code has a different shape with one service and with many. A name taken from the first service: it depends on the order of the services. A command-line parameter: the name belongs to the project, not to a run |
| 12.12.22 | The hub node of a service is two words: the pointer that links the list, and a pointer to the const function table of the service (12.13.3) | One word, as the decision said: the hub calls the generated dispatch, poll and event functions of services it does not know by type, so it needs the function table; the only way to have one word is to keep the table pointer in the hub, which has no storage per service. Open: the coordinator may prefer another shape |
| 12.12.23 | The removal of the last live entry of a service must be named in `removed_services` of link.yaml, for every cause (a deleted service, a subset run, all methods `kind: skip`) | Treating a service-wide `kind: skip` as naming the removal: two different rules would say the same thing. Refusing only when the service is absent from the run: a service whose methods were all skipped by a rule change would be removed by one edit of a glob |
| 12.12.24 | The key `services[].file_stem` resolves two services that would write one file; the keys `c_prefix`, `cpp_namespace`, `kotlin_package` and `kotlin_name` that exist resolve the other clashes (12.13.4) | One key `prefix` for everything: C, C++, Kotlin and files have different rules (case, dots, keywords) |
| 12.12.25 | C++: every `Use` retires every id of `kRetired` of the table unit; `kHandlersNeeded` of a service excludes them, and the table unit counts them once | Each service retires its own removed ids: the removed ids of a service that was removed on purpose would have no owner and would be answered NO_HANDLER instead of UNKNOWN_ID |
| 12.12.26 | C: an id of a service that was not attached is answered UNKNOWN_ID, as an id outside the table was before (12.13.3) | A table with the number of its services, and `fill` refusing a hub with fewer services: a device may leave a service out on purpose (a role that does not receive it). Open: the check may still be wanted |
| 12.12.27 | C: `tpp_link_hub_fill` may run again on a frozen hub and writes the same numbers; `attach` and `tpp_link_hub_on_event` are refused after the first `fill` | Refusing a second `fill`: an application that rebuilds its link after a hard failure would have to rebuild the hub too |
| 12.12.28 | C: `use` cannot see which config its link was made with (the core has no getter for it), so the check that the link was made from the hub is the order of the four steps; C++ and Kotlin check the table at `Use` and `use` with the getters that the runtimes have (`LinkBase::names_count`, `names_digest` and `schema_digest`; `Link.config`; 12.13.3) | A core getter `tpp_link_get_names` for C too: a change of the C ABI for one check. Open: it may still be wanted |
| 12.12.29 | C++: only `serve` is refused when the id already has a handler; a second `on` of a topic still replaces the first | Refusing a second `on` too: Kotlin allows several subscribers of one topic, and the C++ rule for a topic is not decided |
| 12.12.30 | Kotlin: a second `serve` of an id, and a `use` with a link of another table, throw IllegalArgumentException (a programming error) | A LinkException: it is the family of failures of a call, not of wrong set-up |
| 12.12.31 | A member is named exactly after the proto method, in the case of the language; nothing is stripped, nothing is added (12.4) | Stripping the verb (`PublishReading` becomes `reading`): the name no longer says which method it is, two methods could meet (`GetX` and `SetX` both `x`), and the names of a lint-clean service would not be the names of the proto. A suffix such as Port or Service: text the proto does not hold |
| 12.12.32 | The operation of a publisher is the member itself in Kotlin (`invoke`), `Send` in C++ and no word in C; a caller is the member itself in Kotlin and C and `Call` in C++; `subscribe`, `Subscribe` and `on_` for the subscriber | An operation called publish on a member called publishReading, and Publish on PublishReading in C++: the verb twice, because a method name is a verb phrase |
| 12.12.33 | C: the function of the side that publishes or starts a call is the prefix and the snake case of the method; every other function has one word before the method (on, serve, reply, send, finish, fail, put, end); two names that are one are an error of the plugin (12.4, 12.13.4 (5)) | A key of link.yaml that renames one function: the name would no longer be the proto's (12.12.31). A suffix added by the plugin when two names meet: the names would depend on what else is in the proto |
| 12.12.34 | C: the request items of a caller of a client or bidi stream are `put_` and `end_`; `send_`, `finish_` and `fail_` are the served reply stream | `send_` for both: a bidi method in role=both would have two functions of one name |
| 12.12.35 | A topic may reply google.protobuf.Empty or a message with no fields (10.7, 5.1); the lock of a new service holds the real name | Requiring Empty: a lint-clean service could not have a topic. Rewriting the old entries to the new name: a hash is fixed at creation, and a changed output type is a new id (4.2) |

### 12.13 Several services on one link
Status: built (2026-12-27); what has no test or no code is in "Not done yet" at the end. A firmware has a general device service, a service of its own and later an updates service, on one link, in C, C++ and Kotlin, in both roles. This section says how: one run and one table (12.13.1), the table unit (12.13.2), how each language puts several services on one link (12.13.3), what the plugin refuses (12.13.4), the events (12.13.5), the tests (12.13.6) and where the code goes (12.13.7).

#### 12.13.1 One run, one table
The rule. One application is ONE generator run over all its service protos: a library proto such as updates is a file to generate, not only an import. The run has ONE link.yaml and ONE link.lock, so the link has one id table, one names digest and one schema digest. Each service object covers its part of the table: the ids of its own methods. A run with one service gives the ids, the digests and the link.lock that it gave before the service API existed, byte for byte.

What stays per service and what is per link:

| Per service (in the file of the service) | Per link (in the table unit) |
| --- | --- |
| the ids, channels and default deadlines of its members, and the acknowledged flag of its topics | the count n of the entries (removed ones included), the names digest d(n) and the prefix digests d(0)..d(n) |
| the largest size of each of its payload messages, and its own largest payload | the schema digest |
| its codecs (the C codecs struct, the C++ Codecs witness, the Kotlin codecs class) | the codec ids of SETUP |
| its wrappers, ports, dispatch of its own ids, and in C its slots (THERMO_LINK_SLOTS) | the channels needed (the highest channel of the run plus one), and the largest payload of the table (the max_message of the link) |
| C++: its kHandlersNeeded; all: its STREAM_WINDOW_NEEDED | the retired ids (every removed entry), stream_window needed (1 when any live item of the run streams), and in C++ the sum of the handlers needed |
| none | C: the fill of the config (`tpp_link_hub_fill`); Kotlin: `config(base)`; C++: `kNames` and `kSchemaDigest` for the Config |

What the plugin does today, checked on 2026-12-27 against the code (plugin/src/model/build.rs, plugin/src/lock/assign.rs, plugin/src/generate.rs):
- One table per run. `build` in model/build.rs makes one list of live methods for all services of the run and calls `assign` of lock/assign.rs once. An entry is found by the full method name; a live method that has an entry with the same kind, input and output keeps it; an old entry whose name is no longer live becomes removed; the new entries are appended in the order of their full names, compared bytewise (`fresh.sort_by`); an old entry never moves. The digests chain over all entries of the lock (`lock::chain`), and the schema digest is made from the messages of all live entries (model/schema.rs; the text is sorted by full name). Nothing in this path looks at how many services there are, so a run with one service gives the ids, the digests and the link.lock of 4 and 5 byte for byte. The only code that tells one service from several is in generate.rs: the output names (`single`, section 7) and the name of the contract file.
- The result does not depend on the order of the files or of the services. `candidates` takes the files to generate sorted by path (`files.sort_by` on the name), so the order on the command line or in file_to_generate does not matter, and the services of one file come in the order of the file. Because known names keep their entry and new names are sorted by name, that order changes no id. The order is visible only in the output order of the services, in the order of warnings and errors, and in one corner: when two methods name the same `renamed_from` the first in this order wins.
- Under api=flat each service file still repeats the numbers of the whole table: c_header.rs, c_source.rs, cpp.rs and kotlin_table.rs write `m.digests`, `m.schema`, `m.channels_needed`, the count of `m.entries` and the removed ids of the whole run into every service file, so with two services both files hold the same numbers and no file is "the table". Under api=service the service files (c_service*.rs, cpp_service*.rs, kotlin_service*.rs) hold only the left-hand column, and the table unit (emit/table_*.rs) holds the right-hand one (12.13.2).
- What is checked (since 2026-12-27; the texts are the golden error.txt files of the cases): a service whose protos are not in the run. A run over a subset of the protos is refused when it would mark every live entry of a service removed ("every live entry of this service in link.lock (32) would be marked removed ... generate all of them in one run", cases subset_run and subset_run_check), unless link.yaml names the service in `removed_services` (case removed_service_ok; a name with live methods in this run is refused, case removed_service_live); a service whose file is only imported but has live entries is refused ("a library proto is a file to generate, not only an import", case imported_only). Two services with one C prefix, one macro prefix (`Thermo_link` and `thermo_link`), one file stem or one C++ namespace and constant are refused with the key of link.yaml that resolves it (cases clash_names, clash_macro, clash_cpp); the C prefix of a service that is the one of the table unit is refused too (no case of its own). The Kotlin file is checked as before (model/kotlin.rs). The exact conditions are in 12.13.4.

The rest of this section says what each part does, and where the code differs from the first design.

#### 12.13.2 The table unit
One table unit for each run, under api=service, with one service or many, so application code has one shape. Under api=flat the files of 7.2 to 7.4 stay byte for byte and keep their own copy of the numbers. The service files of api=service hold only the left-hand column of the table above. The C++ service header includes the table unit (`#include "link.table.hpp"`) and the Kotlin service imports its object; the C service header does not: the hub of the application compares the table of the service, which the service gives at `attach`, with the hub's own (12.13.3). Its name is NAME, taken from the new top-level key `table:` of link.yaml (2.4), default `link`; the keys and the defaults are in 2.4. The table unit is also the place to see what a run produced: its numbers are the ones the contract target writes at the top level. The files written for the starter are in the golden directory of the case "starter" (link.table.h, link.table.c, link.table.hpp, link/LinkTable.kt), and those of acme in cpp_acme and kotlin_acme.

| Language | Files | Content |
| --- | --- | --- |
| c | NAME.table.h, NAME.table.c in the root of the output | the macros `NAME_TABLE_N`, `_CHANNELS_NEEDED`, `_STREAM_WINDOW_NEEDED`, `_MAX_MESSAGE`, `_NAMES_DIGEST`, `_SCHEMA_DIGEST`; the array `NAME_table_prefix_digests`; the value `NAME_table` of the type `tpp_link_table` (12.13.3), which the hub compares and writes into the config |
| cpp | NAME.table.hpp in the root of the output | the namespace `NAME_table`: `kTableSize`, `kNamesDigest`, `kSchemaDigest`, `kPrefixDigests`, `kNames` (a `tpp::link::Names`), `kRetired`, `kChannelsNeeded`, `kMaxMessage`, `kStreamWindowNeeded`, `kHandlersNeeded`, and `Fits(limits)` |
| kotlin | PACKAGE/OBJECT.kt (table.kotlin_package and table.kotlin_name) | the object with `NAMES_COUNT`, `NAMES_DIGESTS`, `SCHEMA_DIGEST`, `CHANNELS_NEEDED`, `MAX_MESSAGE`, `STREAM_WINDOW_NEEDED`, `RETIRED`, `config(base)` and `check(link)` |
| go | DIR/NAME.table.go (table.go_package) | `NamesCount`, `NamesDigests`, `SchemaDigest`, `ChannelsNeeded`, `MaxMessage`, `StreamWindowNeeded`, `Retired`, `Config(base)` and `Check(l)` (12.15) |
| rust | DIR/NAME_table.rs (table.rust_dir) | `NAMES_COUNT`, `NAMES_DIGESTS`, `SCHEMA_DIGEST`, `CHANNELS_NEEDED`, `MAX_MESSAGE`, `STREAM_WINDOW_NEEDED`, `RETIRED`, `config(base)` and `check(link)` (12.16) |
| swift | NAMETable.swift, at the output root | `namesCount`, `namesDigests`, `schemaDigest`, `channelsNeeded`, `maxMessage`, `streamWindowNeeded`, `retired`, `config(_:)` and `check(_:)` (12.17) |

Two runs in one program (two links, two tables) need two table names, because the symbols and the files are named from it. The table unit of the example of 12.11, name acme, role both (the numbers are those of 12.11; the other roles change only `kHandlersNeeded`):

```c
/* GENERATED by protoc-gen-link. DO NOT EDIT. Source: acme/device/v1/device.proto, acme/thermo/v1/thermo.proto */
#ifndef ACME_TABLE_H
#define ACME_TABLE_H
#include <tpp/link_hub.h>
#define ACME_TABLE_N 4u                          /* table entries of all services, removed included */
#define ACME_TABLE_CHANNELS_NEEDED 4u
#define ACME_TABLE_STREAM_WINDOW_NEEDED 1u       /* 0 when no live method streams */
#define ACME_TABLE_MAX_MESSAGE 30u               /* the largest payload of the table */
#define ACME_TABLE_NAMES_DIGEST 0xe9f70a35u      /* d(4) */
#define ACME_TABLE_SCHEMA_DIGEST 0x8addc968u
extern const uint32_t acme_table_prefix_digests[ACME_TABLE_N + 1u];   /* d(0)..d(4) */
extern const tpp_link_table acme_table;          /* the numbers above and the codec ids as one value */
#endif
```

```cpp
// GENERATED by protoc-gen-link. DO NOT EDIT. Source: acme/device/v1/device.proto, acme/thermo/v1/thermo.proto
#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <tpp/link.hpp>
namespace acme_table {
inline constexpr std::size_t kTableSize = 4;
inline constexpr std::uint32_t kNamesDigest = 0xe9f70a35u;
inline constexpr std::uint32_t kSchemaDigest = 0x8addc968u;
inline constexpr std::array<std::uint32_t, 5> kPrefixDigests{0x00000000u, 0xdff62635u, 0x6114f203u, 0xf96d1da9u, 0xe9f70a35u};
inline constexpr tpp::link::Names kNames{.count = kTableSize, .digest = kNamesDigest, .prefix_digests = kPrefixDigests.data()};
inline constexpr std::array<std::uint32_t, 0> kRetired{};   // removed ids: every Use passes each to link.retire
inline constexpr std::uint32_t kChannelsNeeded = 4;
inline constexpr std::uint32_t kMaxMessage = 30;
inline constexpr std::uint32_t kStreamWindowNeeded = 1;
inline constexpr std::uint32_t kHandlersNeeded = 4;           // role=both: Device 1 + Thermometer 3
constexpr bool Fits(const tpp::link::Limits& limits);         // channels, max_message, handlers and stream_window of the whole link
}  // namespace acme_table
```

```kotlin
// GENERATED by protoc-gen-link. DO NOT EDIT. Source: acme/device/v1/device.proto, acme/thermo/v1/thermo.proto
package acme

public object AcmeTable {
    public const val NAMES_COUNT: Int = 4
    public val NAMES_DIGESTS: List<UInt> = listOf(0x00000000u, 0xdff62635u, 0x6114f203u, 0xf96d1da9u, 0xe9f70a35u)
    public const val SCHEMA_DIGEST: UInt = 0x8addc968u
    public const val CHANNELS_NEEDED: Int = 4
    public const val MAX_MESSAGE: Int = 30
    public const val STREAM_WINDOW_NEEDED: Int = 1
    public val RETIRED: List<Int> = emptyList()
    public fun config(base: LinkConfig = LinkConfig()): LinkConfig   // as 7.4, and streamWindow = maxOf(base.streamWindow, STREAM_WINDOW_NEEDED)
    public fun check(link: Link)                                    // IllegalArgumentException when link.config is not this table (12.13.3)
}
```

(The bodies are as in 7.4; each public name has its KDoc. The lock of the example has no removed entry, so RETIRED is empty; a removed entry puts its id into the list.) The golden file of the Kotlin table unit (plugin/tests/cases/starter/golden/link/LinkTable.kt) has the full KDoc.

#### 12.13.3 Attaching and routing
C: the hub. A library of runtime-cpp: the header `tpp/link_hub.h` (link/include/tpp/link_hub.h) and the source link/hub/hub.c (Bazel target //link/hub), next to link_typed.h; functions over the public C API, no heap, no capacity constant. It is built (2026-12-27); api.md 2.2 describes it for the application.

```c
/* The numbers of one table, written by the table unit and compared by value: 48 bytes on 64 bits, 40 on 32. struct_size is sizeof(tpp_link_table). */
typedef struct tpp_link_table {
    uint32_t struct_size;
    uint32_t names_count, names_digest, schema_digest;
    uint32_t channels_needed, stream_window_needed;
    const uint32_t *prefix_digests;                 /* names_count + 1 entries d(0)..d(n), const (flash) */
    const uint8_t *codecs;                          /* the codec ids, most preferred first */
    uint32_t codecs_len;                            /* entries at codecs, 1..8 */
    uint32_t reserved;                              /* zero; keeps the count of uint32_t members even (no padding on 64 bits) */
} tpp_link_table;

/* What the hub calls of a service. Generated, const (flash). */
typedef struct tpp_link_hub_ops {
    int32_t (*on_message)(void *svc, const tpp_link_message *m);   /* a publish: TPP_LINK_E_UNKNOWN_ID: not an id of this service, or a removed one */
    int32_t (*on_request)(void *svc, const tpp_link_request *r);   /* TPP_LINK_E_UNKNOWN_ID, as above */
    int32_t (*on_item)(void *svc, const tpp_link_item *it);        /* TPP_LINK_E_NOT_FOUND: no slot of this service holds (callee, call id); when none holds it the hub answers NO_HANDLER */
    int32_t (*on_ritem)(void *svc, const tpp_link_item *it);       /* TPP_LINK_E_NOT_FOUND: no slot of this service holds (caller, call id) */
    int32_t (*owns)(void *svc, uint32_t call_id);                  /* non-zero when a slot of this service holds (callee, call_id) */
    void (*on_event)(void *svc, const tpp_link_event *e);          /* a session event, or a call event of a call it owns */
    int32_t (*poll)(void *svc, uint64_t now_ms);                   /* non-zero when it consumed or retried something (12.9) */
} tpp_link_hub_ops;

typedef struct tpp_link_hub_node { struct tpp_link_hub_node *next; const tpp_link_hub_ops *ops; } tpp_link_hub_node;   /* the first member of each service object (svc of ops is its address); both private, zero before attach */
typedef struct tpp_link_hub tpp_link_hub;           /* caller storage, 40 bytes on 64 bits (24 on 32): private fields; all zero is the start state */

int32_t tpp_link_hub_on_event(tpp_link_hub *hub, void (*fn)(void *user, const tpp_link_event *e), void *user);   /* the application's hook (12.13.5) */
int32_t tpp_link_hub_attach(tpp_link_hub *hub, tpp_link_hub_node *node, const tpp_link_table *table,
                            const tpp_link_hub_ops *ops, uint32_t stream_window_needed);   /* called by the generated X_link_attach */
int32_t tpp_link_hub_fill(tpp_link_hub *hub, tpp_link_config *cfg);
int32_t tpp_link_hub_poll(tpp_link_hub *hub, uint64_t now_ms);   /* runs the poll of every service, in the order of attach; 1 when any did something, else 0 */
```

What each function does, and what it refuses (INVALID_ARGUMENT in every case; "untouched" means that nothing was changed):

| Function | Does | Refuses |
| --- | --- | --- |
| `X_link_attach` (`tpp_link_hub_attach`) | puts the service in the list of the hub (the order does not matter: an id belongs to one service); remembers the table of the first service, and the highest `stream_window_needed` | a NULL; a service already attached (to this hub or another); a frozen hub; a table whose `struct_size` is too short; a service generated from another table: `names_count`, `names_digest` or `schema_digest` differs from those of the first service (the digest chain covers the name and the types of every entry, so equal numbers mean one table) |
| `tpp_link_hub_on_event` | stores the hook of the application (12.13.5) | a NULL hub or function; a frozen hub; a hook already stored |
| `tpp_link_hub_fill` | writes `names_count`, `names_digest`, `names_prefix_digests`, `schema_digest`, `codecs` and `codecs_len` from the table, the callbacks `on_message`, `on_request`, `on_item`, `on_ritem` and `on_event` of the hub, `cfg->user = hub`, and `stream_window` raised to the highest need of the attached services (never lowered); freezes the hub; may run again and writes the same | cfg untouched, for a NULL, a hub with no service, and a config whose `on_message`, `on_request`, `on_item`, `on_ritem`, `on_event` or `user` is already set: nothing is replaced silently. `TPP_LINK_E_ABI_MISMATCH` (also untouched) for a config of another major version or whose `struct_size` does not cover the fields the hub writes. In a build without streaming (`--//link:streaming=false`) it leaves `on_item`, `on_ritem` and the window alone |
| `X_link_use` | remembers the link and the codecs; sends nothing | a NULL; a service not attached; a codecs struct that is too short; a `codec_id` other than PROTOBUF (13.2) |

Routing. The hub is the `user` of the core's callbacks and its functions walk the list:
- `on_message` and `on_request` ask the dispatch of each service in turn; the first answer other than UNKNOWN_ID wins. A removed id is UNKNOWN_ID from every service, and then from the hub. The same holds for an id of a service that was not attached: nothing owns it, so a peer that sends it gets UNKNOWN_ID. The roles of 7.2 are unchanged: a service that owns the id but does not receive it answers NO_HANDLER, or UNSUPPORTED for a kind that does not fit, and that answer wins.
- `on_item` and `on_ritem` go by the side and the call id (12.7) to the service whose slot holds the call; a service that does not hold it answers NOT_FOUND, and the next is asked; when none holds it the hub answers NO_HANDLER.
- Events: 12.13.5.
- `poll` runs the poll of every service, always all of them, and returns 1 when any returned non-zero, else 0.

Cost. A message or a request costs at most S calls of a dispatch function, S being the number of attached services; each one is a `switch` on the id that answers UNKNOWN_ID at once for an id it does not know, so nothing is decoded and nothing is copied until the owner is reached, once. An item costs S searches of at most THERMO_LINK_SLOTS slots each. A call event costs up to S `owns` searches and one call; a session event costs S calls. No allocation, no lock, no recursion. RAM: the hub is 40 bytes on a 64-bit machine and 24 on a 32-bit one (the table, the head of the list, the window and the frozen flag, the hook and its user); each service adds its node of two pointers, the first member of the service object. Bounds: there is no capacity constant, so the number of services is limited by memory only; the ids of one service by the table (at most 12256 in all); the slots of a service by its own THERMO_LINK_SLOTS, a per-service constant as before (a service with no free slot does not take another's: a call gets WOULD_BLOCK, a served stream's REQUEST BUSY), and the open calls of the link by the core's `max_calls`.

C++. No hub: every service holds a pointer to the one LinkBase. Each `Use` registers the handlers for its own ids on it (`Subscribe`, `Serve`) and retires the ids of `acme_table::kRetired` (a second retire of an id is Ok and takes no entry, so it does not matter that every Use does it). The bound that the services share is `Limits::handlers`: each service has `kHandlersNeeded` and the table unit has the sum plus the retired ids. A program that chooses its own number keeps it in step with a `static_assert`:

```cpp
constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .channels = acme_table::kChannelsNeeded, .max_message = 256, .rx_slots = 1,
                         .tx_slots = 2, .max_calls = 3, .handlers = 4, .stream_window = 2};
static_assert(kLimits.handlers >= tl::Thermometer::kHandlersNeeded + dl::Device::kHandlersNeeded + acme_table::kRetired.size(),
              "Limits::handlers is too small for the services of this link: raise it, or write acme_table::kHandlersNeeded");
static_assert(acme_table::Fits(kLimits));   // all of it at once: channels, max_message, handlers, stream_window
```

Requirements on runtime-cpp, built (2026-12-27):
1. A second `serve` of an id that is already served is refused: `LinkBase::serve` (all four overloads) returns `Status::InvalidArgument` and keeps the first handler, and the `Use` or the call that made it reports it through `status()` or its result, instead of replacing the first. A topic `on` is not part of this requirement (12.12.29). Also refused: `on` over an id that a method serves, and `serve` over a topic. The test is link/tests/service/refusals_test.cc.
2. `LinkBase` keeps the count and the names digest of its Config (two words, set in `start`) and offers `names_count()` and `names_digest()`. `schema_digest()` is offered beside them. `Use` compares them with the table unit and sets `InvalidArgument` in `status()` for a link made with another table.

Kotlin. `use()` of each service remembers the link; any number of services can use one link, in any order. `Registry.serve` (runtime-kotlin, Registry.kt) already throws for an id served twice: `require(key !in handlers)` throws IllegalArgumentException "channel C id I is already served", and `Link.serveCalls` cancels the job of the handler and throws it on. The key is the channel and the id together, and the table gives every id one channel. Several subscribers of one topic stay allowed (`flowOf` keeps a list of subscriptions for a route). Built in runtime-kotlin (2026-12-27): `Link` offers its `LinkConfig` as a public `val config`, and `AcmeTable.check(link)`, which every `use()` calls, throws IllegalArgumentException when the count, the names digests or the schema digest of `link.config` are not the table's.

A wrong pairing. The refusals above are for a link or a hub whose own table is another one. A peer generated from another table (a host built from the starter alone against a device of two_services_one_package, or from the package b alone against the device of two packages) is a different case: its own `Use` and `attach` succeed, and the session DOES open. The handshake only compares the two tables (api.md 6.3, section 6 here): both sides report that the names differ, with 0 names agreed (in Kotlin `LinkState.Open(namesAgreed = 0, schemasEqual = false)`), every call of the peer answers UNKNOWN_ID (`UnknownId` at a Kotlin caller) and no handler runs. The tests are in 12.13.6 (item 13).

#### 12.13.4 What the plugin refuses
All are errors that stop generation (nothing is written), reported with the others in the order of section 3. Implemented (2026-12-27), items 1 to 5; "What is refused today" at the end of this subsection says exactly what is and is not. The text is exact; the names in it are those of the example.

1. An update run that would mark every live entry of one service removed. The service of an entry is its name without the last dot segment. A run over a subset of the application's protos has this effect for each service that is not in the run. The error names the entries and the two ways out:
```text
acme.thermo.v1.Thermometer: every live entry of this service in link.lock (32, 33, 34) would be marked removed. If the service is gone on purpose, name it in removed_services in link.yaml. If this run covers only some of the protos of the application, generate all of them in one run.
```
   The rule has no exception for a run with one service, and no other cause counts as naming the removal than the key `removed_services` of link.yaml (2.4: a list of full service names). In check mode the same error replaces "link.lock is stale".
2. A service with live lock entries whose file is only imported. This is the same mistake seen from the request, and it gets its own text in place of the first:
```text
acme.updates.v1.Updater: link.lock has live entries of this service (36, 37), but its file acme/updates/v1/updates.proto is only imported in this run. Generate it too: a library proto is a file to generate, not only an import.
```
3. Two services whose output would clash. Each text names both services and the key that resolves it:
```text
acme.a.v1.Thermometer and acme.b.v1.Thermometer: both have the C prefix thermometer_link; set services[].c_prefix for one of them in link.yaml
acme.a.v1.Thermometer and acme.b.v1.Thermometer: the C prefixes Thermo_link and thermo_link give the same macro prefix THERMO_LINK; set services[].c_prefix for one of them in link.yaml
acme.a.v1.Thermometer and acme.b.v1.Thermometer: both would write the files acme/Thermometer.link.h, acme/Thermometer.link.c and acme/Thermometer.link.hpp; set services[].file_stem for one of them in link.yaml
acme.thermo.v1.Device and acme.thermo.v1.Thermometer: both write kConfigureReportingRequestMaxSize in the C++ namespace acme::thermo::v1::link; set services[].cpp_namespace for one of them in link.yaml
```
   The Kotlin case exists (model/kotlin.rs: "kotlin file F is also the file of S; set kotlin_package or kotlin_name for one of them in link.yaml"). The C++ case is about the constants of a payload message that two services of one namespace share (kXMaxSize and the descriptors, which stay in the namespace): two services of one proto package that share a message need `cpp_namespace` for one of them. The constants of the service itself (`kMaxMessage`, `kStreamWindowNeeded`) are static members of its class and cannot clash. Two services with one C function name get the list of the functions first ("thermometer_link_publish_reading: produced by acme.a.v1.Thermometer.PublishReading and acme.b.v1.Thermometer.PublishReading", one line for each name). The table unit has its own checks. Under api=service with the target c, the C prefix of the table unit (`table.c_prefix`, default NAME_table) is compared with that of each service, with the same two texts as above: `acme.thermo.v1.Thermometer and the table unit: both have the C prefix link_table; set services[].c_prefix for the service, or table.c_prefix, in link.yaml`, and the macro-prefix text (src/model/services.rs, `table_clashes`; the C prefix has the case clash_table_c, the macro prefix has none). The Kotlin file of the table unit is one of the Kotlin files of the check above (a service on the same file is told "kotlin file F is also the file of the table unit"). The file names of the table unit (NAME.table.h, NAME.table.c, NAME.table.hpp) cannot meet the stems of the services, whatever the stems: the infixes differ (STEM.link.*, STEM.service.*). Its C++ namespace (`table.cpp_namespace`) is checked by the names that it holds: a constant of the table unit and a name of a service in that namespace are refused (item 5, case clash_table_cpp).
4. A wrong `removed_services`. A name whose service still has a live method in this run is an error: `link.yaml line 14: removed_services names acme.thermo.v1.Thermometer, which still has live methods in this run`. A name that no entry of the lock has is a warning on stderr only: `link.yaml line 14: removed_services names acme.legacy.v1.OldSensor, which has no live entry in link.lock`; the key may stay.
5. Two names of the service API of one service that are one name (12.4), or a method that writes a name the plugin keeps for itself. The check is for role=both and ignores the role of the run, so that a proto that generates for one role generates for all. Implemented (2026-12-27, plugin commit 1fd1a35) for C, C++ and Kotlin: the lists of names are in src/model (c_names.rs, other_names.rs, cpp_names.rs) and the cases are clash_c_methods, clash_c_reserved, clash_constants, clash_cpp_members, cpp_member_clash and clash_table_cpp. Each text names the method or the two methods by their full names, the name, what each one writes, and the way out. Two methods give the first form, a method and a name of the plugin the second; the examples below are lines of the golden error.txt files:
```text
acme.thermo.v1.Thermometer.PublishReading and acme.thermo.v1.Thermometer.OnPublishReading: both write the C function thermometer_link_on_publish_reading (the subscriber of the first, the publisher of the second); rename one of the methods in the proto
acme.thermo.v1.Thermometer.ConfigureReporting and acme.thermo.v1.Thermometer.ReplyConfigureReporting: both write the C function thermometer_link_reply_configure_reporting (the answer function of the first, the caller of the second); rename one of the methods in the proto
acme.meter.v1.Meter.Attach: its C function meter_link_attach is also the attach function of the service; rename the method in the proto
acme.meter.v1.Meter.Pull and acme.meter.v1.Meter.PullSteps: both write the C function meter_link_pull_steps (the steps type of the first, the caller of the second); rename one of the methods in the proto
acme.meter.v1.Meter.Use: its C++ accessor Use is also the factory of the service class; rename the method in the proto
acme.meter.v1.Meter.kMaxMessage: its C++ accessor kMaxMessage is also a constant of the service class; rename the method in the proto
acme.meter.v1.Meter.Read and acme.meter.v1.Meter.ReadDeadline: both write the C++ constant kReadDeadline (the deadline constant of the first, the descriptor of the second); rename one of the methods in the proto
acme.meter.v1.Meter.Object and acme.meter.v1.Meter.ObjectMethod: both write the Kotlin member objectMethod (the member of Object of the first, the member of ObjectMethod of the second); rename one of the methods in the proto
acme.meter.v1.Meter.Names: its C++ constant kNames is also the constant kNames of the table unit; rename the method in the proto, or set table.cpp_namespace (or services[].cpp_namespace) in link.yaml
```
   Every error of a run is printed, each once, though the flat header and the service header write some names alike. The full lists of the cases are in tests/cases/clash_*/golden/error.txt. No key of link.yaml resolves a clash of two methods, because the name of a member is the name of the method (12.12.31); only a clash with the constants of the table unit has two keys in its text. The check "Two methods, same C name" of section 3 stays; it covers two spellings of one snake case and keeps its own text.

All five checks are implemented, with the lock errors.

What is refused today, exactly (read from plugin/src on 2026-12-27; the texts are the golden error.txt files of the cases):
- C, refused: two methods of the run that write one C name PREFIX_NAME, whether in one service (GetURL and GetUrl) or in two services that have one C prefix (src/model/build.rs, text "thermometer_link_publish_reading: produced by A and B", case clash_names); two services with one C prefix (clash_names) or one macro prefix (clash_macro); a service whose C prefix is that of the table unit (clash_table_c); inside one service, two methods that write one function (clash_c_methods) and a method that writes a name of the plugin: `attach`, `use`, `poll`, `call_ctx`, `codecs`, a steps type, the handlers struct (clash_c_reserved).
- Files and namespaces, refused: two services with one file stem (clash_names), with one Kotlin file (src/model/kotlin.rs), or with one C++ namespace and one constant of a payload message (clash_cpp); a service on the Kotlin file of the table unit; the constants of the table unit against the services in its C++ namespace (clash_table_cpp).
- C++ and Kotlin names, refused: a method called Use, Fits, Codecs, status, kMaxMessage, kStreamWindowNeeded, kHandlersNeeded, kHandled, bound_ or like its service (src/model/cpp_names.rs, cases cpp_member_clash and clash_cpp_members); two methods that write one C++ constant of a namespace or one Kotlin member or constant (clash_constants). The class check runs only under api=service with the target cpp.
- Not refused: a C name that the service file writes and that is not in the list of src/model/c_names.rs. The functions of the kept replies that plugin commit b37aa1d added to the service .c file (`PREFIX_over`, `PREFIX_waiting`, `PREFIX_keep`, `PREFIX_offer`, `PREFIX_answer`) are not in the list on 2026-12-27, so a method with one of those names would meet them wherever the file writes them, and the C compiler would report it (no test pins that text). The file names of the table unit cannot meet those of a service (other infixes).

#### 12.13.5 How the application gets its events
Events are session events (OPEN, LOST, CAN_SEND, NAMES_DIFFER, SCHEMAS_DIFFER, INCOMPATIBLE, NO_CODEC, NOT_OPEN) and call events (CALL_CANCELLED, CALL_EXPIRED, REQUEST_END, STREAM_FAILED, whose arg is a call id of a call being served). The core has one `on_event`, and the services need some of the events themselves (a served stream's `ended` step, the retry after CAN_SEND), so the application cannot also have the callback of the config.

| Language | How the application gets its events | What the services use |
| --- | --- | --- |
| C | `tpp_link_hub_on_event(&hub, fn, user)` before `tpp_link_hub_fill`. `fill` refuses (INVALID_ARGUMENT, config untouched) a config whose `on_event` is already set, so the callback of the config is never the application's. The hub calls `fn` last, after the services, once for every event, whatever the service did | the hub gives a session event to every service, in list order, and a call event to the one service whose slot holds (callee, call id), found with `owns`; an event with no owner goes to no service and still to the hook. LOST ends each open served stream once (its `ended` step, 12.7), in whichever service holds it |
| C++ | `LinkBase::on_event(f)` as in api.md 5.1; the runtime layer steers the stream events first and then runs the handler of the application | no service sets an event handler |
| Kotlin | `link.events` (a SharedFlow of notices) and `link.state`; any number of collectors | no service collects them: a served call's coroutine is cancelled by the runtime |

The complete programs are in 12.11: the C pair registers its hook with the hub, the C++ pair calls `conn->on_event`, and the Kotlin pair collects `link.events`, each with two services on one link.

#### 12.13.6 Tests the implementation must have
What exists (2026-12-27) is listed for each item, with the file of each test; what does not exist is said so. The cases are the folders of plugin/tests/cases (golden files and error.txt) and are run by tests/golden.rs. runtime-cpp and runtime-kotlin are the sibling repositories; their paths below start at link/tests.

The tests of this part, by file:

| File | What it runs |
| --- | --- |
| plugin/tests/table.rs | the numbers of the table units of C, C++ and Kotlin equal those of the service files and each other for starter, two_services_one_package and two_services_two_packages; the C++ table unit of role both, device and host differs only in `kHandlersNeeded` |
| plugin/tests/order.rs | the whole output, link.lock included, with the files of a run given in the other order |
| plugin/tests/service_e2e.rs | the C service API: device and host of two_services_one_package (the host with other prefixes) linked with the runtime core and hub, run over a memory wire (tests/e2e/service): the topic, both unary calls, a reply stream with a slow consumer, a failed start, a cancel and a lost session reaching `ended` once, the hook of the application seeing each event once |
| plugin/tests/service_multi.rs | two_services_two_packages in one C program, device and host with other prefixes and file names, every member of both services in both roles, the tables equal; and a host of another table (see item 13) |
| plugin/tests/cpp_service.rs | the C++ ports and `kHandlersNeeded` of every golden header against the model for each role; the three headers of link/tests/service of runtime-cpp are the golden files of cpp_acme; each role compiles its side and refuses the other; the two programs of 12.11 with the headers the plugin wrote |
| plugin/tests/cpp_services.rs | both services of two_services_one_package (ONE C++ namespace) and of two_services_two_packages in one C++ program, device and host, over the memory wire of runtime-cpp: every member in both roles, the tables equal by `static_assert`; and a host of another table (item 13) |
| runtime-cpp link/tests/hub | the hub with fake services: attach_test.cc, fill_test.cc, route_test.cc, events_test.cc and, over two real links, wire_test.cc |
| runtime-cpp link/tests/service | the C++ programs of 12.11 over a memory wire (service_test.cc), every member against its direction (members_test.cc), what `Use` and `Serve` refuse (refusals_test.cc) |
| runtime-cpp link/tests/services_cross | a C device (generated service files and the hub) with a Kotlin host over UDP on 127.0.0.1, the cases two_services_one_package (`one_package_mixed_test`) and two_services_two_packages (`two_packages_mixed_test`); `one_package_golden_test` and `two_packages_golden_test` check that its copies of the generated C files are the plugin's golden files. The host is the deploy jar of runtime-kotlin link/tests/cross, built there (a missing or old jar fails the test; TPP_CROSS_KOTLIN=skip skips it) |
| runtime-kotlin link/tests/services | the programs of 12.11 with the files of kotlin_acme over a memory pair in virtual time (ProgramsTest.kt), every member in both directions (MembersTest.kt), the two roles (RolesTest.kt), every shape (ShapesTest.kt), the stream ports (StreamPortsTest.kt), the deadlines (DeadlineTest.kt), the hand-written wire codec (WireTest.kt), and what `use` and `serve` refuse (SetupTest.kt) |
| runtime-kotlin link/tests/twoservices | the Kotlin golden files of two_services_one_package and two_services_two_packages in one program each, device program and host program over a memory pair, the session open with the names count of the case (4 and 6), a second `serve` of one id, and a host of another table (item 13) |
| runtime-kotlin link/tests/cross | the host program of twoservices as two deploy jars (host_one_deploy.jar, host_two_deploy.jar) that the C device of services_cross starts |

The items of the rule, and what covers each:
1. Two services in one proto package: distinct ids and constants in all three languages, the C++ namespace refusal when they share a payload message, `kHandlersNeeded` of each and the sum in the table unit. Exists: cases two_services_one_package (all three languages and the roles) and clash_cpp; cpp_services.rs (both services in one namespace, in one program), service_e2e.rs for C, runtime-kotlin link/tests/twoservices for Kotlin, and the mixed test of services_cross.
2. Two services in different packages with the same short name: the refusal of 12.13.4 without `services[].c_prefix`, and a clean run with it; the same for the file stem. Exists: two_services_two_packages (with file_stem), clash_names, clash_macro and clash_cpp; the generated files run in service_multi.rs, cpp_services.rs, link/tests/twoservices and the mixed test.
3. The roles device and host, from the same protos and the same lock: the same table unit numbers on both sides; each side has only its operations. Exists: the cases with _device and _host (starter, two_services_*, cpp_acme, kotlin_acme, cpp_stream, kotlin_stream, stream_service; Kotlin files with a role exist for kotlin_acme and kotlin_stream only); table.rs compares the table units; cpp_service.rs checks that a role has only the operations of its side. Does not exist: Kotlin golden files with role=device or role=host for the two-service cases (the cases two_services_*_device and _host hold C and C++ files only).
4. A mixed-language pair on one table: a C device and a Kotlin host, over UDP on loopback (no hardware), reach names-equal and call every service of the table. Exists: runtime-cpp link/tests/services_cross, for both two-service cases (the transcript of each side shows the session open with the same names count, digests and schema equality; the host takes readings of the topic, calls the unary calls and reads the reply stream with a slow consumer). The reverse pairing exists too: the same directory runs a Kotlin device with a C host (the cases one_package_host and two_packages_host, with the C files of role=host and the Kotlin device of runtime-kotlin link/tests/cross). The same-language pairs are service_e2e.rs (C against C, memory wire), runtime-cpp link/tests/service (C++ against C++) and runtime-kotlin link/tests/services (Kotlin against Kotlin).
5. Outputs identical with the file order swapped, and with the order of the services in a file swapped (link.lock and every generated file). Exists: plugin/tests/order.rs (the order of the files; the order of the services in a file is not tested).
6. The single-service golden files unchanged: every case that exists today stays byte for byte under api=flat, and under api=service a run with one service gives the same ids, digests and link.lock as under api=flat. Exists: the cases that existed before stay byte for byte under api=flat (the golden tests); that a run under api=service gives the same ids, digests and lock as under api=flat is shown by the same lock in the goldens of the cases that have both, and has no test of its own.
7. A subset run refused (12.13.4, rule 1), the run that names the removal in `removed_services` accepted, the imported-only service refused (rule 2), and the wrong `removed_services` (rule 4). Exists: subset_run, subset_run_check, removed_service_ok, removed_service_live, imported_only; the warning for a name with no live entry is in the code (src/model/services.rs) and has no case.
8. The hub refuses services of two runs (a service of another table, by count, by names digest and by schema digest), a service attached twice, `attach` and `tpp_link_hub_on_event` after `fill`, and `fill` with each of `on_message`, `on_request`, `on_item`, `on_ritem`, `on_event` and `user` already set (the config untouched each time). Exists: runtime-cpp link/tests/hub (attach_test.cc and fill_test.cc).
9. Routing: a message and a request reach the owner whatever the order of `attach`; a removed id is UNKNOWN_ID; two streaming services with the same call id open as caller in one and as callee in the other at the same time: each item reaches the right slot. Exists: link/tests/hub (route_test.cc, wire_test.cc). The case of one call id open as caller in one service and as callee in another at the same time is not tested.
10. Events: a lost session gives `ended` once for each open served stream, in every service that holds one, and the application hook sees every event exactly once, last. Exists in link/tests/hub (events_test.cc, wire_test.cc), and in plugin/tests/service_e2e.rs for the cancel and the loss of the session.
11. A duplicate Use or serve fails in C++ and Kotlin: a second `Serve` of a served id returns InvalidArgument and keeps the first handler; a second `serve` throws IllegalArgumentException; a `Use` or `use` with a link of another table fails; a handler table that is too small fails `static_assert` in a compile-fail case. Exists: link/tests/service/refusals_test.cc of runtime-cpp (a handler table that is too small shows in `status()`, there is no compile-fail case) and runtime-kotlin link/tests/services (SetupTest.kt) and link/tests/twoservices. The compile-fail `static_assert` case does not exist.
12. The clashes of 12.4: a proto with the methods PublishReading and OnPublishReading is refused with the first text of 12.13.4 (5), one with ReplyConfigureReporting and ConfigureReporting with the second, one with a method named Attach, Pull and PullSteps, Use (C++), kMaxMessage, two methods of one constant or Kotlin member, or a method of the name of a constant of the table unit with the other texts there; the starter and the Device of 12.11 generate without any of them, in all three languages and in the three roles. Exists: clash_c_methods, clash_c_reserved, clash_cpp_members, cpp_member_clash, clash_constants and clash_table_cpp for the refusals, and the starter and acme cases that generate clean. Does not exist: a case that a proto refused for one role only (the check ignores the role: every case runs with role=both).
13. A wrong pairing: a host generated from another table opens a session, both sides report that the names differ with 0 names agreed (api.md 6.3), the calls answer UNKNOWN_ID and no handler runs; it is not a refusal to open. Exists: C, service_multi.rs (the package b alone against the two packages; the starter alone against the device of two_services_one_package, tests/e2e/service_multi/main_wrong.c: the two sides get EV_NAMES_DIFFER with agreed 0, the calls return UNKNOWN_ID and no handler runs); C++, cpp_services.rs (the starter alone, the package b alone: names differ, `UnknownId` for the calls); Kotlin, link/tests/twoservices (a host with the table of the starter: `Open(namesAgreed = 0, schemasEqual = false)` on both sides, `UnknownId` for a call by a name of the device, and `use` of the services on that link throws). The device of the first mixed case against the host of the second is only an observation in the README of services_cross, not a test.

Tests of the C service layer that run the streams and the kept replies (2026-12-27): plugin/tests/pump_e2e.rs runs a client-stream and a bidi call (Push and Chat of stream_service) in generated C over the memory wire, the BUSY retry of END after CAN_SEND, and a Pull whose deadline passes and reaches `ended` once; plugin/tests/cpp_pump.rs runs Push and Chat through the generated C++ service over the memory wire of runtime-cpp; plugin/tests/twoway_e2e.rs runs the kept replies (12.7); plugin/tests/service_nostream.rs builds the generated C with `TPP_LINK_STREAMING=0`; plugin/tests/c_clash_names.rs checks the names of the generated C against the list of the clash check.

#### 12.13.7 Where the code goes
Each hand-written file is at most 200 lines (tools/check_line_count.sh), each public name has a doc comment, and developer documentation is part of done.
- plugin: `src/model/services.rs` (the checks of 12.13.4 and the per-link values), `src/model/cpp_names.rs` (the C++ names of 12.4), `src/emit/table_c.rs`, `table_cpp.rs`, `table_kotlin.rs`, `table_go.rs` and `table_rust.rs` (the table unit), `src/model/go.rs`, `src/names_go.rs` and `src/emit/go_service*.rs` (the Go target, 12.15), `src/model/rust.rs`, `src/names_rust.rs` and `src/emit/rust_service*.rs` (the Rust target, 12.16), `src/config` (the keys of 2.4); plugin/README.md has the keys, the errors and the table unit.
- runtime-cpp: `link/include/tpp/link_hub.h` and `link/hub/hub.c` with their tests (link/tests/hub); the additions of 12.13.3 to `LinkBase`; docs/api.md has the hub.
- runtime-kotlin: `Link.config` and its test.

### 12.14 The starter on both ends
The starter of 12.2 has a program for each end (2026-12-27). Each folder has its own README, which is the reference for building and running it:

- runtime-cpp `link/examples/starter/README.md`: the C device, as a program for a computer (`starter_device`, UDP on 127.0.0.1) and as an ESP-IDF project for the ESP32-S3 (`esp32s3/`) whose transport is a Kconfig choice, Bluetooth (NimBLE, peripheral) or UDP over Wi-Fi, and in `cpp/` the C++ device with the same two choices. It also has the copies of the files of the plugin's cases starter_device and starter_host (checked by `golden_test.sh`), nanopb's messages for `thermo.proto` (`golden/starter_nanopb/`), a host in C (`starter_host_test`), and the tests `computer_test` (the C device with the C host over UDP) and `cross_test` (the C device with the Kotlin host over UDP), and the same two for C++. Both devices and the C host use nanopb through the adapter of 13.3: `codecs.h` (C: `TPP_LINK_NANOPB_DEFINE`) and `cpp/payload.hpp` (C++: aliases of the messages and `TPP_LINK_NANOPB_CODEC_FOR`). These tests need the nanopb folder and are skipped without it (the starter README says which). The commands from `thermo.proto` to the options file, nanopb's files, the build and the sizes are in [`docs/nanopb.md`](nanopb.md) of this repository.
- runtime-kotlin `link/examples/starter/README.md`: the host in Kotlin, a jar for a computer (`HostMain`), built on the generated Kotlin of the case starter and the protobuf adapter of 13.3, and a Kotlin device for tests only (`src/test`), which the host runs against over a memory pair and over UDP.
- link `examples/starter/README.md`: the proto, `link.yaml` and the commands that generate the files above.

What is not proved: the firmware was compiled and linked and has not run on a board, and the Kotlin host describes the messages with a descriptor written by hand, because the Java that protoc 37.0 writes does not fit protobuf-java 4.36.1 (13.3). `DescriptorDriftTest` in runtime-kotlin compares that descriptor (Schema.kt) with `examples/starter/thermo.binpb`, the descriptor set of the proto, and `tools/check_starter_descriptor.sh` fails when that file is not what protoc 37.0 writes from the proto now (it needs protoc, so it is a script and not a Bazel test). The ESP-IDF build of the starters ran through `build.sh` of the board folder and not through `idf.py` ("Not done yet").

### 12.15 Go
Status: built (2026-12-27); the cases are go_starter, go_starter_device, go_starter_host, go_stream, go_acme, go_two_packages, go_acked and go_topics (a service of topics only, for the imports), the refusals go_no_package, go_names_clash, go_package_clash, go_table_clash and go_keyword_package, and the tests are in "Tests" below. The runtime is runtime-go (the module `github.com/the-protobuf-project/runtime-go/link`, package `link`); the generated code uses only its typed functions (`Publish`, `Subscribe`, `Call`, `Serve`, `CallServerStream`, `OpenClientStream`, `OpenBidiStream`, `ServeServerStream`, `ServeClientStream`, `ServeBidiStream`) and its descriptors `Topic` and `Method`, and holds no protocol logic (12.1 rule 2).

**What the runtime changes.** The codec of runtime-go belongs to the session (`Config.Codecs`, negotiated in SETUP), not to a method, and its typed functions take the payload type as a type argument. So the Go output has no codecs class and no codecs struct (the Topic and Method values of Kotlin over codecs the caller gives): a payload is a Go type, and the codec is one value of the Config. The Config filler of the table unit puts `codec/protobuf` there when the caller gave none; a program with another codec (JSON, CBOR, a test codec) gives its own and the filler leaves it.

**Files.** Under api=service the go target writes one file per service, `DIR/NAME.link.go`, and once for the run the table unit `DIR/NAME.table.go` (12.13.2). It has no flat layer: `api=flat` with the target go is an error ("target go has only the service API"). gofmt -l lists none of the files.

| Key of link.yaml | Default | Meaning |
| --- | --- | --- |
| `services[].go_package` | the proto package with dots as slashes, plus /link (acme/thermo/v1/link; link when there is no package) | the directory of the file below the output root, which is the import path below the module of the application; after a semicolon the package name (`acme/thermo/v1/link;thermolink`), else the last element of the directory. A package name that is a Go keyword is an error |
| `services[].go_name` | the service name as written, in exported spelling | the name of the service type, the prefix of every name the file writes at the top of its package, and with its snake case the file name (Thermometer is thermometer.link.go); an exported identifier |
| `table.go_package` | NAME (table.name, default link) | the directory and package name of the table unit, as above |
| `go_packages` | none | a map from a proto file to the Go package of its messages (`acme/thermo/v1/thermo.proto: example.com/gen/thermo/v1;thermov1`), for a file that has no option go_package |

**Payload types.** A payload is the Go message type of protoc-gen-go, written as a pointer (`*thermov1.PublishReadingRequest`): the import path and the package name are those of the option go_package of the proto file that declares the message, and when the file has none, the value of `go_packages` for the file name. When the file has the option and a key, the option is used and a warning is printed. When there is neither, the run is refused: `acme/thermo/v1/thermo.proto: go: the payload types of this file have no Go package; set option go_package in the proto, or go_packages in link.yaml ("acme/thermo/v1/thermo.proto": "example.com/gen/pkg;name")`. The type name is the message name below its package with nested names joined by an underscore (Outer.Inner is `Outer_Inner`), each in exported spelling. The file imports each package once under the name of its package (a version element joins the one before it: example.com/acme/thermo/v1 is thermov1); a name that the file writes itself (link, context, time, protobuf, a parameter) or another import has already taken gets a number. A payload package that is the package of the file itself is not imported.

**The table unit** (package of table.go_package): `NamesCount`, `NamesDigests`, `SchemaDigest`, `ChannelsNeeded`, `MaxMessage`, `StreamWindowNeeded` and `Retired`, the same numbers as the table units of the other targets, `Config(base link.Config) link.Config` and `Check(l link.Link) error`. `Config` sets the channels to at least ChannelsNeeded, `MaxMessage`, `Names`, `SchemaDigest`, the stream window when the table streams and the base turned streaming off (`link.NoStreaming`), and the protobuf codec when the base has none. `Check` reads `l.Info()` of the open session: `link.ErrNotOpen` before the session is up, `link.ErrUnknownID` when the peer did not agree all NamesCount ids or the schema digests differ. The runtime has no accessor for the Config of a link, so unlike Kotlin's `check` the Go check cannot run in `Use`: it needs the SETUP and tests the table against the peer.

**The service file.** For a service named Thermometer (go_name), for each method M with the type name P = go_name + M: the constants `PID`, `PChannel`, and `PDeadline` (a `time.Duration`, calls and streams) or `PAcknowledged` (an acknowledged topic); the type `Thermometer`, a struct with one field for each member of the role of the run, named exactly after the proto method in exported spelling; `UseThermometer(l link.Link) *Thermometer`, which borrows the link (12.1 rule 1: it never closes it and sends nothing); and the type `P`, the port of the member, with the operations of the roles. A member of a role that has no operation for it is not written (12.4). The operations are the words of the runtime:

| Method (side) | Operation |
| --- | --- |
| topic (publisher) | `Publish(ctx, v *T) error` (acknowledged when the table says so) |
| topic (subscriber) | `Subscribe(ctx) (<-chan *T, error)` |
| call (caller), (callee) | `Call(ctx, q *Q) (*R, error)`; `Serve(h func(ctx, q *Q) (*R, error)) (stop func(), err error)` |
| server stream | `Call(ctx, q *Q) (*link.ServerStream[*R], error)`; `Serve(h func(ctx, q *Q, out *link.Sender[*R]) error) (stop func(), err error)` |
| client stream | `Call(ctx) (*link.ClientStream[*Q, *R], error)`; `Serve(h func(ctx, in *link.Receiver[*Q]) (*R, error)) (stop func(), err error)` |
| bidi stream | `Call(ctx) (*link.BidiStream[*Q, *R], error)`; `Serve(h func(ctx, in *link.Receiver[*Q], out *link.Sender[*R]) error) (stop func(), err error)` |

With role=both a port has both operations, so `thermometer.ConfigureReporting.Call(ctx, q)` and `.Serve(h)` exist in one program, as in Kotlin (12.5). The deadline of a call is the one of ctx, else `PDeadline` (the `Deadline` of the Method), the whole call for a stream. Errors are the runtime's (12.8 below): `*link.StatusError`, `link.ErrNotOpen` and the others, with `errors.Is`. The ports are values holding the link; the service object must not outlive its link (12.1 rule 4).

**Refusals** (nothing is written). Every text names the methods or the services and the key that resolves it:
- Two methods of one service that write one member: `acme.x.v1.S.GetFoo and acme.x.v1.S.Get_foo: both write the Go member GetFoo (the member of the first, the member of the second); rename one of the methods in the proto`. The member is the exported spelling of the method name. Two spellings of one snake case (`getFoo` and `GetFoo`) are refused earlier, by the check of section 3 that every target shares ("PREFIX_NAME: produced by A and B"), so this text is the second line of defence; no case reaches it. A Go keyword is never a member (the first letter is a capital); a keyword is refused where the user chooses the name: a package name (`services[].go_package`, `table.go_package`), and an import alias is never taken from one.
- Two methods whose port type, id constant or other name at the top of the package meet, with the same text (case go_names_clash): `acme.clash.v1.Clash.Foo and acme.clash.v1.Clash.FooID: both write the Go type ClashFooID (the id constant of the first, the port type of the second); rename one of the methods in the proto`.
- Two services that write one name in one package directory, or a service and the table unit: `A and B: both write the Go name ThermometerPublishReadingID in the package acme/a/v1/link; set services[].go_package or services[].go_name for one of them in link.yaml`, and for the table unit `table.go_package or services[].go_package`; two services or the table unit in one directory with two package names.
- A package name that is empty, `_` or a Go keyword (case go_keyword_package): `acme.thermo.v1.Thermometer: go: "func" cannot be a package name; set services[].go_package in link.yaml (a directory, then ";name" for the package name)`.
- A file with no Go package for its messages (above).

**The same numbers.** The ids, channels, deadlines, sizes, names digests and the schema digest are those of the Model: the table of the go target is the table of the other targets, and link.lock does not depend on the target. A test compares the digests and the count of the Go table unit with the Kotlin and the C ones for the starter and the two-services cases.

**Tests.** The golden cases above (gofmt -l on every golden when gofmt is on PATH); `tests/go_vet.rs` runs `go vet` on the goldens in a temporary module that replaces the runtime by LINK_GO_RUNTIME (GOFLAGS=-mod=mod, GOPROXY=off), with stand-in packages for the payloads; `tests/go_e2e.rs` generates a device and a host from one proto and runs a Go program over the memory transport of the runtime: publish and subscribe, call and serve, the three stream shapes, a deadline, a cancel, and two services on one link, with payload types written by hand and the JSON codec of the runtime. Both skip with one line without LINK_GO_RUNTIME and fail under LINK_GO_REQUIRE=1; `tests/go_table.rs` needs neither.

### 12.16 Rust
Status: built (2026-12-28); the cases are rust_starter (and _device, _host), rust_stream, rust_acme, rust_two_packages, rust_acked, rust_topics and rust_paths, the refusals rust_names_clash, rust_package_clash, rust_bad_paths and rust_payload_clash, and the tests are in "Tests" below. What differs from the design: each file starts with `#![allow(dead_code)]`, because a program in a binary crate uses a part of an API and rustc warns about the rest. The runtime is runtime-rs (the package tpp-link, the library `link`, in the folder link/; features `program` and, for the protobuf codec, `protobuf`); the generated code uses only its typed functions (`publish_typed`, `subscribe_typed`, `call_typed`, `serve_typed`, `call_server_stream`, `open_client_stream`, `open_bidi_stream`, `serve_server_stream`, `serve_client_stream`, `serve_bidi_stream`), the descriptors `Topic` and `Method`, the `Link` trait and the `Codec` trait, and holds no protocol logic (12.1 rule 2). Everything is written against `link::program`, `link::codec`, `link::core` and `link::error` by absolute paths (`::link::...`), so a module of the application called link cannot hide it.

**What the runtime changes.** As in Go the codec belongs to the link (`Config.codecs`, the ids of spec 9.1, agreed in SETUP), but unlike Go the typed functions take a codec value, one per call: `Codec<T>` is a trait with one implementation for every payload type (`Prost` for every prost message, the feature `protobuf`), and a service is generic over its codec. So the Rust output has no codec class and no hidden default: `Thermometer::using(&link, Prost)` names the codec once, and every member of the service holds a clone of it. The codec that the application passes and the codec ids of the Config (`config` of the table unit keeps the ids of the base, and puts 1, protobuf, there when the base has none) are the application's to keep equal, as in the other languages; the runtime does not check it.

**Files.** Under api=service the rust target writes one module file per service, `DIR/NAME_link.rs`, and once for the run the table unit `DIR/NAME_table.rs` (12.13.2). It has no flat layer: `api=flat` with the target rust is an error ("target rust has only the service API"). The files are modules and nothing more: the application declares them where it wants (`mod thermometer_link;` in the module of its choice, or `#[path]`), the files refer to each other and to the table by no path, and the only paths that go into the application are those of the payload types (below). `rustfmt --check` (edition 2024, the default style, no rustfmt.toml) lists none of the files of the golden cases; a signature, a call or a bound of a where clause that would be longer than 100 characters is broken by the generator as rustfmt breaks it (one parameter or argument on each line, a bound at its plus signs); the goldens hold the first two and the last one, and other shapes of a very long name are left to cargo fmt.

| Key of link.yaml | Default | Meaning |
| --- | --- | --- |
| `services[].rust_dir` | the proto package with dots as slashes (acme/thermo/v1; empty when there is no package) | the directory of the file of this service below the output root |
| `services[].rust_name` | the service name as written, in the upper camel case of prost-build | the name of the service type, the prefix of the names of its port types, and with its snake case and `_link.rs` the file name; an upper camel identifier that is not `Self` |
| `table.rust_dir` | empty: the output root | the directory of the table unit NAME_table.rs |
| `rust_crate` | `crate` | the path in front of the modules of every payload type that has no entry in rust_paths: `crate::pb`, `my_protos`, `::my_protos`, `super::pb` |
| `rust_paths` | none | a map from a proto package to the Rust module path of its messages (`acme.thermo.v1: crate::gen::thermo`); the path is used as written, nothing is added to it |

**Payload types.** A payload is the Rust message type as prost-build writes it, and the generated file names it by a `use` of its path (the message name, or an `as` name with a number when two payloads or a name of the file itself would meet: Duration is the usual one, which the file may also take from std). The path is made of the module and the type name:
1. The module is `rust_paths` for the proto package of the message when there is an entry, else `rust_crate` followed by one element for each element of the package, each as prost-build writes a module (snake case, a keyword as `r#type`, and `self`, `super`, `crate`, `extern`, `_` with an underscore added). A message without a package has `rust_crate` as its module.
2. A message nested in another is in the module of the outer message (`Outer.Inner` is `outer::Inner`, deeper ones likewise); the type name is the upper camel case of prost-build (a keyword gets an underscore added).
3. The messages of google.protobuf are those of prost-build with its default `prost_types`: `::prost_types::Duration` and the rest of the package, `()` for Empty, and the wrapper messages as the Rust types they stand for (BoolValue bool, BytesValue Vec<u8>, DoubleValue f64, FloatValue f32, Int32Value i32, Int64Value i64, StringValue String, UInt32Value u32, UInt64Value u64). An entry of rust_paths for google.protobuf replaces all of them by that module.
4. A prost-build that was told to move or rename messages (`extern_path` and the like) gives other paths than these: the application states the move in rust_paths.

**The table unit** (the file of table.rust_dir): `NAMES_COUNT`, `NAMES_DIGESTS`, `SCHEMA_DIGEST`, `CHANNELS_NEEDED`, `MAX_MESSAGE`, `STREAM_WINDOW_NEEDED` and `RETIRED`, the same numbers as the table units of the other targets (usize, and u32 for a digest or an id); `config(base: Config) -> Config` and `async fn check(link: &dyn Link) -> Result<(), LinkError>`. `config` sets the channels to at least CHANNELS_NEEDED, `max_message`, `names_count`, `names_digests`, `schema_digest`, the stream window to STREAM_WINDOW_NEEDED when the table streams and the base turned streaming off (`STREAM_WINDOW_OFF`; a window of 0 is the default of the runtime and stays), and the codec list [1] when the base has none. `check` reads `link.info()` of the open session: `LinkError::Core(Error::NotOpen)` before the session is established, `LinkError::Core(Error::UnknownId)` when the peer did not agree all NAMES_COUNT ids or the schema digests differ. As in Go it cannot run in `using`, which is synchronous and has no session yet.

**The service file.** For a service named Thermometer (rust_name), for each method M the names below are made of the snake case of M (as prost-build writes a field: `publish_reading`) in upper case (`PUBLISH_READING`) and of its upper camel case (`PublishReading`):
- the constants `PUBLISH_READING_ID: u32`, `PUBLISH_READING_CHANNEL: usize`, and `PUBLISH_READING_DEADLINE: Duration` (calls and streams) or `PUBLISH_READING_ACKNOWLEDGED: bool` (topics), and the descriptor of the runtime made of them, `PUBLISH_READING_TOPIC: Topic` or `PUBLISH_READING_METHOD: Method`; a program that wants the by-hand version of a member uses these;
- the type `ThermometerPublishReading<C>`, the port of the member: `link: Arc<dyn Link>` and `codec: C`, both private, and the operations of the roles below;
- the type `Thermometer<C>` with one public field for each member, named exactly after the proto method in the snake case above, `publish_reading: ThermometerPublishReading<C>`; and `Thermometer::using(link: &Arc<dyn Link>, codec: C) -> Thermometer<C>` (`C: Clone`), which borrows the link: it keeps a clone of the Arc, never closes the link, opens no transport and sends nothing (12.1 rule 1); the service must not outlive its link in the sense of 12.1 rule 4: a link that was closed answers every operation with `LinkError::Closed`.

A member name that is a keyword of Rust is written as prost-build writes a field of that name: `r#type` (`svc.r#type.call(..)` compiles), and `self`, `super`, `crate`, `Self`, `extern` and `_`, which cannot be raw identifiers, get one underscore added. This is the one change of a name that is not a change of case, as the backtick of Kotlin is (12.4), and a lint-clean method never needs it. It is not a refusal because the member is still named after its method, and a refusal would turn a valid proto into a failed build for a word that the user has to keep; the names of the constants and of the types are upper case and upper camel case and are never keywords. The operations, with Q the request type and R the reply type, and every operation needing `C: Codec<Q>` (and `Codec<R>` for a call) and `C: Clone`:

| Method (side) | Operation |
| --- | --- |
| topic (publisher) | `async fn publish(&self, v: &Q) -> Result<(), LinkError>` (acknowledged when the table says so) |
| topic (subscriber) | `fn subscribe(&self) -> Result<TypedSubscription<Q, C>, LinkError>`; a payload that does not decode is skipped and counted (`dropped()`) |
| call (caller), (callee) | `async fn call(&self, q: &Q) -> Result<R, LinkError>`; `fn serve<F, Fut>(&self, f: F) -> Result<Stop, LinkError>` with `F: Fn(Q) -> Fut` and `Fut: Future<Output = Result<R, Status>>` |
| server stream | `async fn call(&self, q: &Q) -> Result<ServerStream<R, C>, LinkError>`; `serve` with `F: Fn(Q, Sender<R, C>) -> Fut`, `Fut: Future<Output = Result<(), Status>>` |
| client stream | `async fn call(&self) -> Result<ClientStream<Q, R, C>, LinkError>`; `serve` with `F: Fn(Receiver<Q, C>) -> Fut`, `Fut: Future<Output = Result<R, Status>>` |
| bidi stream | `async fn call(&self) -> Result<BidiStream<Q, R, C>, LinkError>`; `serve` with `F: Fn(Receiver<Q, C>, Sender<R, C>) -> Fut`, `Fut: Future<Output = Result<(), Status>>` |

With role=both a port has both operations. The roles write only the operations of their side (12.4); the struct has every member in every role. A call has no deadline parameter, a unary one or a stream: the deadline is `PUBLISH_READING_DEADLINE` of the Method (the whole call, a stream included), where Go takes the deadline of its ctx (12.15) and Kotlin a `timeout` argument (12.5). Dropping a call future or a stream cancels the call (the runtime sends the CANCEL). What a caller does today, exactly, read from the goldens `plugin/tests/cases/rust_stream/golden/acme/stream/v1/pump_link.rs` and `plugin/tests/cases/rust_starter/golden/acme/thermo/v1/thermometer_link.rs` (nothing was run for this paragraph): for a unary call the future that `call` returns is the whole call, so `tokio::time::timeout(d, pump.ping.call(&q))` is a deadline of d for that call. For a streaming call it is not so: `PumpPull::call` (pump_link.rs line 214) returns when the call is open, with the `ServerStream`, and `PumpPush::call` and `PumpChat::call` (lines 185 and 242) the same with a `ClientStream` and a `BidiStream`, so a timeout around that future bounds the opening only, and the stream then runs under the deadline of the Method (`PULL_DEADLINE`, 10000 ms in that golden, the whole call) until its end, unless the caller drops or closes the stream, which cancels the call (the doc comment of `PumpPull::call`). A caller that wants another deadline for the whole of one streaming call does not use the port for it: it keeps the link and the codec that it gave to `using` (the port keeps its own copies private) and calls the function of the runtime by hand with a Method of its own, `call_server_stream(&*link, Method { deadline, ..PULL_METHOD }, codec.clone(), &q).await`, as the author of the Rust starter did with `REPLAY_READINGS_METHOD` of the thermometer golden (line 74; reported by him, his source was not read here); `open_client_stream` and `open_bidi_stream` take the Method the same way (pump_link.rs lines 186 and 243). The names are those the goldens import (`::link::program::Method`, `::link::program::typed::call_server_stream`); `Method` has the three public fields of the constants (`id`, `channel`, `deadline`), and the constants of the file are public for this use. Whether the port should take a deadline for a streaming call is not decided (10.9). The `Stop` that `serve` returns ends the service when it is dropped (the runtime's rule, which the generated documentation repeats): the application keeps it as long as it wants to serve. A second `serve` of one id is `LinkError::AlreadyServed`. Errors are the runtime's (12.8): `LinkError::Status`, `Core`, `Closed`, `Codec`.

**Refusals** (nothing is written). Every text names the methods or the services and the key that resolves it:
- Two methods of one service that write one name in Rust (a member, a port type, a constant): `acme.x.v1.S.HTTPGet and acme.x.v1.S.HttpGet: both write the Rust member http_get (the member of the first, the member of the second); rename one of the methods in the proto`; the same text for a constant (`FOO_ID` of Foo against the `FOO_ID` of a method written `Foo_Id`... that the snake case of prost-build maps to the same) or a type. The check of section 3 that every target shares refuses most of them first; this is the second line of defence.
- Two services that write one file (`A and B: both write the file acme/a/thermometer_link.rs; set services[].rust_dir or services[].rust_name for one of them in link.yaml`), or a service and the table unit, `table.rust_dir or services[].rust_dir`.
- A service name that cannot be a type (`rust_name` is `Self`, or not an upper camel identifier): `link.yaml line N: services[].rust_name must be an upper camel case Rust identifier (a capital, then letters and digits, not Self), found "..."`.
- A `rust_crate` or `rust_paths` value that is not a module path (`link.yaml line N: rust_paths: the value for acme.thermo.v1 must be a Rust module path (identifiers separated by ::, optionally starting with :: or with crate, self or super), found "..."`), and a key of rust_paths that is not a proto package.
- A payload that cannot be named: two messages of one package that become one Rust type (`acme.thermo.v1.Foo_Bar and acme.thermo.v1.FooBar: both are the Rust type FooBar of the module acme::thermo::v1; rename one of the messages in the proto, or name one of the packages in rust_paths`), and a message whose name is made of no letter or digit, which has no Rust name at all (`acme.thermo.v1.__: rust: the message cannot be named`).

**The same numbers.** The ids, channels, deadlines, sizes, names digests and the schema digest are those of the Model: link.lock does not depend on the target. A test compares the digests, the count and the ids of the Rust table unit and service files with those of the Go, Kotlin and C ones for the starter and the two-services cases.

**Tests.** The golden cases rust_starter, rust_starter_device, rust_starter_host, rust_stream, rust_acme (two services, a table named acme), rust_two_packages, rust_acked, rust_topics, rust_paths (rust_crate, rust_paths, nested and well-known payloads) and the refusals rust_names_clash, rust_package_clash, rust_bad_paths, rust_payload_clash; `tests/rust_names.rs` (the spellings and the keys), `tests/rust_table.rs` (rustfmt --check of every golden when rustfmt is on PATH, and the numbers against Go, Kotlin and C), `tests/rust_check.rs` (every golden compiled with `cargo check` against the runtime, with stand-in payload types) and `tests/rust_e2e.rs` (a device and a host generated from one proto and run over the memory transport of the runtime: publish and subscribe, call and serve, the three stream shapes, a deadline, a cancel, and two services on one link; hand-written payload types and a codec of a few lines). The last two skip with one line without LINK_RUST_RUNTIME (the folder of the package tpp-link) and fail under LINK_RUST_REQUIRE=1; they build in a temporary crate with a path dependency on the runtime, the Cargo.lock of the runtime's workspace, `cargo --offline`, and one target directory below the plugin's target folder, so that the runtime compiles once.

### 12.17 Swift
Status: built (2026-12-29); the cases are swift_starter_host, swift_starter_device, swift_stream, swift_topics, swift_two_services, swift_starter_updates_host, swift_bench_host and swift_keyword, and the refusal swift_names_clash. The runtime is runtime-swift (the package product `Link`); the generated code uses only its descriptors (`Topic`, `Method`, `ServerStreamMethod`, `ClientStreamMethod`, `BidiStreamMethod`), the `PayloadCodec` protocol and the functions of the `Link` protocol, and holds no protocol logic (12.1 rule 2).

**What the runtime changes.** As in Kotlin, a codec belongs to a descriptor and the caller gives it, so the generated files name no protobuf library. The payload types are type parameters (`TSetBrightnessRequest`), every one `Sendable`: the application chooses them, for example the messages of swift-protobuf, with one codec for each. Types of the runtime and of the standard library are written with their module (`Link::Topic`, `Swift::Duration`), so an application type called Topic or Duration does not hide them; this needs Swift 6.4.

**Files.** All at the output root, in one module: `STEMLink.swift` for each service and once for the run the table unit `NAMETable.swift` (12.13.2; NAME is the upper camel case of table.name, so `LinkTable.swift`). There is no flat layer: `api=flat` with the target swift is an error. The one key of link.yaml is `services[].swift_name`, the stem: an upper camel case identifier that is not a Swift keyword, by default the service name.

**The table unit** is an enum with `namesCount`, `namesDigests`, `schemaDigest`, `channelsNeeded`, `maxMessage`, `streamWindowNeeded` and `retired`, the same numbers as in the other targets, and two functions. `config(_ base: LinkConfig = LinkConfig())` returns the base with the settings that depend on the table. `check(_ link:)` throws `LinkError.configuration` when the link was made with another table; it reads `link.config`, so it needs no open session.

**The service file.** For a service with the stem Pump:

| Name | What it is |
| --- | --- |
| `PumpLink` | the namespace: `hostToDeviceMaxSize`, `deviceToHostMaxSize`, `streamWindowNeeded`; for each method `pingID`, `pingChannel`, and `pingDeadline` (calls and streams) or, for a topic that is acknowledged, `pingAcknowledged`; and `use(_ link:, codecs:)`, which checks the table and borrows the link |
| `PumpLinkCodecs` | the descriptors, made over one codec for each payload type |
| `PumpPing` | the port of a method, with the operations of the role of the run |
| `PumpService` | one property for each method, named after it with the first letter in lower case. A Swift keyword gets its kind after it: `Default` is `defaultMethod`, a topic `Init` is `initTopic` |

| Method (side) | Operation |
| --- | --- |
| topic (publisher), (subscriber) | `try await s.level(value, acknowledged:)`; `try await s.level.subscribe(buffer:)`, an AsyncSequence |
| call | `try await s.ping(request, timeout:)`; `serve { request, context in reply }` |
| server stream | `try await s.pull(request, timeout:)`, an AsyncSequence; `serve { request, replies, context in }` |
| client stream | `try await s.push(timeout:) { sender in }`, which returns the reply; `serve { items, context in reply }` |
| bidi stream | `try await s.chat(timeout:) { call in }`; `serve { items, replies, context in }` |

`timeout` replaces the default deadline of the method. Cancelling the task cancels the call. `serve` returns a registration; cancel it to stop serving.

**Refusals** (nothing is written): two services that write one file (case swift_names_clash: `both write the file ThermometerLink.swift; set services[].swift_name for one of them in link.yaml`); two names of one service that meet; two payload types of one service with the same short name; a payload above the largest `maxMessage` of the runtime; a `swift_name` that is not an upper camel case identifier.

**Tests.** The golden cases; `tests/swift_config.rs` (the key and the refusals); `tests/swift_e2e.rs` compiles the goldens against runtime-swift at LINK_SWIFT_RUNTIME, in Swift 6 mode with warnings as errors, and runs a host and a device over the memory transport (one SKIPPED line without it, a failure under LINK_SWIFT_REQUIRE=1).

## 13. Payload codecs
Status: 13.1 and 13.2 are built (the interface is in the runtimes, and the generated service API uses it); the Kotlin adapter of 13.3 is built (2026-12-27: runtime-kotlin link/adapters/protobuf, with its tests); the nanopb adapter is built too (2026-12-27: runtime-cpp link/adapters/nanopb, with its README and tests; nanopb was approved that day, 0.4.9.3 tested), and both starter devices use it (12.14, [`nanopb.md`](nanopb.md)). Section 1 puts the encoders and decoders of the payload messages out of scope: this section says what the generated code needs from them, and the two adapters that supply them for the two usual libraries. The codec interface of C and C++ needs nothing from nanopb: it is plain function pointers in C and templates in C++ (13.1). The adapters are optional, each in a folder of its own, and nothing of the core or of the generated code depends on one. The generated code and the core build and are tested without them, with the test codecs of 13.4; the adapter folders have their own tests (13.5).

### 13.1 The interface
The generated code, in each language, needs four things from the codec of each payload type. They exist today in the runtimes; this table is what the generated service API of section 12 relies on and what an adapter must provide. The interface names no library. C passes a `tpp_link_codec`: two plain function pointers (encode into a caller buffer, decode from bytes) and the maximum encoded size, and the generated codecs struct holds the codec id. C++ takes a `CodecFor<T>` specialisation: static `encode` and `decode` functions, an optional `kMaxSize`, and the `Codecs::kId` of the service. Neither includes a nanopb header, and a codec written by hand or on another library fits as well as the adapter does.

| Part | C (tpp_link_codec, link_typed.h) | C++ (CodecFor<T>, codec.hpp) | Kotlin (Codec<T>, Codec.kt) |
| --- | --- | --- | --- |
| Encode into a caller buffer | `int32_t encode(const void *msg, uint8_t *out, uint32_t cap, uint32_t *len)`: TPP_LINK_OK, or a negative code; the buffer is the scratch of the generated wrapper, `NAME_MAX_SIZE` bytes | `static Result<std::size_t> encode(const T&, std::span<std::byte> out)`: the size written, or an error; BufferTooSmall when out is too small (the link then answers TooLarge) | `fun encode(value: T): ByteArray`: the codec allocates (heap of the JVM); a failure is an exception that reaches the caller |
| Decode from bytes | `int32_t decode(const uint8_t *in, uint32_t len, void *msg)`: the generated code zeroes the message first; TPP_LINK_OK or TPP_LINK_E_INVALID_ARGUMENT | `static Result<T> decode(std::span<const std::byte>)`; T is default constructible; InvalidArgument for bad bytes | `fun decode(bytes: ByteArray): T`; throws DecodeFailed (any other exception counts as one) |
| A bound on the encoded size | `uint32_t max_size` of the struct, set by the generated `NAME_CODEC` macro from `NAME_MAX_SIZE`; a scratch smaller than it is BUFFER_TOO_SMALL | none in the interface; the generated `kNameMaxSize` constants are the bound, and an adapter may offer `static constexpr std::size_t kMaxSize` (the nanopb `Codec` does); no generated code reads it, and the check of the bound is the adapter's macro (below) | none (heap); `HOST_TO_DEVICE_MAX_SIZE`, `DEVICE_TO_HOST_MAX_SIZE` and `MAX_MESSAGE` of 7.4 are the constants |
| The codec id of SETUP | field `codec_id` of the generated `thermo_link_codecs` (new, service layer only; `api=flat` has no such field) | `Thermometer::Codecs::kId`, a `tpp::link::Codec` | the generated constant `1` that `config()` writes into `LinkConfig.codecs`: the Kotlin Codec interface does not change in v1 |

The bound exists for every payload type in v1, because an unbounded string, bytes, repeated field or map is an error of the generator (section 3). It is not something an adapter must compute: the generator knows it, writes it, and the check is one way. A codec's own bound (nanopb's `TYPE_size`, when the codec is the nanopb adapter of 13.3) must be greater than or equal to the generated one, so that the struct can hold every message the proto allows (8.2: nanopb's size is equal to ours or larger, never smaller; "less than or equal" would fail for correct input). The scratch is the generated bound, and a message outside the bounds of the proto fails to encode with BUFFER_TOO_SMALL, it never overruns: the adapter encodes into at most `min(cap, MAX_SIZE)` bytes. The generated code checks nothing of this: the generated C++ `Use` has no check of `kMaxSize` and no `static_assert` of it, and the generated C header has none either. The check is the adapter's: `TPP_LINK_NANOPB_CHECK(TYPE, MAX_SIZE)` is a compile-time check (`TPP_LINK_STATIC_ASSERT`) of `TYPE_size >= MAX_SIZE`, which `TPP_LINK_NANOPB_DEFINE` (C) and `TPP_LINK_NANOPB_CODEC_FOR` (C++) write for each message; there is no nanopb_assert parameter of the plugin. A codec of another wire format may have no bound; v1 has none, since link.yaml allows only `codec: protobuf` (section 2.4).

### 13.2 The codec id
The id that travels in SETUP is the entry of the CODECS TLV (section 6: [1] for protobuf; spec.md 9, Payload, codec ids). In v1 it is always TPP_LINK_CODEC_PROTOBUF, 1. The three places of 13.1 keep it next to the codecs, not in the generator, so that the owner of a codec states the wire format it speaks: the table unit (12.13.2) holds the list of codec ids, `tpp_link_hub_fill` puts it into `cfg->codecs`, and `thermo_link_use` refuses a `codecs->codec_id` that differs (TPP_LINK_E_INVALID_ARGUMENT); C++ gives `Codecs::kId` for `Config::codecs` (the application passes it: nothing in runtime-cpp reads `Codecs::kId`, and `Config::codecs` defaults to `{Codec::Protobuf}`, checked 2026-12-27 at runtime-cpp 2e9e4ba); Kotlin keeps it as the constant written by `config()`.

### 13.3 The adapters
Two optional folders, outside the core and outside the generated code, one for each library family. Each has its own BUILD file, its own tests and a README; the application names the one it wants in its own build file. Neither library is vendored in any repository: a build is given the folder of nanopb (`TPP_NANOPB_DIR`, README of the folder) or the protobuf-java artifact. Both folders exist (2026-12-27). nanopb was approved on 2026-12-27 and the starter devices use it (12.14); the examples of 12.11 and the test codecs of 13.4 still write their codecs by hand.

| Folder | For | Library |
| --- | --- | --- |
| `runtime-cpp/link/adapters/nanopb` (built) | C and C++ | nanopb (the .pb.h and .pb.c that its generator writes; zlib licence; 0.4.9.3 tested, commit 93550bb52a62; https://github.com/nanopb/nanopb) |
| `runtime-kotlin/link/adapters/protobuf` (built) | Kotlin | protobuf-java (`com.google.protobuf:protobuf-java:4.36.1`, licence BSD-3-Clause); the functions take any `MessageLite`, so there is no dependency on protobuf-kotlin |

The folders follow the layout of the drivers (link/drivers/<name>): a capability in a folder of its own.

nanopb, C: `include/tpp/link/nanopb.h` (built; the header and the README of the adapter are the reference).

```c
/** Encodes msg into out, at most min(cap, max_size) bytes; sets *len (0 on failure). TPP_LINK_OK, TPP_LINK_E_BUFFER_TOO_SMALL or TPP_LINK_E_INVALID_ARGUMENT. */
static inline int32_t tpp_link_nanopb_encode(const pb_msgdesc_t *fields, const void *msg, uint8_t *out, uint32_t cap, uint32_t max_size, uint32_t *len);
/** Decodes len bytes into a struct of size bytes; TPP_LINK_OK or TPP_LINK_E_INVALID_ARGUMENT (the struct is then all zero). */
static inline int32_t tpp_link_nanopb_decode(const pb_msgdesc_t *fields, size_t size, const uint8_t *in, uint32_t len, void *msg);

/* Defines the static TYPE_link_encode and TYPE_link_decode over nanopb (pb_encode, pb_decode, TYPE_fields) and the check TYPE_size >= MAX_SIZE, see 8.2.
   MAX_SIZE is the generated bound, for example THERMO_LINK_PUBLISH_READING_REQUEST_MAX_SIZE. Write a semicolon after it. */
#define TPP_LINK_NANOPB_DEFINE(TYPE, MAX_SIZE)
/* The compile-time check alone (a compile error when TYPE_size is below MAX_SIZE, or TYPE has callback fields and so no TYPE_size). Write a semicolon after it. */
#define TPP_LINK_NANOPB_CHECK(TYPE, MAX_SIZE)
/* The initialiser of a tpp_link_codec: .encode, .decode, .max_size = MAX_SIZE (designated, in this order). */
#define TPP_LINK_NANOPB_CODEC(TYPE, MAX_SIZE)
```

In the `.c` file that fills the generated codecs struct (the starter's `codecs.h`):

```c
TPP_LINK_NANOPB_DEFINE(acme_thermo_v1_PublishReadingRequest, THERMO_LINK_PUBLISH_READING_REQUEST_MAX_SIZE);   /* one for each payload type */
const thermo_link_codecs k_codecs = {
    .struct_size = sizeof k_codecs, .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .publish_reading_request = TPP_LINK_NANOPB_CODEC(acme_thermo_v1_PublishReadingRequest, THERMO_LINK_PUBLISH_READING_REQUEST_MAX_SIZE),
    /* ... */
};
```

Errors. A failed `pb_encode` is `TPP_LINK_E_BUFFER_TOO_SMALL` (`Status::BufferTooSmall`) when the encoding does not fit in `min(cap, MAX_SIZE)` bytes (the adapter asks `pb_get_encoded_size`, only after a failure, because the stream has no flag for it), and `TPP_LINK_E_INVALID_ARGUMENT` otherwise (a string without its NUL, a NULL). A failed `pb_decode` is `TPP_LINK_E_INVALID_ARGUMENT` (a cut varint, a length past the end, a string or bytes above its array, more items than `max_count`, a wrong wire type); the whole struct is zero then and nothing is written past it. The macros allocate nothing, and the message structs are those of nanopb with the `max_size` and `max_count` options of section 8 (static, no callbacks, `PB_ENABLE_MALLOC` unused).

nanopb, C++: `include/tpp/link/nanopb.hpp` (built).

```cpp
namespace tpp::link::nanopb {
/// The MaxSize that means no bound (a bound of 0 is a bound: a message with no fields).
inline constexpr std::size_t kUnbounded = std::numeric_limits<std::size_t>::max();
/// The CodecFor<Msg> of a nanopb message: Fields is TYPE_fields, MaxSize is the generated bound (not TYPE_size), also the static kMaxSize.
template <class Msg, const pb_msgdesc_t* Fields, std::size_t MaxSize = kUnbounded>
struct Codec {
  static constexpr std::size_t kMaxSize = MaxSize;
  static Result<std::size_t> encode(const Msg& v, std::span<std::byte> out);   // BufferTooSmall when it does not fit in min(out, MaxSize), else InvalidArgument
  static Result<Msg> decode(std::span<const std::byte> in);                     // InvalidArgument for bad bytes
};
}
/// The check of TYPE_size >= MAX_SIZE, and the specialisation of tpp::link::CodecFor<MSG> (MSG is TYPE or its alias). At global scope, with a semicolon.
#define TPP_LINK_NANOPB_CODEC_FOR(MSG, TYPE, MAX_SIZE)
// For example, after the aliases of the types in acme::thermo::v1 (the starter's payload.hpp):
// TPP_LINK_NANOPB_CODEC_FOR(acme::thermo::v1::PublishReadingRequest, acme_thermo_v1_PublishReadingRequest, acme::thermo::v1::link::kPublishReadingRequestMaxSize);
```

The `Codec` checks nothing at compile time; the macro does, through `TPP_LINK_NANOPB_CHECK`. The errors are those of C (`Status::from_c`). The size rule, the tests and how a build gets nanopb are in the README of the folder.

protobuf, Kotlin (built): `src/main/kotlin/dev/tpp/link/adapters/protobuf/ProtoCodec.kt`, package `dev.tpp.link.adapters.protobuf`; its README and KDoc are the reference.

```kotlin
/** The Codec of one protobuf-java message class: encode is toByteArray, decode is the parseFrom of [parser]. maxSize is the generated bound, UNBOUNDED when not checked. */
public fun <T : MessageLite> protoCodec(parser: Parser<T>, defaultInstance: T, maxSize: Int = UNBOUNDED): Codec<T>
/** The same with the parser of the default instance: protoCodec(Reading.getDefaultInstance(), 30). */
public fun <T : MessageLite> protoCodec(defaultInstance: T, maxSize: Int = UNBOUNDED): Codec<T>
```

`maxSize` is the generated bound of the side that sends the type (`HOST_TO_DEVICE_MAX_SIZE` or `DEVICE_TO_HOST_MAX_SIZE` of the generated service object, or `MAX_MESSAGE` of the table), and a negative one is an `IllegalArgumentException`. An encode of a value above the bound throws `IllegalArgumentException` before any byte is made; a decode of bytes that are longer than the bound, or that do not parse, throws `DecodeFailed` that names the type, with the `InvalidProtocolBufferException` as its cause for a parse failure.

The dependency. The artifact is `com.google.protobuf:protobuf-java:4.36.1` (BSD-3-Clause, 1.8 MB), declared in the `MODULE.bazel` of runtime-kotlin as a second `maven.install` (`tpp_protobuf`), so that the first one is resolved as before; its repositories are `~/.m2/repository` first and Maven Central. Nothing is vendored, and a build that does not name `//link/adapters/protobuf` never sees it. The version is the one that is on the machine: protoc 37.0 writes Java for the runtime 4.37.0 (its generated code checks the runtime version and does not compile against 4.36.1), and 4.37.0 is not on this machine. So the Java of protoc 37.0 is not used here. The tests of the adapter use message classes that protobuf-java itself holds (`Duration`, `Empty`, the wrappers), and the starter's Kotlin host (12.14) uses `DynamicMessage` with a descriptor written by hand (`Schema.kt`). With generated classes, its codecs would be five `protoCodec(Reading.getDefaultInstance(), bound)` lines: the move to protobuf-java 4.37.0 and generated classes is prepared and waits for the jar (2026-12-27). `DescriptorDriftTest` (12.14) keeps the hand-written descriptor equal to `examples/starter/thermo.binpb` until then.

### 13.4 The core and the generated service API compile without an adapter
- The core of both runtimes, and tpp/link_typed.h, include no payload library.
- The generated C header includes the header of the payload types (`c_include`, section 2.3), which may come from nanopb, from Buffers or from hand-written structs; it calls no function of any of them. The generated C++ header does the same and names the types fully qualified. The generated Kotlin file imports no payload class (7.4).
- The service API of section 12 needs, from the application, one codec per payload type: the `tpp_link_codec` values of the codecs struct (any functions, hand-written ones included), a `CodecFor<T>` specialisation, or a `Codec<T>`. The adapters are one way to write them in a line. The generated code and the core build and are tested without any adapter, with these test codecs: the golden C and C++ files compile against stand-in payload headers with no library behind them (tests/compile.rs); the end-to-end test of C runs on tests/e2e/standin_codecs.h (protobuf codecs of the thermometer messages written by hand, in the shape of `tpp_link_codec`); the end-to-end test of C++ runs on the hand-written `CodecFor<T>` specialisations of tests/e2e/cpp_main.cc; the end-to-end test of runtime-kotlin uses hand-written codecs. The cases of 12.13.6 use the same test codecs.
- A build that names an adapter folder takes its library; a build that does not, never sees it.

### 13.5 Tests
The Kotlin adapter has its own tests (`bazelisk test //link/adapters/protobuf/...` in runtime-kotlin: round trips, the bytes equal to the library alone, the bound, bad bytes). The nanopb adapter has its own (`bazelisk test //link/adapters/nanopb/...` in runtime-cpp, with `TPP_NANOPB_DIR` set; asan and ubsan pass): round trips of the messages of its test proto and of the starter through the adapter and through nanopb alone, the byte equality of the two and of both with `protoc --encode`, a decode of bad bytes (a cut varint, a length past the end, a string or bytes above its array, too many items, a wrong wire type: `INVALID_ARGUMENT`, the struct zero, a guard behind it untouched), an encode into a buffer one byte short and a message above its bound (`BUFFER_TOO_SMALL`), and the bound test: a nanopb size **below** the generated bound must fail to compile (`negative_test`, in C and C++: a bound one above `TYPE_size`, an .options file that is too small, a message with callback fields). A nanopb size above the bound is correct and compiles (8.2). `no_alloc_test` reads the undefined symbols of the library. A machine without the folder skips them with a message that names nanopb, its licence and the source (`skipped_test`); it does not download it, and CI checks nanopb out at a commit and fails when the tests would be skipped. The tests of the core and of the plugin never build an adapter.

## 14. The docs target
Status: not implemented yet (2026-12-27). A fourth output for the parameter `target` (section 2.3): `target=docs`, or joined with the others, `target=c+cpp+docs`. It writes one Markdown page for each service. The page is for the people who use the service; it holds what the model knows and the words of the proto author, and nothing else.

### 14.1 Rules
1. Deterministic: the same input gives the same bytes. No date, no time, no version of the plugin, no absolute path, no host name; LF line ends, one LF at the end, no trailing space, no tab; every list in the order of this section; the same under protoc, buf and kiln (the test of 9.4 compares them).
2. No invented text. The page has headings and table captions that are fixed words of this section, numbers and names from the model, and the leading comments of the proto, copied. A member that has no leading comment gets no description: no sentence is made from its name, no placeholder is written, and the plugin prints a warning (14.4).
3. The comment of the service and the comment of each member are copied verbatim: the lines of the leading comment as protoc stores them (`leading_comments`), with the one space that follows `//` removed from each line when it is there, and nothing else: no trimming, no joining, no wrapping, no escaping. A comment is Markdown as its author wrote it. Detached comments, trailing comments and the comments of messages and fields are not read.
4. The page has the same content for every `role`: it shows both sides.
5. A member is listed when its entry is live. A removed entry is named once, in the line of removed ids.
6. The table cells hold only names, numbers and fixed words; a comment never goes into a cell, so a bar in a comment cannot break a table.

### 14.2 File naming
One file for each service, under the output root: the proto package with each dot a slash, then the service name as written, then `.md`. For `acme.thermo.v1.Thermometer`: `acme/thermo/v1/Thermometer.md`. A service of a file with no package: `Thermometer.md`. The path does not depend on the name of the proto file, so moving a service to another file does not move its page, and two services of one run never share a page (the full name of a service is unique). The Kotlin file of the same service is `acme/thermo/v1/link/ThermometerLink.kt` and the others are `thermo.link.*`: nothing collides.

### 14.3 The page
Sections, in this order, with these headings: the title (`# ` and the full name of the service); the comment of the service, when it has one; `## Link table`; `## Members` and, when an entry was removed, the line `Removed ids, never reused: ` with the ids and names in id order, each as `ID (NAME)`, joined with a comma and a space and ended by a full stop; `## Roles`; `## Descriptions`, with a `###` heading for each live member in the order of the table that has a comment, and the comment under it (the section is not written when no member has one); `## Messages`, with a `###` heading for each message that a live member names, in the order of first use (the request type, then the reply type, member by member), each once, the line `At most N bytes encoded.` (the size of section 8), and a table of its fields in the order of the proto, a message with no fields having no table. `google.protobuf.Empty` has no section; its place in a cell is `-`. The reply of a topic, `google.protobuf.Empty` or a message with no fields (10.7), is never sent: it has no section and its cell is `-`. A message that a live member reaches only through a field (Reading, google.protobuf.Duration) has no section either (14.6.6).

With several services in one run (12.13) the row of `## Link table` is that of the whole table, the same on every page of the run: the entries of every service (removed ones included), the digests of the link and the largest payload of the table. `## Members` lists the members of this service only, and the line of removed ids lists only the removed entries whose name starts with the full name of this service and a dot; an entry of a service that was removed on purpose is on no page.

Cell rules. Kind is the word of the lock (topic, call, client_stream, server_stream, bidi_stream). Direction is `device to host` or `host to device`. Delivery is `best effort` or `acknowledged`. Deadline is `N ms` for a call or a stream, `-` for a topic. A request or reply type is its full name; a stream is written `stream of FULLNAME` in the column of the side that streams. Type is the type string of 5.4 (int32, sint32, ...); for a message or an enum it is the full name of the type. Cardinality is singular, optional, repeated or map (5.4). Roles, from the table of 12.4: topic `publishes` and `subscribes`, call of any shape `serves` and `calls`, each under the side that does it. Digests are `0x` and eight lower-case hex digits, as in the headers.

The exact page of the Thermometer of the starter (12.2) in the run of 12.11: two services, one table, so the row of `## Link table` is that of the whole table (four entries, no removed one, so no `Removed ids` line). The page has the three shapes. The numbers are those of 12.2 and 12.11, computed by hand; the golden files will confirm them. The golden file is this text, byte for byte:

```markdown
<!-- GENERATED by protoc-gen-link. DO NOT EDIT. Source: acme/thermo/v1/thermo.proto -->
# acme.thermo.v1.Thermometer

A thermometer on a device. The device measures and publishes readings, keeps the last ones, and the host sets how
often it reports. Over Link the three methods are one topic (PublishReading, device to host), one call
(ConfigureReporting, host to device) and one server stream (ReplayReadings, host to device); link.yaml says which.
The google.api.http bindings exist for the API rules only: nothing serves HTTP.

## Link table

| Entries | Names digest | Schema digest | Channels needed | Largest payload |
| --- | --- | --- | --- | --- |
| 4 | 0xe9f70a35 | 0x8addc968 | 4 | 30 bytes |

## Members

| Name | Kind | Id | Channel | Direction | Delivery | Deadline | Request | Reply |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ConfigureReporting | call | 32 | 2 | host to device | acknowledged | 2000 ms | acme.thermo.v1.ConfigureReportingRequest | acme.thermo.v1.ConfigureReportingResponse |
| PublishReading | topic | 33 | 1 | device to host | best effort | - | acme.thermo.v1.PublishReadingRequest | - |
| ReplayReadings | server_stream | 34 | 3 | host to device | acknowledged | 10000 ms | acme.thermo.v1.ReplayReadingsRequest | stream of acme.thermo.v1.ReplayReadingsResponse |

## Roles

| Name | Device | Host |
| --- | --- | --- |
| ConfigureReporting | serves | calls |
| PublishReading | publishes | subscribes |
| ReplayReadings | serves | calls |

## Descriptions

### ConfigureReporting

Sets how often the device publishes a reading.

### PublishReading

Publishes one temperature reading. The device sends it; the host gets no answer.

### ReplayReadings

Sends the last stored readings, oldest first, one message each.

## Messages

### acme.thermo.v1.ConfigureReportingRequest

At most 24 bytes encoded.

| Field | Number | Type | Cardinality |
| --- | --- | --- | --- |
| interval | 1 | google.protobuf.Duration | optional |

### acme.thermo.v1.ConfigureReportingResponse

At most 24 bytes encoded.

| Field | Number | Type | Cardinality |
| --- | --- | --- | --- |
| interval | 1 | google.protobuf.Duration | optional |

### acme.thermo.v1.PublishReadingRequest

At most 30 bytes encoded.

| Field | Number | Type | Cardinality |
| --- | --- | --- | --- |
| reading | 1 | acme.thermo.v1.Reading | optional |

### acme.thermo.v1.ReplayReadingsRequest

At most 2 bytes encoded.

| Field | Number | Type | Cardinality |
| --- | --- | --- | --- |
| count | 1 | int32 | singular |

### acme.thermo.v1.ReplayReadingsResponse

At most 30 bytes encoded.

| Field | Number | Type | Cardinality |
| --- | --- | --- | --- |
| reading | 1 | acme.thermo.v1.Reading | optional |
```

The topic row has `-` in the Reply column although the proto names PublishReadingResponse: a topic has no reply on the wire, so its reply, Empty or a message with no fields, is not shown and has no section (the reply is still in the lock and in the schema digest, 5.1, 5.4). The stream row has `stream of` in the column of the side that streams.

### 14.4 Warnings
Stderr only, never in the page, in the form of the other warnings of section 3, once for each case, the service first and then the members in the order of the table. A removed entry is not warned about.

```text
protoc-gen-link: warning: acme.thermo.v1.Thermometer has no leading comment: its page has no description
protoc-gen-link: warning: acme.thermo.v1.Thermometer.Debug has no leading comment: its page has no description of it
```

### 14.5 Tests
Like the other targets (section 9.4):
- Golden: a new case starter_docs takes the proto and the link.yaml of examples/starter and the Device proto of 12.11 (one run, two services), with `docs` in its params, and holds the page above in golden/acme/thermo/v1/Thermometer.md and the page of Device in golden/acme/device/v1/Device.md; its stderr stays empty (the comments exist). The case needs streaming (12.3) for ReplayReadings, so it is added with it; until then its twin without that method, with its own numbers, holds the Members, Roles and Messages tables. The cases that exist today (tests/cases/thermometer and the others) get no `docs` parameter and keep their goldens and their older names. A new case docs_nocomment has a service with no comment on the service and on one method, and holds the two warnings of 14.4 in its golden/stderr.txt and a page with no `## Descriptions` heading for the member. A case with one method of each shape (after 12.3 is built) holds the kind words and the `stream of` cells: the starter is that case.
- Determinism and compilers: the cases run twice and with the cache off, and under protoc and kiln, as the others; the pages are byte equal.
- Verbatim: a test reads the leading comments of the proto of each case (its own small reader of the descriptor, not the one of the plugin) and checks that each appears in the page, line by line, after the one-space rule; and that no page has a line that begins with a slash or holds a date.
- Lint of the pages is not part of the plugin; the pages are plain Markdown tables and headings.
- The layout: one source file, plugin/src/emit/docs.rs, of at most 200 lines like the others; the sizes, kinds and roles come from the Model and nothing is computed again. The Model needs one more thing, the leading comments of services and methods in full (it keeps only the first sentence today, in the field doc); the contract target is not changed by this.

### 14.6 Open choices
| No | Choice | Rejected alternative |
| --- | --- | --- |
| 14.6.1 | One page for each service, named from the package and the service | NAME.link.md as for c and cpp: that rule gives a file of a proto for one service and a directory plus the service name for several, so the page of a service would move when another service joined its file |
| 14.6.2 | The comment is copied minus the one space after the comment marker | Byte for byte with the space: a Markdown viewer shows a leading space as a code block after four of them and the golden file would hold the odd space of every author |
| 14.6.3 | Only the leading comments of the service and of the methods are read | Also the comments of messages and fields: a field table with descriptions needs a rule for bounds and for options that the plugin does not have |
| 14.6.4 | The page is the same for every role | A page for each role: the readers of a service need both sides, and the role view is a table |
| 14.6.5 | A missing comment is a warning, never an error | An error: the plugin would refuse a proto that the c target accepts |
| 14.6.6 | A message that a member reaches only through a field (Reading, google.protobuf.Duration) has no section | A section for every reachable message: the page of the starter would then describe Reading, which a reader needs; it costs a rule for the order and for the well-known types. Open: it may still be wanted |

## Not done yet (2026-12-27)
What is design only, and what has no test, after the work of 2026-12-27. Everything else in sections 2 to 13 is built and has golden files or tests; each item names where its design is.
- The docs target (section 14): no code. `target=docs` is refused as an unknown target, and the case starter_docs of 14.7 does not exist.
- The nanopb adapter (runtime-cpp link/adapters/nanopb, 13.3 and 13.5) is built and used by both starter devices; what it still lacks is in the points below. The Kotlin adapter (runtime-kotlin link/adapters/protobuf) is built; its dependency is protobuf-java 4.36.1, because the Java of protoc 37.0 needs 4.37.0, which is not on this machine (the move to 4.37.0 and generated classes is prepared and waits for the jar, 2026-12-27).
- nanopb's stack use in `pb_encode` and `pb_decode` is not measured: the stack budget of spec.md section 13 covers the core only.
- Only nanopb 0.4.9.3 was tested (the adapter refuses a folder that is not 0.4; other 0.4 versions are untested).
- The ESP-IDF build of the two starters ran through `build.sh` of the board folder, not through `idf.py`.
- The size of a build without streaming has no budget and no guard: only the build with streaming is held to 24,576 bytes (spec.md section 13).
- Rust gives the caller no call id either (the row "The caller learns the call id" of 12.8): the `Stream` of runtime-rs and the typed streams show none. A unary handler of runtime-rs is not told when its caller cancels or its deadline passes, and its task is not stopped (route.rs `reply_when_done`; tests/e2e/rust, the check cancel); the handlers of streams are told (`ended()`). Both are in runtime-rs, not in the generator.
- Go gives the caller no call id either (the row "The caller learns the call id" of 12.8): `Call` and the stream types of runtime-go show none; a handler of runtime-go that takes the untyped `link.Request` has `CallID`, which the generated code does not use.
- Kotlin gives the caller no call id: a call is cancelled by cancelling its coroutine, and `invoke` and the flows show no id (the row "The caller learns the call id" of 12.8). The C++ cells that were open (a sender told when it can send again, failing with OK) are built: runtime-cpp `Step::Ready` and `ready()` (commits fba31e1 and 8754045, docs in 36a0ced) and runtime-kotlin 5ad7e73.
- A Kotlin handler cannot tell a cancel from a deadline: `Served.cancel` cancels the coroutine of the call for CALL_CANCELLED and CALL_EXPIRED alike (the row "A served handler learns why its call ended" of 12.8), where C and C++ give the status. The smallest change for each of the two is in 12.8.
- Open points of the Kotlin layer, the only cells of the parity table in 12.8 that are not built (the C++ cells that were open, the sender told when it can send again and failing with OK, are built: runtime-cpp `Step::Ready` and `ready()`, commits 8754045 and fba31e1; the same for Kotlin failing with OK, runtime-kotlin 5ad7e73): Kotlin gives the caller no call id (a call is cancelled by cancelling its coroutine, and nothing shows its id), and a Kotlin handler cannot tell a cancel from a deadline (`Served.cancel` cancels the coroutine of the call for CALL_CANCELLED and CALL_EXPIRED alike, with the same message), where C and C++ give the reason (the `ended` step and `Step::Ended` with `in.status`). The smallest change for each is in 12.8.
  - One observation that is not explained: in the C++ stream tests (plugin/tests/cpp_pump.rs) a hand-written send loop after a cancel stayed at WouldBlock for 5000 ms, while the shared Drive helper of the test did the same at once. The cause was not found; it may be the test and not the generator.
- C: the generated poll consumes every item that a handler took, at once (12.9), and the target has no way to delay the consume of an item, as C++ has with `in.keep()`. A service that must give the credit back later, as the updates upload does (the credit follows the flash write, docs/updates/transfer.md section 3), has to take the count of the slot to itself: runtime-cpp updates/service/service.c has a node first in the hub that sets to zero the private field `taken` of the generated slot of the method and calls `tpp_link_consume` itself. That ties the service to a private field of the generated service, and it was found by building the device (2026-12-28). Open, not decided: a way for a C item step to say "taken, consume later" and a public call to consume it. No plugin change is made.
- Tests that do not exist:
  - Go: a program for the Go target against a real device (the end to end test uses the memory transport of runtime-go and hand-written payload types); generated payload types (`.pb.go` of protoc-gen-go) are not compiled with the goldens, only stand-in packages (go vet) and the JSON codec of the runtime (end to end), so the protobuf codec of `Config` is not run with a generated message here; `Check` of the table unit is run once, over the memory transport, by the end to end test.
  - Rust: a program for the Rust target against a real device (the end to end test uses the memory transport of runtime-rs, hand-written payload types and a codec of a few lines); generated prost types and the `Prost` codec are not compiled with the goldens, only stand-in types (tests/rust_check.rs: `extern crate self as NAME` stands for the crate of a path that starts with `::`), so the protobuf codec of the config is not run with a prost message here; a where bound that is longer than 100 characters is broken at its plus signs, which rustfmt does, but no golden has a name that long; the member names that are keywords (`r#type`, `self_`) are in the goldens of rust_paths and compiled by tests/rust_check.rs, not used in the end to end program.
  - Kotlin golden files with role=device and role=host for the two-service cases (two_services_one_package and two_services_two_packages): their _device and _host cases hold C and C++ files only.
  - A compile-fail case for the `static_assert` on `Limits::handlers` (12.13.6 item 11): a handler table that is too small is reported by `status()` and tested there.
  - The order of the services inside one file (12.13.6 item 5), and one call id open as caller in one service and as callee in another at the same time (item 9).
  - The Kotlin program of 12.11 against the protobuf-java classes: the shared Codecs.kt has not been compiled.
  - The lines of 12.11 that connect with UDP (`udp::Connect`, `tpp_link_udp_connect`, `Udp.connect`) were not compiled or run as written; the tests of the programs run them over a wire in memory, and the mixed test of services_cross uses UDP with the connect code of its own programs.
  - The board firmware of the starter (runtime-cpp link/examples/starter/esp32s3, Bluetooth or UDP) has been compiled and linked, and has not run on hardware.
