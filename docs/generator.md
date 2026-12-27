# protoc-gen-link: generator design

Status: built in plugin/ (see plugin/README.md); where the first pass and this document differed, this document now states the rule the code implements. Names with the prefix tpp_link_ and the namespace tpp::link are provisional; api.md owns them. Digest bytes are exact: the numbers of 5.3 and 5.4 are the golden values of the plugin's digest unit tests. Sections 12 to 14 are design only: not implemented yet (2026-12-27); section 12.13 says what the plugin does today for several services and what is new.

## 1. Scope and non-goals
protoc-gen-link reads one or more proto services and writes typed Link code: an id table, typed publish and call functions, handler types, buffer sizes, and digests of the table and of the payload schemas. It also owns link.lock, the file that fixes ids.

| In scope | Not in scope |
| --- | --- |
| Id table with names, kinds, directions, channels | Message encoders and decoders. Buffers or nanopb make them; generated code calls them through the Codec interface |
| Typed C and C++ wrappers over the runtime API | Any runtime logic: the runtimes never import generated code |
| link.lock assignment and check | The nanopb .options file (Buffers will own it, proposal 0029) |
| Prefix digests and schema digest | Streaming methods (an error today; section 12.3 replaces the error, not implemented yet) |
| contract target: the resolved Model as JSON | Kotlin message classes and codecs: the Kotlin target takes the codecs from the caller (section 7.4) |

Independence rule: every runtime stays usable by hand. A table of ids, written by hand, with one constant digest, must work. The generator removes typing and mistakes; it adds no feature the runtime needs.

Implementation: Rust, edition 2024, stable, in link/plugin, with no dependencies at all (a wire reader, a JSON reader, a YAML subset and SHA-256 are written by hand, so the plugin runs under protoc, buf and kiln on the request alone; the kiln-abi crate is not used). Builds with Bazel (rules_rust) and cargo. No source file is longer than 200 lines.

## 2. Input
### 2.1 From the request
| Read | Used for |
| --- | --- |
| Services and methods (IR service.methods, in file order) | one candidate per method; full name = package.Service.Method |
| Method input and output names | payload types; both must resolve to messages |
| Method client_streaming and server_streaming | any true value is an error today (section 3); section 12.3 maps the two flags to the kinds client_stream, server_stream and bidi_stream (not implemented yet) |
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
| target | c, cpp, contract, kotlin; several targets are joined with + (target=c+cpp+contract+kotlin). docs (section 14) is not implemented yet | required |
| api | flat, service: the service API of section 12 in each target (not implemented yet (2026-12-27)); flat is the output of 7.2 to 7.4, byte for byte, the lower layer that the service API is built on | flat today; service for a target once the golden tests of its service output pass (below) |
| config | path of link.yaml | none (defaults of 2.4) |
| lock | path of link.lock | link.lock next to config, else none |
| lock_mode | update, check | update |
| facts | path of a kiln facts file, or context (2.2) | none |
| role | device, host, both | both |
| c_include | include line for the nanopb or Buffers header of the payload types, per file, as proto=header pairs | derived: foo/bar.proto becomes foo/bar.pb.h |

The default of api. The service API is the default in every language once the golden tests of that language's service output pass (section 9.4): c, cpp and kotlin switch one by one, each in a change that moves the default and its golden files together. api=flat stays available as the lower layer: it is the output of section 7, which the service API calls, and hand-written code and the independence rule of section 1 use it. Nothing is released yet, so sections 12 to 14 show one way, the service API, and this paragraph is the one place that says how the default is reached: until the golden tests of a language exist, the plugin still writes the flat API for that language by default, and a run that wants the service API says api=service (not implemented yet (2026-12-27)). An explicit api=flat or api=service applies to every target of the run.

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
| services[].file_stem | path without extension | with one service in the run: the proto file path without .proto; with several: the directory of its file plus the service name as written (section 7) | NAME of the files NAME.link.h, NAME.link.c and NAME.link.hpp of this service. Needed only when two services of a run would write the same file (12.13.4). Not implemented yet (2026-12-27) |
| table.name | snake_case identifier | link | the name of the table unit of a run (12.13.2): the files NAME.table.h, NAME.table.c and NAME.table.hpp in the root of the output, the C prefix NAME_table, the C++ namespace NAME_table, the Kotlin package NAME and the object of the upper camel case of NAME plus Table. Not implemented yet (2026-12-27) |
| table.c_prefix | identifier | NAME_table | prefix of every C symbol of the table unit; its upper case is the prefix of its macros. Not implemented yet (2026-12-27) |
| table.cpp_namespace | a::b | NAME_table | namespace of the C++ table unit. Not implemented yet (2026-12-27) |
| table.kotlin_package | a.b.c | NAME | package of the Kotlin table unit and its directory; a segment must not be a Kotlin keyword. Not implemented yet (2026-12-27) |
| table.kotlin_name | identifier | the upper camel case of NAME plus Table (LinkTable) | name of the Kotlin object and of the file NAME.kt of the table unit; must not be a Kotlin keyword. Not implemented yet (2026-12-27) |
| removed_services | list of service full names | empty | the services that were removed from the application on purpose: without them in this list, a run that would leave a service with no live entry is refused (12.13.4). Not implemented yet (2026-12-27) |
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

The keys table, services[].file_stem and removed_services are for a run with several services (12.13): the first names the table unit of the run, the second resolves two services that would write one file, the third names a removal. Not implemented yet (2026-12-27); the plugin refuses all three keys today as unknown keys.

```yaml
table:
  name: acme          # files acme.table.h, acme.table.c, acme.table.hpp; C prefix acme_table; Kotlin acme/AcmeTable.kt
removed_services:
  - acme.legacy.v1.OldSensor   # this service is gone on purpose: its live lock entries become removed
```

Without link.yaml: every unary method is a call on channel 2, acknowledged, host_to_device, deadline 5000 ms; nothing is a topic. A topic method must have google.protobuf.Empty as its output (the payload is the input); otherwise it is an error.

**The default of a method that returns google.protobuf.Empty.** Without a rule that says otherwise such a method is a call, acknowledged, host to device (the rule above). For a sensor reading that is the wrong direction, so the generator keeps the default and warns, once per method, on stderr (never in an output file): the message names the method by its full name, says that it became an acknowledged call from host to device, and shows the lines that make it a topic from device to host:

```text
protoc-gen-link: warning: acme.thermo.v1.Thermometer.Reading returns google.protobuf.Empty and no rule of link.yaml names it: it became an acknowledged call, host to device. To make it a topic from device to host, add this to link.yaml:
methods:
  - match: "acme.thermo.v1.Thermometer.Reading"
    kind: topic
    direction: device_to_host
To keep the call and silence this warning, name it in a rule with kind: call.
```

A rule whose `match` is the full name of the method, with no wildcard, silences the warning whatever it says (kind: topic, kind: call, or only a deadline): the author has looked at the method. A glob rule does not: it also matches methods nobody looked at, so `match: "a.b.Svc.R*"` with `kind: call` still warns for each Empty-returning method it catches; a glob with `kind: topic` or `kind: skip` makes the method no call, so there is nothing to warn about. A method that returns a real message is never warned about.

## 3. The resolved Model
Built once in model/. Targets only spell names. Every default and every check is here.

| Level | Field | Content |
| --- | --- | --- |
| Model | services | in the order of the files to generate sorted by path, the services of a file in file order |
| | entries | all lock entries in position order, live and removed |
| | digests | d(0..n), schema digest, as u32 and hex |
| | warnings | never in output |
| | channels_needed | highest channel used + 1 |
| | table | the per-link values of the run, one for the whole run: the name of the table unit (2.4), n, d(0..n), the schema digest, channels_needed, stream_window_needed (1 when any live item streams, else 0), the largest payload of the table, the removed ids, and the sum of the handlers the services need (12.13.2). Not implemented yet (2026-12-27): today the model holds these numbers and every service file repeats them |
| | facts | kiln.facts.v1 when facts were given, else none |
| Service | full_name, name (snake_case), package, file, doc | |
| | c_prefix, cpp_namespace, file_stem | defaults of 2.4 (file_stem: not implemented yet (2026-12-27)) |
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
| Streaming method (today; section 12.3 replaces this row) | acme.thermo.v1.Thermometer.Watch: streaming methods are not supported by Link v1 (server_streaming); use a topic with a unary method or mark it kind: skip |
| Topic with a real response | acme.thermo.v1.Thermometer.Reading: a topic must return google.protobuf.Empty, found acme.thermo.v1.Ack |
| Unbounded string, bytes, repeated or map | acme/thermo/v1/thermo.proto: acme.thermo.v1.Reading.label: string has no bound; add (buf.validate.field).string.max_len |
| Payload too large | acme.thermo.v1.Snapshot: needs at most 1100 bytes, max_message is 1024; used by acme.thermo.v1.Thermometer.Get, acme.thermo.v1.Thermometer.Put |
| Recursive message | acme/thermo/v1/thermo.proto: acme.thermo.v1.Node: message contains itself through field child; a bound cannot be computed |
| Best effort call | acme.thermo.v1.Thermometer.SetInterval: a call must be acknowledged (link.yaml line 14) |
| Channel out of range | acme.thermo.v1.Thermometer.Reading: channel 16 is not in 1..15 (channel 0 is Link's control channel) |
| Deadline out of range | acme.thermo.v1.Thermometer.SetInterval: deadline_ms 0 is not in 1..2097151 |
| Two methods, same C name | thermo_link_set_interval: produced by acme.thermo.v1.Thermometer.SetInterval and acme.thermo.v1.Thermometer.SetInterval2 |
| The set of services of a run (new; not implemented yet (2026-12-27)) | two services with one C prefix, macro prefix, file stem, Kotlin file or C++ name; a service whose live lock entries would all become removed; a service with live lock entries whose file is only imported; a wrong removed_services. The conditions and the exact texts are in 12.13.4 |
| Unknown key in link.yaml | link.yaml line 9: unknown key "chanel" in methods[1] |
| Rule needs a missing method | link.yaml line 12: renamed_from "acme.thermo.v1.Thermometer.Old": no live lock entry has this name |
| Lock errors | see 4.2 |

Warnings (stderr only): a rule that matched nothing; a channel above the default runtime channel count (4), with the constant channels_needed in the output so a build can check it; a kind change, or a change of the input or output type, of an existing name (4.2).

How the errors are reported. One run collects all its errors and stops before it writes any file. They go into the error member of the CodeGeneratorResponse, one per line, in this order: methods in file order (streaming, topic output, delivery, channel, deadline), then sizes (max_message, unbounded fields, recursion), then C name collisions, then the lock. The errors about the set of services (12.13.4; not implemented yet (2026-12-27)) take their place there: the clashes with the C name collisions, the removals with the lock. protoc prints the text after "--link_out: "; kiln shows the plugin's text. The texts of the table are the exact texts, with two details: size errors of fields and messages begin with the proto file name and ": ", and the best-effort call error ends with " (link.yaml line N)" only when a rule matched. The max_message check reads the largest encoded size of the input message of every live item and of the output message of every call (a topic's Empty has size 0), without a length prefix, and fails when it is above max_message; a message that is too large is reported once, with the methods that use it, in file order, after "; used by " (for example "needs at most 1100 bytes, max_message is 1024; used by acme.thermo.v1.Thermometer.Get, acme.thermo.v1.Thermometer.Put").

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
| Several services | the entries of every service of the run are in the one list of one lock; the new entries of a run are appended sorted by full name across all services, so the result does not depend on the order of the files or of the services. The service of an entry is its name without the last dot segment. The plugin does this today (12.13.1); a run that would leave a service with no live entry is refused unless link.yaml names the removal (12.13.4, not implemented yet (2026-12-27)) |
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

Output names. NAME is chosen per service. When the run has one service, NAME is the path of its proto file without .proto (acme/thermo/v1/thermo). When the run has several services, in one file or in several, each service has NAME = the directory of its file plus the service name as written (acme/thermo/v1/Thermometer), so no two of them share a file. The contract target writes one file for the whole run, with every service in it: NAME.link.json of the one service, or link.link.json in the root of the output when there are several. link.lock is a further output in update mode, in the root of the output (9.2); in check mode no lock is written.

The table unit. Under api=service (2.3) a run also writes the table unit once, with one service or many: link.table.h and link.table.c for c, link.table.hpp for cpp, and the object LinkTable (in the package NAME, file NAME/LinkTable.kt) for kotlin, where NAME is table.name of link.yaml, default link (2.4). It holds the numbers of the whole link: the count, the names digest, the prefix digests, the schema digest, the channels needed, the retired ids. Section 12.13.2 has the files. Not implemented yet (2026-12-27). Under api=flat the files of 7.2 to 7.4 stay as they are, byte for byte, and each one holds these numbers itself.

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

Generated NAME.link.h (shortened; the golden file holds the whole text):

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

Generated NAME.link.hpp (shortened, from the golden file):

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
| NAMELinkCodecs class | one type parameter T plus the message name and one constructor parameter MESSAGEcodec per payload type of the service (the same set as the C codec struct: each input and each call reply, google.protobuf.Empty included); one val per item in lower camel case: Topic<T> or Method<Q, R>. A name that is a Kotlin keyword gets Topic or Method after it (objectMethod). The class is not emitted for a service with no items |

Size of a file. A service gets its own file, and a file grows by about 13 lines for each call, so a service of more than about 10 methods gives a file above 200 lines (the thermometer: 99 lines for two). The limit of 200 lines is for hand-written files; the generator does not split one service over several files. A list of digests that does not fit in 110 characters is written one number per line.

Roles. The parameter role changes nothing in this flat object: a Topic or a Method serves the side that publishes, calls, subscribes or serves; the Kotlin runtime decides by which function it is given to. The service class of section 12.5 does use it.

Not emitted, and why:
| Not emitted | Why |
| --- | --- |
| Message classes and codecs | out of scope for every target (section 1). The file names no payload class and imports none, so it compiles without protobuf-kotlin; the caller passes a Codec for each type, and the generated class infers the types from them. This also means the Kotlin file has no kotlin_include: nothing to import |
| A subscribe, serve or call wrapper per method | not in this file: the extensions of dev.tpp.link already take the Topic and Method values. The service object of 12.5 is that wrapper, made of generic classes of the runtime and not copied into each file (not implemented yet) |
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

Boundary: the generator computes the size to size the Link buffers. It does not write nanopb options and does not include the nanopb headers except through c_include for the type names. Nanopb needs max_size and max_count in a .options file to make its structs static. Buffers will derive that file from the same bounds (proposal 0029); until Buffers has the target, the example keeps a hand-written .options file with a header comment saying that it is hand-written and must match the proto bounds. A static assertion in the generated C (_Static_assert(acme_thermo_v1_Reading_size <= THERMO_LINK_READING_MAX_SIZE, "...")) is written when the parameter nanopb_assert=1 is set, so a wrong .options file fails at compile time. (Open decision 10.3.)

## 9. How it runs
### 9.1 Under kiln, protoc and buf
| Runner | Call | Input source |
| --- | --- | --- |
| kiln | kiln --emit=link=out -C link.target=c -C link.config=link.yaml -C link.lock=link.lock proto | the Context rides in the request (field 536870911) |
| protoc | protoc --link_out=out --link_opt=target=c,lock=link.lock proto/thermo.proto | the kiln-abi helper runs kiln on the descriptor set from stdin and reads the Context; kiln must be on PATH |
| buf | a buf.gen.yaml plugin entry with opt: target=c,... | same as protoc |

The -C form is NAME.KEY=VALUE, repeatable, as kiln --help and the kiln README ("Generating code") give it; kiln's docs/plugins.md does not say how parameters reach a plugin (its tests only show a params file holding the parameter string), so how several -C values are joined into the request parameter is not documented; kiln 0.3.0 joins them with commas (observed), which is why targets are joined with + (2.3). Pin the kiln release in CI and the kiln-abi crate to the same version (the kiln must be new enough for stdin input and plugin-context). Set KILN_PLUGIN_CACHE=off in tests. The README says that kiln is required for protoc and buf users. Crate choices (YAML, SHA-256) under Bazel are open.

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
| Bazel | rust_binary protoc-gen-link and rust_test over the same sources, crate_universe pinned lock, rules_rust 0.76.2, dependency @tpp_kiln.abi//rust:kiln_abi. kiln plugin test accepts BUILD.bazel only with a C binary, so under Bazel the golden tests run as rust_test with data = glob of testdata; kiln plugin test stays a Cargo and CI job. A genrule or macro link_generate wraps the plugin: lock as a declared input, generated files as outputs, check mode as a test |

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
| Service API (not implemented yet (2026-12-27)) | cases with api=service in their params, generated for c, cpp and kotlin, with golden files of their own; they compile and lint like the flat ones; the switch of the default in 2.3 waits for them. The tests for several services are listed in 12.13.6 |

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

Targets build text with plain string writers split by section; no template engine (kiln-abi has none), so each emitter file stays small and a change shows in the golden diff.

## 10. Open decisions
| No | Decision | Proposal |
| --- | --- | --- |
| 10.1 | Streaming methods: allow server streaming as a topic marker? | no: the three shapes are calls with kinds of their own (12.3, not implemented yet); the plugin still refuses them today (section 3) |
| 10.2 | Schema digest in link.lock? | no: a field change would force a lock change on every proto edit; the digest is visible in the generated header diff |
| 10.3 | Who writes nanopb options | Buffers (0029); until then hand-written, with the assertion of section 8 |
| 10.4 | Longest common prefix search in the handshake | not in v1; costs a second SETUP round |
| 10.5 | One lock per run covers all services of the run; per-service locks? | one lock per run, and all services of one application that share a link are generated in one run over all their protos, with one link.yaml and one link.lock (12.13.1); a project with several links (several device protocols) uses one run, one link.yaml and one lock for each link, and two table names when both tables are in one program |
| 10.6 | Runtime names (tpp_link_*, tpp::link, codec struct, tpp_link_publish_msg, tpp_link_reply_msg) | api.md decides; generated code follows |
| 10.7 | A topic is written as a unary method returning google.protobuf.Empty | yes in v1, because link.yaml marks it with kind: topic and the proto stays plain; alternative: events as messages, proposal 0024, where a topic would not need a fake response type |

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

The listed cases are protos that exist to break rules, and the reason of each is one line in tests/not_linted.txt, the only place that explains them. They fall in three groups: shapes the AIP rules refuse and the generator must handle (every scalar type in bounds, Empty replies and empty messages, RPC names such as Set or Object in the kotlin_* cases); the thermometer family (thermometer, thermometer_facts, the lock_*, facts_*, removed and rename cases), which keeps a topic with a google.protobuf.Empty reply because that is the generator contract (a topic must return Empty, 10.7) and uint32 fields for the bounds, so it cannot pass without changing what it tests; and the two edition 2024 cases, which kiln v0.4.5 cannot lint cleanly (it does not compile the FeatureSet extension in an edition 2024 file, "mismatched types"; protoc does). No rule is turned off for a real proto: when the contract stops needing Empty replies for topics (10.7, proposal 0024), the thermometer family moves out of the list.

## 12. Service API
Status: not implemented yet (2026-12-27). This section is a design. Nothing in it exists in plugin/ or in the runtimes; what is built is the flat output of section 7. Where this section says "the runtime" it means a small addition to runtime-cpp or runtime-kotlin that is also not implemented yet; each addition is named in 12.5 to 12.7.

The flat output of section 7 is a set of constants and functions: the application passes the link, the codecs, the ids and the channel to each call. This section designs one object per service on top of it. The application writes `thermometer.reading.publish(r)` and no id appears in its code.

### 12.1 Rules
1. One factory per service, named Use (Kotlin `use`, C++ `Use`, C `thermo_link_use`). It borrows the link, as Use does in api.md 1.4: the service never owns the link, never closes it, never opens a transport, and never sends a byte by itself. There is no Connect on a service: Connect opens and owns, and that is what the drivers do.
2. The service object is made from the flat constants of section 7 (ids, channels, deadlines, sizes) and from the typed layer of the runtime (Topic, Method, the three streaming descriptors, Incoming, Reply, StreamReply, the Kotlin flows). The generated code holds no protocol logic. The by-hand version is the same member written with the runtime's own Topic and Method: the independence rule of section 1 holds.
3. A member exists for each live method, named from the proto method (12.4). Which operations a member has depends on its kind and on the parameter role (12.4): the operations of the other side do not exist, so a wrong call does not compile.
4. Lifetime. A service object must not outlive its link. Dropping it does nothing to the link (in C++ a closed Connection ends it too). What it installed on the link (handlers, a subscription) stays until the link ends; C++ and C have no call that removes a handler, and Kotlin returns the Job of `serve` to cancel.
5. Memory. Kotlin uses the heap of the JVM as the runtime does. C and C++ allocate nothing: 12.6 and 12.7 say where each handler and each open call is stored and who supplies that storage.
6. Roles do not change the wire. Both sides of a link may be generated with different roles, in different languages, from the same proto and the same link.lock.

### 12.2 The example service
The thermometer of 7.1 and of tests/cases/thermometer, with one streaming method added: the host asks for the last stored readings and the device streams them. The method History is a server stream (one request, a reply stream). Comments are as in the golden proto.

```proto
// A thermometer on a device.
service Thermometer {
  // Publishes a temperature reading. The device sends it.
  rpc Reading(.acme.thermo.v1.Reading) returns (google.protobuf.Empty);
  // Sets the reporting interval.
  rpc SetInterval(SetIntervalRequest) returns (SetIntervalResponse) {
    option idempotency_level = IDEMPOTENT;
  }
  // Sends the last stored readings, oldest first.
  rpc History(HistoryRequest) returns (stream Reading);
}
message HistoryRequest {
  uint32 count = 1 [(buf.validate.field).uint32 = {gte: 1, lte: 60}];
}
```

link.yaml: the rules of section 2.4 for Reading and SetInterval (kind topic; deadline_ms 2000) and one more for History. A streaming method is a call: its default is the call default, and a stream should have a channel of its own (spec.md 7.7), so:

```yaml
  - match: "acme.thermo.v1.Thermometer.History"
    channel: 3
    deadline_ms: 10000      # covers the whole call, the stream included (spec.md 7.7)
```

The lock of 4.1 gets one appended entry. The hash and the digest are computed as in section 5 with the creation text 35|server_stream|acme.thermo.v1.Thermometer.History|acme.thermo.v1.HistoryRequest|acme.thermo.v1.Reading (computed with the commands that reproduce the numbers of 5.3 and the schema digest of 5.4):

```yaml
  - id: 35
    kind: server_stream
    name: acme.thermo.v1.Thermometer.History
    input: acme.thermo.v1.HistoryRequest
    output: acme.thermo.v1.Reading
    hash: da2dd659
    digest: e8838b2b
```

| id | Member | Kind | Channel | Direction | Request | Reply |
| --- | --- | --- | --- | --- | --- | --- |
| 32 | Reading | topic | 1 | device to host | Reading | none |
| 33 | SetInterval | call | 2 | host to device | SetIntervalRequest | SetIntervalResponse |
| 34 | (removed: Reset) | | | | | |
| 35 | History | server_stream | 3 | host to device | HistoryRequest | a stream of Reading |

The numbers that change in the generated files: n = 4, d(4) = 0x2b8b83e8 (bytes e8838b2b), the schema digest 0xdadb94ae (bytes ae94dbda, from the canonical text of 5.4 with the added message HistoryRequest), channels needed 4. HistoryRequest is at most 2 bytes. Every other number is that of 7.2 to 7.4.

### 12.3 Method shapes in the model
Today the plugin refuses a streaming method (section 3). This section replaces that error. The model gets three more kinds; the shape is decided by the two flags of the method and by nothing else:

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
6. The error that exists only with streams takes the place of the streaming error in the order of section 3 (first): "acme.thermo.v1.Thermometer.History: a streaming method cannot be a topic".

### 12.4 Members and roles
The direction of an item (section 2.4) says who publishes, or who calls. The parameter role (device, host, both; default both) says which side this file is for. A member has the operations of its side, and with role=both of both sides:

| Kind | Direction | role=device | role=host | role=both |
| --- | --- | --- | --- | --- |
| topic | device_to_host | publish | subscribe | publish and subscribe |
| topic | host_to_device | subscribe | publish | publish and subscribe |
| call, client_stream, server_stream, bidi_stream | host_to_device | serve | call | call and serve |
| call, client_stream, server_stream, bidi_stream | device_to_host | call | serve | call and serve |

A member that a role has no operation for is not emitted at all for that role (no accessor, no property). The constants of section 7, the digests and the table are always complete: every role has the whole table, because the names digest covers all of it. The role also decides the limits that the service needs on the link (12.6, 12.7): a side that serves needs handler entries, and a side that calls or serves a stream needs a window.

Names of a member, for the method `SetInterval` (name as written) of the service Thermometer:

| Language | Member | Operations |
| --- | --- | --- |
| Kotlin | property `setInterval` of the service object (a keyword gets Method or Topic after it, as in 7.4) | `invoke` (so `setInterval(request)`), `serve`, `publish`, `subscribe` |
| C++ | accessor `SetInterval()` of the service object | `Call`, `Serve`, `Publish`, `Subscribe` |
| C | functions `thermo_link_call_set_interval`, `thermo_link_serve_set_interval`, `thermo_link_publish_reading`, `thermo_link_subscribe_reading` | one function each |

In C++ the operation `Call` has the name of the type `tpp::link::Call`. Inside a generated port class a member function named Call that returns `Result<Call>` changes the meaning of Call, and GCC rejects it. So the return types of the ports are written qualified: `tpp::link::Call`, `tpp::link::RequestStreamCall<...>` (12.6). The same holds for the generated code of the service class, which writes every type of the runtime with its namespace.

### 12.5 Kotlin
Not implemented yet (2026-12-27). Runtime addition: package dev.tpp.link.ports in runtime-kotlin, one small class for each pair of shape and side. Each wraps a Link and a descriptor of the runtime (Topic, Method, ClientStreamMethod, ServerStreamMethod, BidiStreamMethod) and calls the typed functions that exist (`publish`, `subscribe`, `call`, `serve`, `callStream`). They hold no state of their own.

| Class (both sides: the same name ending in Port) | Operation |
| --- | --- |
| `TopicPublisher<T>` | `suspend fun publish(value: T)` (acknowledged when the table says so) |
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

A class with Port at the end (`UnaryPort`, `TopicPort`, ...) is the class of both sides and has the operations of both. The generated file gets, for the example, with role=both (shortened; each public name has its KDoc, as now):

```kotlin
public object ThermometerLink {
    // the constants of 7.4, and for the new method:
    public const val HISTORY_ID: Int = 35
    public const val HISTORY_CHANNEL: Int = 3
    public const val HISTORY_DEADLINE_MS: Int = 10000
    public const val STREAM_WINDOW_NEEDED: Int = 1          // 0 when no live method streams

    // config(base) as in 7.4, and streamWindow = maxOf(base.streamWindow, STREAM_WINDOW_NEEDED) when it is 1

    public fun <TReading : Any, TSetIntervalRequest : Any, TSetIntervalResponse : Any, THistoryRequest : Any> use(
        link: Link,
        codecs: ThermometerLinkCodecs<TReading, TSetIntervalRequest, TSetIntervalResponse, THistoryRequest>,
    ): ThermometerService<TReading, TSetIntervalRequest, TSetIntervalResponse, THistoryRequest> =
        ThermometerService(link, codecs)
}

// ThermometerLinkCodecs gains the val history: ServerStreamMethod<THistoryRequest, TReading>, built with the reading codec for the items.

public class ThermometerService<TReading : Any, TSetIntervalRequest : Any, TSetIntervalResponse : Any, THistoryRequest : Any>(
    link: Link,
    codecs: ThermometerLinkCodecs<TReading, TSetIntervalRequest, TSetIntervalResponse, THistoryRequest>,
) {
    public val reading: TopicPort<TReading> = TopicPort(link, codecs.reading)
    public val setInterval: UnaryPort<TSetIntervalRequest, TSetIntervalResponse> =
        UnaryPort(link, codecs.setInterval, ThermometerLink.SET_INTERVAL_DEADLINE_MS.milliseconds)
    public val history: ServerStreamPort<THistoryRequest, TReading> =
        ServerStreamPort(link, codecs.history, ThermometerLink.HISTORY_DEADLINE_MS.milliseconds)
}
```

With role=device the three properties have the types `TopicPublisher<TReading>`, `UnaryCallee<..>` and `ServerStreamCallee<..>`; with role=host `TopicSubscriber<TReading>`, `UnaryCaller<..>` and `ServerStreamCaller<..>`. `use` does nothing with the link but remember it; it does not call `serve`. An acknowledged topic passes its flag to the publisher (`NAME_ACKNOWLEDGED` of 7.4).

Credit and consume: the runtime layer, and nothing in the generated code. A flow of the caller is cold; a send suspends while the peer has no room; an item counts as consumed when its collector has taken it, so a slow collector holds the sender back (TypedStreams.kt). The generated file never calls `consume` and never sets a window; it raises `streamWindow` of the config to 1 only so that the link can stream.

### 12.6 C++
Not implemented yet (2026-12-27). Runtime addition: `tpp/link/cpp/ports.hpp` in runtime-cpp, with the templates `TopicPublisher<T>`, `TopicSubscriber<T>`, `TopicPort<T>`, `UnaryCaller<Req, Rep>`, `UnaryCallee<Req, Rep>`, `ClientStreamCaller<Item, Rep>`, `ServerStreamCaller<Req, Item>`, `BidiStreamCaller<ReqItem, RepItem>` and the same four ending in Callee, and the Port forms of both sides. Each is a value of two words (the link and a descriptor of the flat layer: `kReading`, `kSetInterval`, ...). It calls the member functions of LinkBase that exist: `publish`, `on`, `call`, `serve` and the streaming overloads of 5.1 of api.md.

The generated header gets, for the example and role=both (shortened; each name has its doc comment):

```cpp
namespace acme::thermo::v1::link {
// the constants of 7.3, and for the new method:
inline constexpr tpp::link::ReplyStreamMethod<::acme::thermo::v1::HistoryRequest, ::acme::thermo::v1::Reading> kHistory{.id = 35, .channel = 3};
inline constexpr std::chrono::milliseconds kHistoryDeadline{10000};
inline constexpr std::uint32_t kStreamWindowNeeded = 1;

/// The payload codecs of Thermometer: a witness, no data (13.1).
struct ThermometerCodecs { static constexpr tpp::link::Codec kId = tpp::link::Codec::Protobuf; };

/// The service Thermometer on a link that the caller owns.
class Thermometer {
 public:
  using Codecs = ThermometerCodecs;
  /// Handler table entries this service takes on the link: the handlers it installs and the ids it retires.
  static constexpr std::uint32_t kHandlersNeeded = 4;     // role=both: 1 subscribe + 2 serve + 1 retired
  /// True when limits are enough: channels, max_message, handlers, stream_window.
  static constexpr bool Fits(const tpp::link::Limits& limits);
  [[nodiscard]] static Thermometer Use(tpp::link::LinkBase& link, const Codecs& codecs);                     // a Link<Limits>, or *connection
  template <class Handle> [[nodiscard]] static Thermometer Use(const Handle& link, const Codecs& codecs);   // a Connection: takes its operator->
  tpp::link::Status status() const;            // Ok, or why Use failed; every member then answers it
  tpp::link::TopicPort<::acme::thermo::v1::Reading> Reading() const;
  tpp::link::UnaryPort<::acme::thermo::v1::SetIntervalRequest, ::acme::thermo::v1::SetIntervalResponse> SetInterval() const;
  tpp::link::ServerStreamPort<::acme::thermo::v1::HistoryRequest, ::acme::thermo::v1::Reading> History() const;
};
}  // namespace acme::thermo::v1::link
```

The payload types are written fully qualified, as in 7.3, because a member may have the name of its message (Reading). The operations of the ports, for a callable `f` stored as in api.md 5.1 (trivially copyable, at most four pointers, checked at compile time) and `now` in milliseconds; the optional last argument of each `Call` is the deadline, `std::chrono::milliseconds`, default the `kXDeadline` of the member:

| Shape | Caller | Callee |
| --- | --- | --- |
| topic | `Status Publish(const T&, now)`; `Status Publish(const T&, now, done)` for an acknowledged topic | `Status Subscribe(f)` with f(const T&) |
| unary | `Result<tpp::link::Call> Call(const Req&, done, now)` with done(const Outcome<Rep>&) | `Status Serve(f)` with f(const Req&, Reply<Rep>) |
| client_stream | `Result<tpp::link::RequestStreamCall<Item>> Call(done, now)`; the handle has `send` and `end` | `Status Serve(f)` with f(Incoming<Item>&, Reply<Rep>) |
| server_stream | `Result<tpp::link::Call> Call(const Req&, items, done, now)` with items(Incoming<Item>&) and done(Rpc) | `Status Serve(f)` with f(Incoming<Req>&, StreamReply<Item>) |
| bidi_stream | `Result<tpp::link::RequestStreamCall<ReqItem>> Call(items, done, now)` | `Status Serve(f)` with f(Incoming<ReqItem>&, StreamReply<RepItem>) |

Each is the call of LinkBase of the same name with the descriptor filled in; the callable types and the Step, keep and Busy rules are those of api.md 5.1, Streaming calls in C++. Both `Use` overloads are `[[nodiscard]]`: the object that Use returns carries the status of the claim of its handlers (`status()`), and a program that drops it never learns that the table was too small. The return types of the ports are written qualified because a member function named Call, with `Call` as its return type, changes the meaning of the name, and GCC rejects it (12.4).

Ended. A served stream must learn that its call ended without it. Step gets one more value, `Step::Ended`, after `Failed`: the handler of a served stream (all three shapes) is run with it once, with `in.status` the Rpc that ended the call: `Cancelled` (the caller cancelled), `DeadlineExceeded` (the deadline of the call passed) or `Unavailable` (the session was lost). It is run only for a call that the handler did not end itself (an accepted `finish()`, `fail()` or reply is the end it already knows), it is the last step of the call, and the handler frees what it kept for the call: the StreamReply, the position, any item it holds with `keep()`. After it, `send`, `finish` and `fail` of the StreamReply return NotFound, and a handler treats NotFound from any of them as the end of the call too (the second signal, for a copy of the StreamReply that lives outside the handler's state). Without this step a handler that keeps a flag such as "a replay is active" never clears it for a cancelled call, and refuses every later request with Busy.

Requirement on the runtime, not implemented yet: `Step::Ended` in types.hpp; `LinkBase::stream_event` runs the handler with it, before it releases the slot, for Ev::CallCancelled (status Cancelled), Ev::CallExpired (DeadlineExceeded) and, for every served stream still open, Ev::Lost (Unavailable). Today stream_event only releases the slot (base_stream.hpp) and the enum stops at Failed. api.md 5.1 gets the step when the runtime does.

Where the storage is, and who supplies it. The service object holds only a pointer to the LinkBase (taken from the Connection, when one was given): one word, no handler, no call. The Connection is in link/drivers/conn, not in tpp/link.hpp, so the generated header does not include it; a closed Connection ends the service, as a destroyed link does. Everything else is in the link, whose size the application fixed in its Limits:
- A handler (`Subscribe`, `Serve`) is one entry of the handler table, `Limits::handlers`. The service needs `Thermometer::kHandlersNeeded` of them: one for each topic it subscribes, one for each method it serves, and one for each retired id. `Use` retires the ids of `kRetired` (api.md 5.1, retire), so it takes those entries at once and `status()` says when the table is too small; `Subscribe` and `Serve` return the status of the claim.
- A call in flight is an entry of the table of results awaited: `Limits::max_calls` and, for an acknowledged publish, `Limits::tx_slots` (the formula of link_bytes in link.hpp). A stream in flight takes one of the two slots for each max_calls entry (stream_table.hpp).
- `Fits(limits)` is constexpr, so `static_assert(Thermometer::Fits(kLimits))` checks at compile time that `channels` ≥ `kChannelsNeeded`, `max_message` ≥ the largest payload of the role, `handlers` ≥ `kHandlersNeeded` and `stream_window` ≥ `kStreamWindowNeeded`.
- The Config of the link is the application's, as in api.md 1.2: the generated constants (`kTableSize`, `kNamesDigest`, `kPrefixDigests`, `kSchemaDigest`) go into it. The service does not build it.


Credit and consume: the runtime layer (api.md 5.1). A handler that returns Ok for an item has taken it, and `LinkBase::receive` consumes it as soon as the core has counted it; `in.keep()` defers it; the generated header does not call `consume`.

### 12.7 C
Not implemented yet (2026-12-27). No heap. A new parameter `api` (`flat` or `service`, default `flat`) chooses the C layer; `api=flat`, the default, writes exactly the output of 7.2, byte for byte, so existing code and the golden files of the flat layer stay valid. The default stays `flat` until the service layer has golden tests of its own (section 9.4); the switch of the default to `service` is a later change, announced here before it is made, and a run that wants the service layer says `api=service` until then. Under `api=service` the C names that the new shape needs replace the flat ones that have the same name:

| Flat name (7.2) | Under api=service |
| --- | --- |
| `thermo_link_publish_reading(tpp_link*, codecs*, msg, now)` | same name, first argument the service: `thermo_link_publish_reading(&thermometer, &reading, now)` |
| `thermo_link_call_set_interval(tpp_link*, codecs*, req, deadline, on_result, user, &call_id, now)` | same name: `thermo_link_call_set_interval(&thermometer, &request, on_reply, user, now)` |
| `thermo_link_handlers`, `thermo_link_on_message`, `thermo_link_on_request` | replaced by the service object and `thermo_link_attach`; the dispatch functions keep their names and take the service as `user` |
| `thermo_link_reply_set_interval(cx, status, rep, now)`, `thermo_link_call_ctx` | unchanged: a served call's context already names the link and the codecs |
| macros, digests, `thermo_link_prefix_digests`, `thermo_link_fill_config`, `thermo_link_codecs` and its CODEC macros | unchanged (the codecs struct gets one field, `codec_id`, 13.2) |

Why replace and not keep both: C has no overloading, and the required shape uses the flat names. The lower layer is not lost: `tpp_link_publish_msg`, `tpp_link_call_msg` and `tpp_link_reply_msg` of link_typed.h do what the old wrappers did in one line, and the new functions are thin calls to them.

The service object is caller storage, defined in the header so that it can be a static, and zero before `attach`. Its fields are private: the link, the codecs, one handler pointer and one user pointer for each member that the role receives, the hook for events (below), and an array of slots, `THERMO_LINK_SLOTS` long (`#ifndef` in the header, default 8, two tables of the default max_calls of 4). A slot holds one open call of this side, and it is keyed by two values together: the side (caller, for a call this side issued; callee, for a call it serves) and the call id. The two call tables of the core number their calls separately, so the same call id can be open at once as an issued call and as a served call, and an item carries only its call id and no method id (`tpp_link_item`): a search by call id alone could find the slot of the other side. The generated `on_item` (an ITEM reaches a callee) looks up (callee, call id), `on_ritem` (an RITEM reaches a caller) looks up (caller, call id), the slot names the member, and `thermo_link_poll` hands the side of the slot to `tpp_link_consume`. A slot holds, for a call issued, its done function and its user; for a stream, also the member and the number of items the handler has taken but not yet consumed. A service with no call and no stream member has no slots. When no slot is free, a call returns `TPP_LINK_E_WOULD_BLOCK` and a served stream's REQUEST is answered BUSY (the peer sends it again). A slot is freed when the done function has run, when the call ends, and at the loss of the session.

Setup takes two steps, because tpp_link_config holds the callbacks and the core copies it at init:

```c
/* GENERATED (api=service, role=both) */
int32_t thermo_link_attach(tpp_link_config *cfg, thermo_link *svc);   /* before connect: the numbers of fill_config, codecs = {PROTOBUF}, the callbacks
                                                                         (on_message, on_request, and for streams on_item, on_ritem, on_event), cfg->user = svc,
                                                                         stream_window raised to 1 when the service streams. INVALID_ARGUMENT, and cfg
                                                                         untouched, for a NULL or when cfg already has an on_message, on_request, on_item,
                                                                         on_ritem or user: the link already has a service or a handler of the application */
int32_t thermo_link_use(thermo_link *svc, tpp_link *link, const thermo_link_codecs *codecs);   /* after connect: remembers both; INVALID_ARGUMENT for a NULL
                                                                         or a codec_id other than TPP_LINK_CODEC_PROTOBUF; nothing is sent */
int32_t thermo_link_poll(thermo_link *svc, uint64_t now_ms);          /* streams only: after every tpp_link_conn_step; non-zero when it consumed or retried something (12.9) */
```

One service per link, and it fails loudly. A second `thermo_link_attach` on the same config finds `user` and the callbacks set by the first and returns INVALID_ARGUMENT, so two services on one link are refused at the start and never lose messages silently. The updates capability will need more than one service on one link (the updater next to the application's own service). This design does not solve that, and it must be solved before the updates capability is built: 12.12.14 names the alternative that was not designed.

The members, with role=both. Types are those of the payload header; `done` functions get the status of the call (TPP_LINK_STATUS_*, 0 is OK) and the decoded reply, which is valid until the function returns and is NULL unless the status is 0:

| Member | Function |
| --- | --- |
| topic | `int32_t thermo_link_publish_reading(thermo_link*, const Reading *m, uint64_t now)`; `int32_t thermo_link_subscribe_reading(thermo_link*, int32_t (*fn)(void *user, const Reading *m), void *user)` |
| unary, caller | `int32_t thermo_link_call_set_interval(thermo_link*, const Req *req, void (*done)(void *user, int32_t status, const Rep *rep), void *user, uint64_t now)` (default deadline) |
| unary, callee | `int32_t thermo_link_serve_set_interval(thermo_link*, int32_t (*fn)(void *user, const thermo_link_call_ctx *cx, const Req *req), void *user)`; answer with `thermo_link_reply_set_interval` |
| server_stream, caller | `thermo_link_call_history(thermo_link*, const Req *req, int32_t (*on_item)(void *user, uint32_t call_id, const Item *item), void (*done)(void *user, int32_t status), void *user, uint32_t *call_id, uint64_t now)` (call_id may be NULL) |
| server_stream, callee | `thermo_link_serve_history(thermo_link*, const thermo_link_history_steps *steps, void *user)`; the steps are `start(user, cx, req)`, `failed(user, cx, status)` (optional) and `ended(user, cx, status)` (optional; below); then `thermo_link_send_history(cx, &item, now)` for each item and `thermo_link_finish_history(cx, status, now)` for the REPLY (status 0 sends no payload) |
| client_stream, caller | `thermo_link_call_calibrate(thermo_link*, done(user, status, rep), user, uint32_t *call_id, now)`, then `thermo_link_send_calibrate(thermo_link*, call_id, &item, now)` and `thermo_link_end_calibrate(thermo_link*, call_id, now)` |
| client_stream, callee | steps `start`, `item(user, cx, const Item*)`, `end(user, cx)`, `failed`, `ended`; the handler answers `end` with `thermo_link_reply_calibrate(cx, status, &rep, now)` |
| bidi_stream, caller | `thermo_link_call_tune(thermo_link*, on_item, done(user, status), user, uint32_t *call_id, now)`, `thermo_link_send_tune`, `thermo_link_end_tune` |
| bidi_stream, callee | steps as client_stream (`ended` included), and `thermo_link_send_tune(cx, ...)` for each reply item and `thermo_link_finish_tune(cx, status, now)` |

(Return type int32_t where none is written. Calibrate and Tune are not in the example proto; they stand for a client_stream method and a bidi_stream method, as History stands for server_stream.) With a role, only the functions of its side are written. A function of a caller returns `TPP_LINK_E_UNSUPPORTED` before it sends the REQUEST when the own or the peer's stream_window is 0 (tpp_link_get_peer_info, as the C++ layer does); the core cannot know the method classes (spec.md 7.7). The unary call has no call id out, so the service has no cancel; code that must cancel uses `tpp_link_call_msg` and `tpp_link_cancel` of the lower layer.

Ended. A served stream must learn that its call ended without it. The step `ended(user, cx, status)` is run once, with status TPP_LINK_STATUS_CANCELLED (1, EV_CALL_CANCELLED: the caller cancelled), TPP_LINK_STATUS_DEADLINE_EXCEEDED (4, EV_CALL_EXPIRED) or TPP_LINK_STATUS_UNAVAILABLE (14, the loss of the session, for every served stream still open). It is run only for a call that the handler did not end itself (a `finish`, a `reply` or a `fail` that returned OK is the end it knows), it is the last step of the call, and the generated code frees the slot after it. The handler frees its state in it. After it, `thermo_link_send_*` and `thermo_link_finish_*` on that context return TPP_LINK_E_NOT_FOUND, and a handler treats NOT_FOUND from either as the end of the call too. The generated `on_event` makes the step from the three events (arg is the call id, looked up as (callee, call id)); the core needs nothing new. The C++ layer needs the matching `Step::Ended` in the runtime (12.6, a requirement on runtime-cpp that is not implemented yet).

An item handler, and the on_item of a caller, returns `TPP_LINK_OK` for an item it has taken, or `TPP_LINK_E_BUSY` to have it sent again, as on_message does. The steps and the handlers get the item decoded into a local message of the payload type (zeroed first, as the dispatch of 7.2 does), valid until they return.

Credit and consume are in the generated code, not in the core and not in a typed layer, because the C typed layer (link_typed.h) has no streaming and the core never consumes by itself (spec.md 7.7, rule 2). The generated on_item and on_ritem find the slot of the call, decode and call the handler; for an item that the handler took (result OK) they raise the slot's count. They cannot call `tpp_link_consume` there: the core counts an item only after the callback returns, and consume is not among the entry points that a callback may call (section 2 of api.md). `thermo_link_poll` calls `tpp_link_consume` for the counted items of every slot, then runs again the steps (END, failed) that a handler refused with BUSY and that wait for EV_CAN_SEND, and frees the slots of calls that are over. It returns non-zero when it consumed or retried anything, zero when it did nothing. Consume only queues the GRANT: the next step of the link sends it, and the time that the last step gave (`next_ms`) was computed before poll ran. So the loop of the application runs `tpp_link_conn_step` again while poll returns non-zero, and waits only after a step that was not followed by work (12.9, and the loops of 12.11). The generated code builds no GRANT: the core does, from consume. The application keeps its own events through `thermo_link_set_on_event(svc, fn, user)`: the service calls fn for every event after it has taken what it needs from it.

### 12.8 Errors
Where the three kinds of failure reach the application. A local rejection means nothing was sent. The final status is the status of spec.md 7.5 (google.rpc.Code), which the callee gave or the link made (deadline, loss of the session).

| What happened | Kotlin | C++ | C |
| --- | --- | --- | --- |
| Local rejection: NOT_OPEN, UNKNOWN_ID, TOO_LARGE, NO_CODEC, the encoder failed, streaming unusable, the link is closed | the call throws a LinkException: NotOpen, UnknownId, TooLarge, CodecMismatch, the exception of the codec, StreamingUnsupported, LinkClosed. WOULD_BLOCK does not exist: the call suspends | the Status of the member (inside the Result of a Call): NotOpen, UnknownId, TooLarge, NoCodec, the Status of the codec (BufferTooSmall becomes TooLarge), Unsupported, BadState. WouldBlock is normal: the data is the caller's, try again after Ev::CanSend | the negative code returned, as in api.md 6.1 (TPP_LINK_E_NOT_OPEN, ..., TPP_LINK_E_UNSUPPORTED, TPP_LINK_E_WOULD_BLOCK) |
| Final status other than OK | `CallFailed(status, detail)` thrown by the invoke, or by collecting the flow | `Outcome<Rep>::status` (an `Rpc`) in the done callable of a call; `done(Rpc)` of a stream with a reply stream | the `status` argument of the done function (TPP_LINK_STATUS_*) |
| The reply cannot be decoded | `DecodeFailed` (the call is complete: no CallFailed) | the Outcome has `Rpc::Internal` | status TPP_LINK_STATUS_INTERNAL (13), reply NULL |
| The request cannot be decoded (callee) | the handler does not run; the REPLY is INVALID_ARGUMENT | the handler does not run; ACK MALFORMED, so the caller's status is INVALID_ARGUMENT | the dispatch returns TPP_LINK_E_INVALID_ARGUMENT: the same |
| A published payload cannot be decoded (subscriber) | the collector skips it and goes on; MALFORMED only when every collector failed | the handler does not run; ACK MALFORMED | the dispatch returns TPP_LINK_E_INVALID_ARGUMENT |
| A stream item cannot be decoded | reply item: `DecodeFailed` from the flow and the call is cancelled; request item: the call ends INVALID_ARGUMENT | the item is answered MALFORMED; its sender's call ends INVALID_ARGUMENT, or the callee's step is Failed for a reply item (spec.md 7.7) | the same as C++ (the failed step) |
| The handler cannot take it now | not applicable (a coroutine) | `Status::Busy`: the peer sends it again | `TPP_LINK_E_BUSY` |
| The session is lost | `CallFailed(UNAVAILABLE)`; the flows throw it | done with `Rpc::Unavailable`; a served stream gets `Step::Ended` with Unavailable (12.6) | done with status UNAVAILABLE (14); a served stream gets its `ended` step with 14; the slots are freed |

### 12.9 Credit and consume, in one place
| Language | Who consumes | Who grants |
| --- | --- | --- |
| Kotlin | the runtime layer: collecting an item consumes it | the core, from consume |
| C++ | the runtime layer: Ok from the handler, or `keep()` and a later `consume` | the core |
| C | the generated code: `thermo_link_poll` calls `tpp_link_consume` for the items that handlers took | the core |

In no language does generated code build a GRANT or set a limit. A stream_window of 0 on either side makes a streaming call fail before the REQUEST (12.8).

Why the C loop steps again after poll. `tpp_link_consume` does not send anything: it queues the GRANT, and only the next `tpp_link_conn_step` hands it to the transport. The time `next_ms` that the last step returned was computed before `thermo_link_poll` ran, and it does not know about the new GRANT. A loop that does step, poll, wait then sleeps until its timer, the peer sends nothing more because it has no credit, and a reply stream stalls until its deadline. So `thermo_link_poll` returns non-zero when it consumed or retried something, and the documented loop runs the step again while it does (`do { step } while (poll(...) != 0)`, the function `turn` of 12.11) and waits with the `next_ms` of the last step. The poll that finds nothing to do returns 0, so the loop ends after at most one extra step in the common case. C++ has no such loop: its runtime layer consumes inside `receive` (flush_consumes of base_core.hpp) and the same `pump` sends afterwards (12.6).

### 12.10 What does not change
| Kept | How |
| --- | --- |
| Wire bytes | the service layer calls the typed layer, which makes the messages of spec.md 7.7 |
| Ids, names, the names digest, the schema digest | every existing entry keeps its hash and digest (12.3, rule 1); only a new streaming entry has a kind word of its own, and the schema digest changes only by the messages that a new method adds |
| link.lock | the format of 4.1 and the rules of 4.2; a service without a streaming method gets a lock byte equal to today's, with or without the parameter api |
| The flat names | C++: all of 7.3 stays, and the service is built on it, so the constants and the Topic and Method values stay public for code by hand. Kotlin: all of 7.4 stays (the object, `config`, the codecs class). C: the constants, the digests, `fill_config`, the codecs struct and its macros, `call_ctx` and `reply_*` stay; the two typed wrappers and the handlers struct are replaced under `api=service`, and `api=flat`, the default, writes all of 7.2 as it is (12.7). Reason: C has no overloading, and the required names are the flat ones |
| What a service does not need to know | the clock, the transport, the nonce: the service takes them from the link it borrows |

### 12.11 Complete examples
One service (12.2), the three languages, the device side and the host side of each. The files that two sides share are shown once. The adapters are those of 13.3; nothing else is assumed. The addresses and the ports are those of api.md 1.1 to 1.3. None of these programs has run: they are written against the runtime APIs of 2026-12-27 and the generated names of this section.

Kotlin, shared (`Codecs.kt`):

```kotlin
import acme.thermo.v1.HistoryRequest
import acme.thermo.v1.Reading
import acme.thermo.v1.SetIntervalRequest
import acme.thermo.v1.SetIntervalResponse
import acme.thermo.v1.link.ThermometerLinkCodecs
import dev.tpp.link.adapters.protobuf.protoCodec

val codecs = ThermometerLinkCodecs(          // the payload codecs: protobuf-java classes, through the adapter of 13.3
    protoCodec(Reading.parser()),
    protoCodec(SetIntervalRequest.parser()),
    protoCodec(SetIntervalResponse.parser()),
    protoCodec(HistoryRequest.parser()),
)
```

Kotlin, device (generated with role=device):

```kotlin
import acme.thermo.v1.Reading
import acme.thermo.v1.SetIntervalResponse
import acme.thermo.v1.link.ThermometerLink
import dev.tpp.link.core.LinkConfig
import dev.tpp.link.udp.Udp
import dev.tpp.link.udp.UdpOptions
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.runBlocking
import java.net.InetSocketAddress

fun main(): Unit = runBlocking {
    val link = Udp.connect("192.0.2.9:4001", ThermometerLink.config(LinkConfig(maxPacket = 244)), this,
                           UdpOptions(local = InetSocketAddress(4000)))     // owns the socket
    val thermometer = ThermometerLink.use(link, codecs)                      // borrows the link
    var intervalMs = 2000
    val stored = ArrayDeque<Reading>()
    thermometer.setInterval.serve { request ->                               // UnaryCallee
        intervalMs = request.ms
        SetIntervalResponse.newBuilder().setMs(request.ms).build()
    }
    thermometer.history.serve { request ->                                   // ServerStreamCallee: the flow is the reply stream
        flow { stored.takeLast(request.count).forEach { emit(it) } }         // each emit waits while the host has no room
    }
    try {
        var uptime = 0
        while (isActive) {
            val reading = Reading.newBuilder().setCentiC(2150).setUptimeS(uptime).build()
            stored.addLast(reading)
            thermometer.reading.publish(reading)                              // TopicPublisher
            delay(intervalMs.toLong())
            uptime += intervalMs / 1000
        }
    } finally {
        link.close()                                                          // the caller of connect closes the link, not the service
    }
}
```

Kotlin, host (role=host):

```kotlin
import acme.thermo.v1.HistoryRequest
import acme.thermo.v1.SetIntervalRequest
import acme.thermo.v1.link.ThermometerLink
import dev.tpp.link.CallFailed
import dev.tpp.link.LinkException
import dev.tpp.link.LinkState
import dev.tpp.link.core.LinkConfig
import dev.tpp.link.udp.Udp
import dev.tpp.link.udp.UdpOptions
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import java.net.InetSocketAddress

fun main(): Unit = runBlocking {
    val link = Udp.connect("192.0.2.7:4000", ThermometerLink.config(LinkConfig(maxPacket = 244)), this,
                           UdpOptions(local = InetSocketAddress(4001)))
    val thermometer = ThermometerLink.use(link, codecs)
    try {
        link.state.first { it is LinkState.Open }
        val watcher = launch { thermometer.reading.subscribe().collect { println(it.centiC) } }          // TopicSubscriber
        val echoed = thermometer.setInterval(SetIntervalRequest.newBuilder().setMs(1000).build())        // UnaryCaller
        println("interval " + echoed.ms)
        thermometer.history(HistoryRequest.newBuilder().setCount(5).build())                              // ServerStreamCaller: a Flow
            .collect { println("old " + it.centiC) }                                                      // collecting consumes the item
        watcher.cancel()
    } catch (e: CallFailed) {
        println("failed with status " + e.status)        // the final status of 12.8
    } catch (e: LinkException) {
        println("rejected: " + e)                        // a local rejection or a decode failure
    } finally {
        link.close()
    }
}
```

C++, shared (`thermo_codecs.hpp`):

```cpp
#pragma once
#include "acme/thermo/v1/thermo.pb.h"   // nanopb structs, and the aliases in acme::thermo::v1 of 7.3
#include "tpp/link/nanopb.hpp"          // the adapter of 13.3

#define THERMO_CODEC(T) \
    template <> struct tpp::link::CodecFor<acme::thermo::v1::T> \
        : tpp::link::nanopb::Codec<acme::thermo::v1::T, acme_thermo_v1_##T##_fields, acme_thermo_v1_##T##_size> {}
THERMO_CODEC(Reading);
THERMO_CODEC(SetIntervalRequest);
THERMO_CODEC(SetIntervalResponse);
THERMO_CODEC(HistoryRequest);
```

C++, device (generated with role=device, so `kHandlersNeeded` is 3: SetInterval, History and the retired id 34):

```cpp
#include <algorithm>
#include <cstdint>
#include "acme/thermo/v1/thermo.link.hpp"
#include "link/drivers/udp/udp.hpp"
#include "link/platforms/os/os.h"
#include "thermo_codecs.hpp"

namespace tl = acme::thermo::v1::link;
using namespace tpp::link;
using acme::thermo::v1::HistoryRequest;
using acme::thermo::v1::Reading;
using acme::thermo::v1::SetIntervalRequest;
using acme::thermo::v1::SetIntervalResponse;

constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .channels = tl::kChannelsNeeded, .max_message = 256, .rx_slots = 1,
                         .tx_slots = 2, .max_calls = 2, .handlers = tl::Thermometer::kHandlersNeeded, .stream_window = 2};
static_assert(tl::Thermometer::Fits(kLimits));                  // channels, max_message, handlers and the window are enough
static constinit Storage<kLimits> storage;                       // all the memory: the link, its handlers, its calls

int main() {
    Config config{.names = {.count = tl::kTableSize, .digest = tl::kNamesDigest, .prefix_digests = tl::kPrefixDigests.data()},
                  .schema_digest = tl::kSchemaDigest, .codecs = {Codec::Protobuf}};
    auto made = udp::Connect(storage, "192.0.2.9:4001", config, {.bind_port = 4000});     // owns the socket
    if (!made) return 1;
    Connection conn = made.value();
    auto thermometer = tl::Thermometer::Use(conn, tl::Thermometer::Codecs{});              // borrows the link
    if (!thermometer.status()) return 2;                                                   // for example: the handler table is full

    std::uint32_t interval_ms = 2000;
    thermometer.SetInterval().Serve([&interval_ms](const SetIntervalRequest& req, Reply<SetIntervalResponse> reply) -> Status {
        if (!reply.ok(SetIntervalResponse{.ms = req.ms})) return Status::Busy;            // nothing done yet: the host sends it again
        interval_ms = req.ms;
        return Status::Ok;
    });

    Reading store[16];                                           // the stored readings: no heap
    std::uint32_t stored = 0;
    struct Replay { StreamReply<Reading> out{nullptr, 0}; std::uint32_t at = 0, end = 0; bool active = false; } replay;
    thermometer.History().Serve([&replay, &stored](Incoming<HistoryRequest>& in, StreamReply<Reading> out) -> Status {
        if (in.step == Step::Start) {
            if (replay.active) return Status::Busy;              // one replay at a time: the host sends the REQUEST again
            const std::uint32_t n = std::min(in.value->count, stored);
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
            Reading r{.centi_c = 2150, .uptime_s = static_cast<std::uint32_t>(now / 1000)};
            if (stored < 16) store[stored++] = r;
            next_reading = now + (thermometer.Reading().Publish(r, now) ? interval_ms : 50);   // an error (NOT_OPEN): retry soon
        }
        if (replay.active) {                                      // credit: a send says WouldBlock when the host has no room
            Status st = Status::Ok;
            if (replay.at < replay.end) { st = replay.out.send(store[replay.at]); if (st) ++replay.at; }
            if (st && replay.at == replay.end) st = replay.out.finish();                    // the REPLY: status Ok, no payload
            if (st == Status::NotFound || (st && replay.at == replay.end)) replay.active = false;   // NotFound: the call ended without us; else: finished
        }
        conn.wait(std::min(conn.pump(now), next_reading));
    }
}
```

C++, host (role=host, `kHandlersNeeded` 2: Reading and the retired id):

```cpp
#include <cstdint>
#include <cstdio>
#include "acme/thermo/v1/thermo.link.hpp"
#include "link/drivers/udp/udp.hpp"
#include "link/platforms/os/os.h"
#include "thermo_codecs.hpp"

namespace tl = acme::thermo::v1::link;
using namespace tpp::link;
using acme::thermo::v1::HistoryRequest;
using acme::thermo::v1::Reading;
using acme::thermo::v1::SetIntervalRequest;
using acme::thermo::v1::SetIntervalResponse;

constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .channels = tl::kChannelsNeeded, .max_message = 256, .rx_slots = 1,
                         .tx_slots = 2, .max_calls = 2, .handlers = tl::Thermometer::kHandlersNeeded, .stream_window = 2};
static_assert(tl::Thermometer::Fits(kLimits));
static constinit Storage<kLimits> storage;

int main() {
    Config config{.names = {.count = tl::kTableSize, .digest = tl::kNamesDigest, .prefix_digests = tl::kPrefixDigests.data()},
                  .schema_digest = tl::kSchemaDigest, .codecs = {Codec::Protobuf}};
    auto made = udp::Connect(storage, "192.0.2.7:4000", config, {.bind_port = 4001});
    if (!made) return 1;
    Connection conn = made.value();
    auto thermometer = tl::Thermometer::Use(conn, tl::Thermometer::Codecs{});
    if (!thermometer.status()) return 2;
    thermometer.Reading().Subscribe([](const Reading& r) { std::printf("%d\n", static_cast<int>(r.centi_c)); });

    tpp::link::Call set, history;           // a Call cancels its call when it is destroyed, without its callable: keep both until done
    bool asked = false, set_done = false, history_done = false;
    while (!(set_done && history_done)) {
        const std::uint64_t now = tpp_os_now_ms();
        if (!asked && conn->state() == State::Open) {
            auto a = thermometer.SetInterval().Call(SetIntervalRequest{.ms = 1000},
                [&set_done](const Outcome<SetIntervalResponse>& o) {
                    std::printf("interval: %s\n", o.ok() ? "set" : "failed");
                    set_done = true;
                }, now);
            auto b = thermometer.History().Call(HistoryRequest{.count = 5},
                [](Incoming<Reading>& in) -> Status {                       // Ok: taken, and the layer consumes it
                    std::printf("old %d\n", static_cast<int>(in.value->centi_c));
                    return Status::Ok;
                },
                [&history_done](Rpc status) {
                    std::printf("history ended: %d\n", static_cast<int>(status));
                    history_done = true;
                }, now);
            if (!a || !b) return 3;                                         // a local rejection of 12.8
            set = std::move(a.value());
            history = std::move(b.value());
            asked = true;
        }
        conn.wait(conn.pump(now));
    }
    conn.close();                                                           // the link was made by Connect: closing it is the application's
}
```

C, shared (`thermo_codecs.h`):

```c
#include "acme/thermo/v1/thermo.link.h"   /* generated, api=service */
#include "tpp/link/nanopb.h"              /* the adapter of 13.3 */

TPP_LINK_NANOPB_DEFINE(acme_thermo_v1_Reading, THERMO_LINK_READING_MAX_SIZE)
TPP_LINK_NANOPB_DEFINE(acme_thermo_v1_SetIntervalRequest, THERMO_LINK_SET_INTERVAL_REQUEST_MAX_SIZE)
TPP_LINK_NANOPB_DEFINE(acme_thermo_v1_SetIntervalResponse, THERMO_LINK_SET_INTERVAL_RESPONSE_MAX_SIZE)
TPP_LINK_NANOPB_DEFINE(acme_thermo_v1_HistoryRequest, THERMO_LINK_HISTORY_REQUEST_MAX_SIZE)

static const thermo_link_codecs g_codecs = {
    .struct_size = sizeof(thermo_link_codecs),
    .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .reading = TPP_LINK_NANOPB_CODEC(acme_thermo_v1_Reading, THERMO_LINK_READING_MAX_SIZE),
    .set_interval_request = TPP_LINK_NANOPB_CODEC(acme_thermo_v1_SetIntervalRequest, THERMO_LINK_SET_INTERVAL_REQUEST_MAX_SIZE),
    .set_interval_response = TPP_LINK_NANOPB_CODEC(acme_thermo_v1_SetIntervalResponse, THERMO_LINK_SET_INTERVAL_RESPONSE_MAX_SIZE),
    .history_request = TPP_LINK_NANOPB_CODEC(acme_thermo_v1_HistoryRequest, THERMO_LINK_HISTORY_REQUEST_MAX_SIZE),
};
```

C, device (role=device):

```c
#include "thermo_codecs.h"
#include "link/drivers/udp/connect.h"
#include "link/platforms/os/os.h"

static _Alignas(8) uint8_t g_mem[4096];
static tpp_link_conn g_conn;
static thermo_link g_thermometer;                        /* the service object: static, no heap; THERMO_LINK_SLOTS slots inside */
static uint32_t g_interval_ms = 2000;
static acme_thermo_v1_Reading g_store[16];
static uint32_t g_stored;
static struct { thermo_link_call_ctx cx; uint32_t at, end; int active; } g_replay;

static int32_t on_set_interval(void *user, const thermo_link_call_ctx *cx, const acme_thermo_v1_SetIntervalRequest *req) {
    acme_thermo_v1_SetIntervalResponse rep = { .ms = req->ms };
    (void)user;
    if (thermo_link_reply_set_interval(cx, 0, &rep, tpp_os_now_ms()) != TPP_LINK_OK) return TPP_LINK_E_BUSY;   /* nothing done: sent again */
    g_interval_ms = req->ms;
    return TPP_LINK_OK;
}
static int32_t on_history_start(void *user, const thermo_link_call_ctx *cx, const acme_thermo_v1_HistoryRequest *req) {
    uint32_t n = req->count < g_stored ? req->count : g_stored;
    (void)user;
    if (g_replay.active) return TPP_LINK_E_BUSY;           /* one replay at a time: the host sends the REQUEST again */
    g_replay.cx = *cx;                                      /* a handler may copy the context (7.2) */
    g_replay.at = g_stored - n;
    g_replay.end = g_stored;
    g_replay.active = 1;
    return TPP_LINK_OK;
}
static void on_history_failed(void *user, const thermo_link_call_ctx *cx, int32_t status) {
    (void)user; (void)cx; (void)status;
    g_replay.active = 0;                                    /* a reply item failed for the host: the application decides */
}
static void on_history_ended(void *user, const thermo_link_call_ctx *cx, int32_t status) {
    (void)user; (void)cx; (void)status;
    g_replay.active = 0;                                    /* cancelled, expired or session lost: free the state, or every later request is BUSY */
}
static const thermo_link_history_steps g_history = { .start = on_history_start, .failed = on_history_failed, .ended = on_history_ended };

/* One turn of the loop: step, then poll, and step again while poll did something (its GRANTs and retries are sent by a step). 1 when the link ended. */
static int turn(uint64_t now, uint64_t *next_ms) {
    do {
        if (tpp_link_conn_step(&g_conn, now, next_ms) != TPP_LINK_OK) return 1;
    } while (thermo_link_poll(&g_thermometer, now) != 0);
    return 0;
}

int main(void) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .max_packet = 244, .mtu = 244, .channels = THERMO_LINK_CHANNELS_NEEDED,
        .max_message = 256, .rx_slots = 1, .tx_slots = 2, .max_calls = 2, .stream_window = 2 };
    tpp_link_udp_options udp = { TPP_LINK_HEAD(tpp_link_udp_options), .bind_port = 4000 };
    uint64_t next_reading = 0, next_ms;
    thermo_link_attach(&cfg, &g_thermometer);               /* the table's numbers, the codec list, the callbacks, cfg.user */
    if (tpp_link_udp_connect(&g_conn, "192.0.2.9:4001", &udp, &cfg, g_mem, sizeof g_mem) != TPP_LINK_OK) board_halt();
    if (thermo_link_use(&g_thermometer, tpp_link_conn_link(&g_conn), &g_codecs) != TPP_LINK_OK) board_halt();
    thermo_link_serve_set_interval(&g_thermometer, on_set_interval, NULL);
    thermo_link_serve_history(&g_thermometer, &g_history, NULL);
    for (;;) {
        uint64_t now = tpp_os_now_ms();
        if (now >= next_reading) {
            acme_thermo_v1_Reading r = { .centi_c = 2150, .uptime_s = (uint32_t)(now / 1000) };
            if (g_stored < 16) g_store[g_stored++] = r;
            next_reading = now + (thermo_link_publish_reading(&g_thermometer, &r, now) == TPP_LINK_OK ? g_interval_ms : 50u);
        }
        if (g_replay.active) {                              /* credit: a send says WOULD_BLOCK when the host has no room */
            int32_t rc = TPP_LINK_OK;
            if (g_replay.at < g_replay.end) {
                rc = thermo_link_send_history(&g_replay.cx, &g_store[g_replay.at], now);
                if (rc == TPP_LINK_OK) g_replay.at++;
            }
            if (rc == TPP_LINK_OK && g_replay.at == g_replay.end) rc = thermo_link_finish_history(&g_replay.cx, 0, now);
            if (rc == TPP_LINK_E_NOT_FOUND || (rc == TPP_LINK_OK && g_replay.at == g_replay.end)) g_replay.active = 0;   /* NOT_FOUND: the call ended without us */
        }
        if (turn(now, &next_ms)) break;                     /* step; poll consumes and retries; step again while poll did something */
        tpp_link_conn_wait(&g_conn, next_ms < next_reading ? next_ms : next_reading);
    }
    tpp_link_conn_close(&g_conn);                           /* the connect owned the socket; the service owned nothing */
    board_halt();
}
```

C, host (role=host):

```c
#include <stdio.h>
#include "thermo_codecs.h"
#include "link/drivers/udp/connect.h"
#include "link/platforms/os/os.h"

static _Alignas(8) uint8_t g_mem[4096];
static tpp_link_conn g_conn;
static thermo_link g_thermometer;

static int32_t on_reading(void *user, const acme_thermo_v1_Reading *m) {
    (void)user;
    printf("%d\n", (int)m->centi_c);
    return TPP_LINK_OK;
}
static void on_interval(void *user, int32_t status, const acme_thermo_v1_SetIntervalResponse *rep) {
    printf("interval: status %d, %u ms\n", (int)status, rep != NULL ? (unsigned)rep->ms : 0u);   /* rep is NULL unless status is 0 */
    *(int *)user = 1;
}
static int32_t on_old(void *user, uint32_t call_id, const acme_thermo_v1_Reading *item) {
    (void)user; (void)call_id;
    printf("old %d\n", (int)item->centi_c);
    return TPP_LINK_OK;                                     /* taken: thermo_link_poll consumes it and the credit flows back */
}
static void on_history_done(void *user, int32_t status) {
    printf("history ended: status %d\n", (int)status);
    *(int *)user = 1;
}

/* One turn of the loop: step, then poll, and step again while poll did something (its GRANTs are sent by a step). 1 when the link ended. */
static int turn(uint64_t now, uint64_t *next_ms) {
    do {
        if (tpp_link_conn_step(&g_conn, now, next_ms) != TPP_LINK_OK) return 1;
    } while (thermo_link_poll(&g_thermometer, now) != 0);
    return 0;
}

int main(void) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .max_packet = 244, .mtu = 244, .channels = THERMO_LINK_CHANNELS_NEEDED,
        .max_message = 256, .rx_slots = 1, .tx_slots = 2, .max_calls = 2, .stream_window = 2 };
    tpp_link_udp_options udp = { TPP_LINK_HEAD(tpp_link_udp_options), .bind_port = 4001 };
    int asked_set = 0, asked_history = 0, set_done = 0, history_done = 0;
    uint64_t next_ms;
    thermo_link_attach(&cfg, &g_thermometer);
    if (tpp_link_udp_connect(&g_conn, "192.0.2.7:4000", &udp, &cfg, g_mem, sizeof g_mem) != TPP_LINK_OK) return 1;
    if (thermo_link_use(&g_thermometer, tpp_link_conn_link(&g_conn), &g_codecs) != TPP_LINK_OK) return 2;
    thermo_link_subscribe_reading(&g_thermometer, on_reading, NULL);
    while (!(set_done && history_done)) {
        uint64_t now = tpp_os_now_ms();
        if (tpp_link_get_state(tpp_link_conn_link(&g_conn)) == TPP_LINK_STATE_OPEN) {
            acme_thermo_v1_SetIntervalRequest sr = { .ms = 1000 };
            acme_thermo_v1_HistoryRequest hr = { .count = 5 };
            if (!asked_set)
                asked_set = thermo_link_call_set_interval(&g_thermometer, &sr, on_interval, &set_done, now) == TPP_LINK_OK;
            if (!asked_history)
                asked_history = thermo_link_call_history(&g_thermometer, &hr, on_old, on_history_done, &history_done, NULL, now) == TPP_LINK_OK;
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
| 12.12.4 | C++ `Use` returns the object, with `status()` (as Link does after a failed start) | `Result<Thermometer>`: the required line is `auto thermometer = ...Use(...)` followed by `thermometer.Reading()` |
| 12.12.5 | The C++ `codecs` argument is a witness with no data; the encoders stay `CodecFor<T>`, chosen at compile time | A codec object with function pointers, as in C: LinkBase takes CodecFor at compile time and its byte-level calls are private, so it needs a runtime change |
| 12.12.6 | C binds in two steps, `attach` before connect and `use` after | One `use` that takes the config: the callbacks are in tpp_link_config, which the core copies at init, so they must be there before the link exists |
| 12.12.7 | C: `api=flat` is the default (today's output, byte for byte) and keeps the old layer; `api=service` replaces the two clashing wrappers and the handlers struct. The default changes to `service` in a later, announced change, after the service layer has golden tests | Both layers in one header under different names (`thermo_link_svc_publish_reading`): two names for one thing, and not the required shape. `service` as the default from the start: it would change the output for every existing C user before any golden test of the service layer exists |
| 12.12.8 | C: the open calls are in a slot array inside the service object, sized by `THERMO_LINK_SLOTS` | A slot array that `use` takes from the caller: it changes the required `thermo_link_use(&thermometer, link, &codecs)`; a hidden global: not reentrant |
| 12.12.9 | C: `thermo_link_poll` consumes the items, after every step, and returns non-zero when it consumed or retried something; the loop runs the step again while it does (12.9) | Consume inside the item callback: not allowed, and the core has not counted the item yet; a hook in the drivers' step function: changes every driver for one feature; a poll that returns nothing, followed by the wait: `next_ms` was computed before poll, the GRANT waits, and a reply stream stalls until its deadline |
| 12.12.10 | The shape of a stream is a kind word in the lock (client_stream, server_stream, bidi_stream) | Kind stays call and the shape is read from the proto each time: a change of shape would not change the names digest, so two peers could disagree on it without being told |
| 12.12.11 | A streaming method is never a topic | The old proposal of 10.1, a server stream as a topic marker: a topic has no call, no credit and no end |
| 12.12.12 | Kotlin: `invoke` has a default timeout, the deadline of the table; its KDoc says that for a stream it covers the whole stream | A required timeout: the required line is `thermometer.setInterval(request)` |
| 12.12.13 | C: the unary call has no call id and no cancel in the service; a stream call returns the id | An id out argument on every call: the required line has none; code that cancels a unary call uses the lower layer |
| 12.12.14 | C: a link carries one service per tpp_link_config (one on_message, one on_request); `thermo_link_attach` refuses (INVALID_ARGUMENT) a config whose on_message, on_request, on_item, on_ritem or user is already set, so a second service fails loudly. The updates capability needs more than one service on a link: this must be solved before it is built | A generated chaining function for several services of one run: its rule for ids and for the handlers is not designed here (the open point). Letting the second `attach` overwrite the callbacks of the first: the first service would stop working without an error |
| 12.12.15 | The generated config raises stream_window and never lowers it | Leaving it to the application: a service that streams would fail at its first call |
| 12.12.16 | C++: the service holds a LinkBase pointer | Holding the Connection: it is in the drivers, and the generated header would include them |
| 12.12.17 | C and C++: a served stream gets a last step, `ended(status)` (`Step::Ended` in C++, a requirement on runtime-cpp), from the events CALL_CANCELLED and CALL_EXPIRED and from the loss of the session; a send or finish that returns NOT_FOUND is also the end of the call | Leaving it to NOT_FOUND from a send alone: a stream that has nothing to send at that moment never tries, its state stays set and every later request is answered BUSY |
| 12.12.18 | C: a slot is found by the side and the call id together | The call id alone: the two call tables number their calls separately, so one id can be open on both sides. The method id: an item does not carry it |
| 12.12.19 | C++: the return types of the ports are written qualified (`tpp::link::Call`, `tpp::link::RequestStreamCall<...>`) | The plain `Result<Call> Call(...)`: GCC rejects it (it changes the meaning of Call). Renaming the member: the operation names of 12.4 are the same in the three languages |
| 12.12.20 | C++: both `Use` overloads are `[[nodiscard]]` | Plain functions: a dropped result loses `status()`, and a handler table that was too small is never noticed |

## 13. Payload codecs
Status: not implemented yet (2026-12-27). Section 1 puts the encoders and decoders of the payload messages out of scope: this section says what the generated code needs from them, and designs the two adapters that supply them for the two usual libraries. The adapters are optional, and nothing of the core or of the generated code depends on one.

### 13.1 The interface
The generated code, in each language, needs four things from the codec of each payload type. They exist today in the runtimes; this table is what the generated service API of section 12 relies on and what an adapter must provide.

| Part | C (tpp_link_codec, link_typed.h) | C++ (CodecFor<T>, codec.hpp) | Kotlin (Codec<T>, Codec.kt) |
| --- | --- | --- | --- |
| Encode into a caller buffer | `int32_t encode(const void *msg, uint8_t *out, uint32_t cap, uint32_t *len)`: TPP_LINK_OK, or a negative code; the buffer is the scratch of the generated wrapper, `NAME_MAX_SIZE` bytes | `static Result<std::size_t> encode(const T&, std::span<std::byte> out)`: the size written, or an error; BufferTooSmall when out is too small (the link then answers TooLarge) | `fun encode(value: T): ByteArray`: the codec allocates (heap of the JVM); a failure is an exception that reaches the caller |
| Decode from bytes | `int32_t decode(const uint8_t *in, uint32_t len, void *msg)`: the generated code zeroes the message first; TPP_LINK_OK or TPP_LINK_E_INVALID_ARGUMENT | `static Result<T> decode(std::span<const std::byte>)`; T is default constructible; InvalidArgument for bad bytes | `fun decode(bytes: ByteArray): T`; throws DecodeFailed (any other exception counts as one) |
| A bound on the encoded size | `uint32_t max_size` of the struct, set by the generated `NAME_CODEC` macro from `NAME_MAX_SIZE`; a scratch smaller than it is BUFFER_TOO_SMALL | none in the interface; the generated `kNameMaxSize` constants are the bound, and an adapter may offer `static constexpr std::size_t kMaxSize`, which `Use` checks (below) | none (heap); `HOST_TO_DEVICE_MAX_SIZE`, `DEVICE_TO_HOST_MAX_SIZE` and `MAX_MESSAGE` of 7.4 are the constants |
| The codec id of SETUP | field `codec_id` of the generated `thermo_link_codecs` (new, service layer only; `api=flat` has no such field) | `Thermometer::Codecs::kId`, a `tpp::link::Codec` | the generated constant `1` that `config()` writes into `LinkConfig.codecs`: the Kotlin Codec interface does not change in v1 |

The bound exists for every payload type in v1, because an unbounded string, bytes, repeated field or map is an error of the generator (section 3). It is not something an adapter must compute: the generator knows it, writes it, and the check is one way. The adapter's own bound (nanopb's `NAME_size`) must be less than or equal to the generated one, so that every message the adapter's struct can hold fits the scratch: in C the macro `TPP_LINK_NANOPB_DEFINE` has a `_Static_assert` for it (the assertion of section 8, nanopb_assert, now always written by the adapter); in C++ `Use` has a `static_assert` when the codec has a `kMaxSize`. A codec of another wire format may have no bound; v1 has none, since link.yaml allows only `codec: protobuf` (section 2.4).

### 13.2 The codec id
The id that travels in SETUP is the entry of the CODECS TLV (section 6: [1] for protobuf; spec.md 9, Payload, codec ids). In v1 it is always TPP_LINK_CODEC_PROTOBUF, 1. The three places of 13.1 keep it next to the codecs, not in the generator, so that the owner of a codec states the wire format it speaks: `thermo_link_attach` puts it into `cfg->codecs` from the generated list, and `thermo_link_use` refuses a `codecs->codec_id` that differs (TPP_LINK_E_INVALID_ARGUMENT); C++ gives `Codecs::kId` for `Config::codecs`; Kotlin keeps it as the constant written by `config()`.

### 13.3 The adapters
Two optional folders, outside the core and outside the generated code, one for each library family. Each has its own BUILD file, its own tests and a README; the application names the one it wants in its own build file. Neither library is vendored in this repository.

| Folder | For | Library |
| --- | --- | --- |
| `runtime-cpp/link/adapters/nanopb` | C and C++ | nanopb (the .pb.h and .pb.c that its generator writes; licence zlib) |
| `runtime-kotlin/link/adapters/protobuf` | Kotlin | protobuf-java and protobuf-kotlin (the messages are the Java classes; protobuf-kotlin adds a DSL over the same classes; licence BSD-3-Clause) |

The folders follow the layout of the drivers (link/drivers/<name>): a capability in a folder of its own.

nanopb, C: `include/tpp/link/nanopb.h`.

```c
/* Defines acme_thermo_v1_Reading_link_encode and _link_decode over nanopb (pb_encode, pb_decode, TYPE_fields), and
   _Static_assert(TYPE_size <= MAX_SIZE). MAX_SIZE is the generated THERMO_LINK_READING_MAX_SIZE. */
#define TPP_LINK_NANOPB_DEFINE(TYPE, MAX_SIZE)
/* The initialiser of a tpp_link_codec: .encode, .decode, .max_size = MAX_SIZE (designated, in this order). */
#define TPP_LINK_NANOPB_CODEC(TYPE, MAX_SIZE)
```

A failed `pb_encode` is `TPP_LINK_E_BUFFER_TOO_SMALL` when the stream was full and `TPP_LINK_E_INVALID_ARGUMENT` otherwise; a failed `pb_decode` is `TPP_LINK_E_INVALID_ARGUMENT` (as the hand-written functions of 7.2). The macros allocate nothing, and the message structs are those of nanopb with the `max_size` and `max_count` options of section 8 (static, no callbacks).

nanopb, C++: `include/tpp/link/nanopb.hpp`.

```cpp
namespace tpp::link::nanopb {
/// The CodecFor<Msg> of a nanopb message: Fields is TYPE_fields, MaxSize is TYPE_size (0: not checked).
template <class Msg, const pb_msgdesc_t* Fields, std::size_t MaxSize = 0>
struct Codec {
  static constexpr std::size_t kMaxSize = MaxSize;
  static Result<std::size_t> encode(const Msg& v, std::span<std::byte> out);   // BufferTooSmall when out is full, else InvalidArgument
  static Result<Msg> decode(std::span<const std::byte> in);                     // InvalidArgument for bad bytes
};
}
```

protobuf, Kotlin: `src/main/kotlin/dev/tpp/link/adapters/protobuf/ProtoCodec.kt`, package `dev.tpp.link.adapters.protobuf`.

```kotlin
/** A Codec of the protobuf-java (or protobuf-javalite) message class whose parser is [parser]: encode is toByteArray, decode is parseFrom. */
public fun <T : MessageLite> protoCodec(parser: Parser<T>): Codec<T>
```

A parse failure (InvalidProtocolBufferException) is thrown as `DecodeFailed` with the exception as its cause.

### 13.4 The core and the generated service API compile without an adapter
- The core of both runtimes, and tpp/link_typed.h, include no payload library.
- The generated C header includes the header of the payload types (`c_include`, section 2.3), which may come from nanopb, from Buffers or from hand-written structs; it calls no function of any of them. The generated C++ header does the same and names the types fully qualified. The generated Kotlin file imports no payload class (7.4).
- The service API of section 12 needs, from the application, one codec per payload type: the `tpp_link_codec` values of the codecs struct (any functions, hand-written ones included), a `CodecFor<T>` specialisation, or a `Codec<T>`. The adapters are one way to write them in a line; the tests of 9.4 compile the golden output with stand-in payload headers and no adapter (tests/compile.rs), and the end-to-end test of runtime-kotlin uses hand-written codecs.
- A build that names an adapter folder takes its library; a build that does not, never sees it.

### 13.5 Tests
The adapter folders have their own tests, which need the library on disk: round trips of every payload type of tests/cases/thermometer through the adapter and through the library alone, the byte equality of the two, a decode of bad bytes, an encode into a buffer that is too small, and the bound assertion (a case with a nanopb size above the generated bound must fail to compile). A machine without the library skips them with a message that names the library, its licence and the source; it does not download it. The tests of the core and of the plugin never build an adapter.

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
Sections, in this order, with these headings: the title (`# ` and the full name of the service); the comment of the service, when it has one; `## Link table`; `## Members` and, when an entry was removed, the line `Removed ids, never reused: ` with the ids and names in id order, each as `ID (NAME)`, joined with a comma and a space and ended by a full stop; `## Roles`; `## Descriptions`, with a `###` heading for each live member in the order of the table that has a comment, and the comment under it (the section is not written when no member has one); `## Messages`, with a `###` heading for each message that a live member names, in the order of first use (the request type, then the reply type, member by member), each once, the line `At most N bytes encoded.` (the size of section 8), and a table of its fields in the order of the proto, a message with no fields having no table. `google.protobuf.Empty` has no section; its place in a cell is `-`.

Cell rules. Kind is the word of the lock (topic, call, client_stream, server_stream, bidi_stream). Direction is `device to host` or `host to device`. Delivery is `best effort` or `acknowledged`. Deadline is `N ms` for a call or a stream, `-` for a topic. A request or reply type is its full name; a stream is written `stream of FULLNAME` in the column of the side that streams. Cardinality is singular, optional, repeated or map (5.4). Roles, from the table of 12.4: topic `publishes` and `subscribes`, call of any shape `serves` and `calls`, each under the side that does it. Digests are `0x` and eight lower-case hex digits, as in the headers.

The exact page of the thermometer (tests/cases/thermometer, whose proto has a comment on the service and on both methods; the id 34 is the removed Reset of its lock). The golden file is this text, byte for byte:

```markdown
<!-- GENERATED by protoc-gen-link. DO NOT EDIT. Source: acme/thermo/v1/thermo.proto -->
# acme.thermo.v1.Thermometer

A thermometer on a device.

## Link table

| Entries | Names digest | Schema digest | Channels needed | Largest payload |
| --- | --- | --- | --- | --- |
| 3 (1 removed) | 0x14bbbe7f | 0xbca9afe5 | 3 | 10 bytes |

## Members

| Name | Kind | Id | Channel | Direction | Delivery | Deadline | Request | Reply |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Reading | topic | 32 | 1 | device to host | best effort | - | acme.thermo.v1.Reading | - |
| SetInterval | call | 33 | 2 | host to device | acknowledged | 2000 ms | acme.thermo.v1.SetIntervalRequest | acme.thermo.v1.SetIntervalResponse |

Removed ids, never reused: 34 (acme.thermo.v1.Thermometer.Reset).

## Roles

| Name | Device | Host |
| --- | --- | --- |
| Reading | publishes | subscribes |
| SetInterval | serves | calls |

## Descriptions

### Reading

Publishes a temperature reading. The device sends it.

### SetInterval

Sets the reporting interval.

## Messages

### acme.thermo.v1.Reading

At most 10 bytes encoded.

| Field | Number | Type | Cardinality |
| --- | --- | --- | --- |
| centi_c | 1 | sint32 | singular |
| uptime_s | 2 | uint32 | singular |

### acme.thermo.v1.SetIntervalRequest

At most 4 bytes encoded.

| Field | Number | Type | Cardinality |
| --- | --- | --- | --- |
| ms | 1 | uint32 | singular |

### acme.thermo.v1.SetIntervalResponse

At most 4 bytes encoded.

| Field | Number | Type | Cardinality |
| --- | --- | --- | --- |
| ms | 1 | uint32 | singular |
```

The row that a streaming member (12.2) adds to the Members table:

```markdown
| History | server_stream | 35 | 3 | host to device | acknowledged | 10000 ms | acme.thermo.v1.HistoryRequest | stream of acme.thermo.v1.Reading |
```

### 14.4 Warnings
Stderr only, never in the page, in the form of the other warnings of section 3, once for each case, the service first and then the members in the order of the table. A removed entry is not warned about.

```text
protoc-gen-link: warning: acme.thermo.v1.Thermometer has no leading comment: its page has no description
protoc-gen-link: warning: acme.thermo.v1.Thermometer.Debug has no leading comment: its page has no description of it
```

### 14.5 Tests
Like the other targets (section 9.4):
- Golden: tests/cases/thermometer gets `docs` in its params and the file above in golden/acme/thermo/v1/Thermometer.md; its stderr stays as it is (the comments exist). A new case docs_nocomment has a service with no comment on the service and on one method, and holds the two warnings of 14.4 in its golden/stderr.txt and a page with no `## Descriptions` heading for the member. A case with one method of each shape (after 12.3 is built) holds the kind words and the `stream of` cells.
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
