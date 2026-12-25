# protoc-gen-link: generator design

Status: design, nothing built. Names with the prefix tpp_link_ and the namespace tpp::link are provisional; api.md owns them. Digest bytes are exact: the numbers of 5.3 and 5.4 are the golden values of the plugin's digest unit tests.

## 1. Scope and non-goals
protoc-gen-link reads one or more proto services and writes typed Link code: an id table, typed publish and call functions, handler types, buffer sizes, and digests of the table and of the payload schemas. It also owns link.lock, the file that fixes ids.

| In scope | Not in scope |
| --- | --- |
| Id table with names, kinds, directions, channels | Message encoders and decoders. Buffers or nanopb make them; generated code calls them through the Codec interface |
| Typed C and C++ wrappers over the runtime API | Any runtime logic: the runtimes never import generated code |
| link.lock assignment and check | The nanopb .options file (Buffers will own it, proposal 0029) |
| Prefix digests and schema digest | Streaming methods (an error in v1) |
| contract target: the resolved Model as JSON | Kotlin target (waits for the Kotlin runtime; it will read the contract JSON or share the Rust Model) |

Independence rule: every runtime stays usable by hand. A table of ids, written by hand, with one constant digest, must work. The generator removes typing and mistakes; it adds no feature the runtime needs.

Implementation: Rust, edition 2024, stable, on the kiln-abi crate, in link/plugin. Builds with Bazel (rules_rust) and cargo. No source file is longer than 200 lines.

## 2. Input
### 2.1 From the request
| Read | Used for |
| --- | --- |
| Services and methods (IR service.methods, in file order) | one candidate per method; full name = package.Service.Method |
| Method input and output names | payload types; both must resolve to messages |
| Method client_streaming and server_streaming | any true value is an error (section 3) |
| Messages, fields, enums (IR) | the schema digest (5.4) and the size computation (section 8) |
| Field type, type_name, cardinality, map_key, number, expanded, delimited, required | canonical descriptor (5.4); these are already resolved by kiln for editions, so the plugin does not read feature sets itself |
| Resource patterns (IR Resource.patterns), reached through the aip.resource fact | the topic subject for the gateway, written to the contract target only; it is never on the wire |
| Parameters on the command line | 2.3 |

Imported-only files give types, no services, no comments in the output.

### 2.2 From kiln facts
| Fact key | Scope | What it gives | Use |
| --- | --- | --- | --- |
| aip.method_class | method | get, list, create, update, delete, ..., custom | default hint only: reported in the contract target; it never changes a kind |
| aip.resource | method | the resource the method works on, or null | resource name for the subject; with IR patterns gives the subject pattern |
| aip.idempotent, aip.read_only | method | calling twice equals once; changes nothing | contract target field idempotent; a call that is not idempotent gets a comment "do not retry above Link" in C and C++ |
| aip.bounds | field | {length, bytes, items, value, each}; numbers as decimal text for value | buffer sizes (section 8). Absent member = no bound |
| aip.summary | any | first sentence of the comment | doc comment on the generated function |

Facts are read with the per-file helper (facts_file, ir_file) for the files being generated, not the whole graph. A fact that is missing is treated as "no information": a missing aip.bounds on a string or bytes field is an error (section 3), a missing aip.idempotent is false. Link has no kiln fact for "topic": the intent comes from link.yaml.

### 2.3 Parameters
| Parameter | Values | Default |
| --- | --- | --- |
| target | c, cpp, contract (a comma list is allowed) | required |
| config | path of link.yaml | none (defaults of 2.4) |
| lock | path of link.lock | link.lock next to config, else none |
| lock_mode | update, check | update |
| role | device, host, both | both |
| c_include | include line for the nanopb or Buffers header of the payload types, per file, as proto=header pairs | derived: foo/bar.proto becomes foo/bar.pb.h |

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
| methods[].match | glob on method full name | required | |
| methods[].kind | topic, call, skip | call | skip = no id, no code |
| methods[].direction | as above | per kind default | |
| methods[].channel | int 1..15 | per kind default | |
| methods[].delivery | best_effort, acknowledged | per kind default | a call must be acknowledged; best_effort on a call is an error |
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

Without link.yaml: every unary method is a call on channel 2, acknowledged, host_to_device, deadline 5000 ms; nothing is a topic. A topic method must have google.protobuf.Empty as its output (the payload is the input); otherwise it is an error.

## 3. The resolved Model
Built once in model/. Targets only spell names. Every default and every check is here.

| Level | Field | Content |
| --- | --- | --- |
| Model | services | sorted by full name |
| | entries | all lock entries in position order, live and removed |
| | digests | d(0..n), schema digest, as u32 and hex |
| | warnings | never in output |
| | channels_needed | highest channel used + 1 |
| Service | full_name, name (snake_case), package, file, doc | |
| | c_prefix, cpp_namespace | defaults of 2.4 |
| Item (one per live method) | position, id | from the lock |
| | kind | topic or call |
| | full_name, name (snake_case), doc (aip.summary) | |
| | direction, channel, delivery, deadline_ms | defaults applied |
| | input, output | MessageRef: proto full name, file, size |
| | idempotent, read_only, method_class, subject | from facts and IR patterns; subject only for topics with a resource |
| MessageRef | full_name, file, max_size, fixed | max encoded bytes (section 8); fixed if the size cannot vary |
| Entry (lock) | position, id, kind, name, input, output, hash, digest, removed, created_as | 4.1 |

Errors decided in the Model (all stop generation, all name the proto element):

| Case | Example message |
| --- | --- |
| Streaming method | acme.thermo.v1.Thermometer.Watch: streaming methods are not supported by Link v1 (server_streaming); use a topic with a unary method or mark it kind: skip |
| Topic with a real response | acme.thermo.v1.Thermometer.Reading: a topic must return google.protobuf.Empty, found acme.thermo.v1.Ack |
| Unbounded string, bytes, repeated or map | acme.thermo.v1.Reading.label: string has no bound; add (buf.validate.field).string.max_len |
| Payload too large | acme.thermo.v1.Snapshot: needs at most 1100 bytes, max_message is 1024 |
| Recursive message | acme.thermo.v1.Node: message contains itself through field child; a bound cannot be computed |
| Best effort call | acme.thermo.v1.Thermometer.SetInterval: a call must be acknowledged (link.yaml line 14) |
| Channel out of range | acme.thermo.v1.Thermometer.Reading: channel 16 is not in 1..15 (channel 0 is Link's control channel) |
| Deadline out of range | acme.thermo.v1.Thermometer.SetInterval: deadline_ms 0 is not in 1..2097151 |
| Two methods, same C name | thermo_link_set_interval: produced by acme.thermo.v1.Thermometer.SetInterval and acme.thermo.v1.Thermometer.SetInterval2 |
| Unknown key in link.yaml | link.yaml line 9: unknown key "chanel" in methods[1] |
| Rule needs a missing method | link.yaml line 12: renamed_from "acme.thermo.v1.Thermometer.Old": no live lock entry has this name |
| Lock errors | see 4.2 |

Warnings (stderr only): a rule that matched nothing; a renamed_from that is already applied; a channel above the default runtime channel count (4), with the constant channels_needed in the output so a build can check it; a kind change, or a change of the input or output type, of an existing name (4.2).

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
| Stability | an id never changes and is never reused; an entry is never moved or deleted |
| Removal | a live entry whose name is no longer a live method (deleted, kind: skip, or a rule change) becomes removed: true. The line stays. The runtime answers its id with UNKNOWN_ID, so its position still counts in n |
| Re-adding | a removed name that appears again gets a new entry and a new id; it is never revived. Two entries may share a name only if all but one are removed |
| Rename | a method with a new full name keeps the id only if the matching link.yaml rule has renamed_from naming a live entry. Then name changes, created_as is set to the old creation text if it was empty, hash and digest stay. Without renamed_from: old entry removed, new entry appended (a new id) |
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

Field columns: cardinality is singular, optional, repeated or map (as in the IR); type is the IR type string (int32, sint32, string, message, enum, ...); type_name is the full name for message and enum types, else empty; map_key is the key type for maps, else empty; flags is a comma list in this order of the words delimited, expanded, required, or empty. Not included: field names, json names, oneof membership, default values, comments, options, reserved ranges, file names, and every aip.bounds fact (so a changed bound never changes the digest). Result: first 4 bytes of SHA-256 of the text.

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
The generated table is the single source of the values below; the generated code gives them to the core through the fields of tpp_link_config: names_count (n), names_digest (d(n)), names_prefix_digests (d(0)..d(n)) and schema_digest. The runtime has no removed bitmap: a removed id is refused by the generated dispatch function (7.2), which returns TPP_LINK_E_UNKNOWN_ID for it; no typed wrapper is generated for a removed entry, so this side never sends one.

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
| contract | NAME.link.json | the Model: sorted keys, 2-space indent, hex digests, no spans, no timestamps; for other emitters (Kotlin later) |

NAME is the proto file stem for one file, else the service name. link.lock is a fourth output in update mode (9.2).

### 7.1 Thermometer: the service
```proto
service Thermometer {
  rpc Reading(Reading) returns (google.protobuf.Empty);              // topic, device to host
  rpc SetInterval(SetIntervalRequest) returns (SetIntervalResponse); // call, host to device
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
#define THERMO_LINK_SET_INTERVAL_DEFAULT_DEADLINE_MS 5000u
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

/* Codec hooks: filled once with nanopb or Buffers adapters; the macros use designated initialisers and set max_size. */
typedef struct thermo_link_codecs {
    uint32_t struct_size;
    tpp_link_codec reading;                      /* acme.thermo.v1.Reading */
    tpp_link_codec set_interval_request;
    tpp_link_codec set_interval_response;
} thermo_link_codecs;
#define THERMO_LINK_READING_CODEC(enc, dec) \
    { .encode = (enc), .decode = (dec), .max_size = THERMO_LINK_READING_MAX_SIZE }
#define THERMO_LINK_SET_INTERVAL_REQUEST_CODEC(enc, dec) \
    { .encode = (enc), .decode = (dec), .max_size = THERMO_LINK_SET_INTERVAL_REQUEST_MAX_SIZE }
#define THERMO_LINK_SET_INTERVAL_RESPONSE_CODEC(enc, dec) \
    { .encode = (enc), .decode = (dec), .max_size = THERMO_LINK_SET_INTERVAL_RESPONSE_MAX_SIZE }

/* Topic Reading: device to host, channel 1, best effort. */
static inline int32_t thermo_link_publish_reading(
        tpp_link *l, const thermo_link_codecs *c, const acme_thermo_v1_Reading *m, uint64_t now_ms) {
    uint8_t scratch[THERMO_LINK_READING_MAX_SIZE];
    return tpp_link_publish_msg(l, 1u, THERMO_LINK_ID_READING, 0u, &c->reading, m,
                                scratch, sizeof scratch, now_ms);
}

/* Call SetInterval: host to device, channel 2, acknowledged. The result payload is decoded by the caller
   with c->set_interval_response.decode. */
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

/* Handlers of the side that receives; a NULL member means no handler (TPP_LINK_E_NO_HANDLER).
   A call handler answers with thermo_link_reply_set_interval (tpp_link_reply_msg), now or later. */
typedef struct thermo_link_handlers {
    uint32_t struct_size;
    const thermo_link_codecs *codecs;
    void *user;                                  /* passed to the handlers */
    int32_t (*reading)(void *user, const acme_thermo_v1_Reading *m);
    int32_t (*set_interval)(void *user, const thermo_link_call_ctx *cx,
                            const acme_thermo_v1_SetIntervalRequest *req);
} thermo_link_handlers;

/* Set cfg->user to a thermo_link_handlers and cfg->on_message, cfg->on_request to these. */
int32_t thermo_link_on_message(void *user, const tpp_link_message *m);
int32_t thermo_link_on_request(void *user, const tpp_link_request *r);
#endif
```

The dispatch functions are written in NAME.link.c. Each one switches on the id, decodes the payload with the codec of that id into a local message, and calls the typed handler; a decode error returns TPP_LINK_E_INVALID_ARGUMENT. For a call the dispatch builds a thermo_link_call_ctx from the request and the codecs, and the handler answers through thermo_link_reply_set_interval, which calls tpp_link_reply_msg, before it returns OK or later. If that returns WOULD_BLOCK the handler has done nothing yet and returns TPP_LINK_E_BUSY (the caller sends it again). Callbacks carry no clock (api.md section 2: no callback struct has a time field), so the handler passes now_ms to the reply function. An id that is removed (34 here), or that is not in the table, returns TPP_LINK_E_UNKNOWN_ID; a kind that does not fit (a call id in on_message) returns TPP_LINK_E_UNSUPPORTED. The core needs no removed bitmap.

With role=device the host-only parts (call_set_interval, the Reading handler) are not written. The wrappers are thin: they pass the id, channel and flags that the lock and link.yaml fixed. The scratch buffer of NAME_MAX_SIZE bytes lives on the stack of the wrapper; nothing is allocated.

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

Generated NAME.link.hpp (shortened):

```cpp
// GENERATED by protoc-gen-link. DO NOT EDIT.
#pragma once
#include <array>
#include <chrono>
#include <tpp/link.hpp>
namespace acme::thermo::v1::link {
inline constexpr std::size_t kTableSize = 3;
inline constexpr std::uint32_t kNamesDigest = 0x14bbbe7fu;
inline constexpr std::uint32_t kSchemaDigest = 0xbca9afe5u;
inline constexpr std::array<std::uint32_t, 4> kPrefixDigests{0x00000000u, 0x09e263a3u, 0x38efee64u, 0x14bbbe7fu};
inline constexpr std::array<std::uint32_t, 1> kRetired{34};   // removed ids: pass each to link.retire
inline constexpr std::size_t kReadingMaxSize = 10;

// Topic Reading: device to host, channel 1, best effort.
inline constexpr tpp::link::Topic<Reading> kReading{.id = 32, .channel = 1};
// Call SetInterval: host to device, channel 2, acknowledged.
inline constexpr tpp::link::Method<SetIntervalRequest, SetIntervalResponse> kSetInterval{.id = 33, .channel = 2};
inline constexpr std::chrono::milliseconds kSetIntervalDeadline{5000};
}  // namespace acme::thermo::v1::link
```

The caller gives the numbers to the link as in api.md 1.2: `.names = {.count = kTableSize, .digest = kNamesDigest}` and `.schema_digest = kSchemaDigest`. Id 34 is removed: the generated header lists the removed ids (kRetired) and the caller passes each to link.retire (api.md section 5.1), so the link rejects a send of it and answers it UNKNOWN_ID, not NO_HANDLER (spec.md section 9.3, Names); the core keeps no table of them. The CodecFor<T> specialisations are not generated (the payload encoders are out of scope, section 1); nanopb or Buffers adapters supply them. Ids are plain constexpr values, not template arguments, so a topic or method value carries its id and channel together with its types, and the by-hand version writes the same line with the numbers typed by hand.

## 8. Buffer sizes, nanopb and Buffers
Max encoded size per message, computed in model/sizes from aip.bounds. Tag = 1 byte for numbers up to 15, 2 up to 2047. The length prefix of a length-delimited value is a varint of its size.

| Field type | Maximum bytes of value |
| --- | --- |
| bool, enum | 1 (enum with a negative value or no bound: 10) |
| int32, int64, uint64 | 10 unless value bounds give a shorter varint; uint32: 5 |
| sint32, sint64 | from the zigzag of the larger magnitude of value min and max |
| fixed32, sfixed32, float | 4 |
| fixed64, sfixed64, double | 8 |
| string | length prefix + bounds.bytes max, else bounds.length max x 4 (UTF-8); no bound is an error |
| bytes | length prefix + bounds.bytes max; no bound is an error |
| repeated | items max x (element size with its tag); each applies to elements; no items bound is an error |
| map | items max x (entry: key + value + 2 tags + length prefix) |
| message | length prefix + its max size; recursion is an error |

Sizes are upper bounds, never promises of equality. The constant NAME_MAX_SIZE is emitted per message; the generator checks every input and output of a live entry against max_message (default 1024, link.yaml may lower it).

Boundary: the generator computes the size to size the Link buffers. It does not write nanopb options and does not include the nanopb headers except through c_include for the type names. Nanopb needs max_size and max_count in a .options file to make its structs static. Buffers will derive that file from the same bounds (proposal 0029); until Buffers has the target, the example keeps a hand-written .options file with a header comment saying that it is hand-written and must match the proto bounds. A static assertion in the generated C (_Static_assert(acme_thermo_v1_Reading_size <= THERMO_LINK_READING_MAX_SIZE, "...")) is written when the parameter nanopb_assert=1 is set, so a wrong .options file fails at compile time. (Open decision 10.3.)

## 9. How it runs
### 9.1 Under kiln, protoc and buf
| Runner | Call | Input source |
| --- | --- | --- |
| kiln | kiln --emit=link=out -C link.target=c -C link.config=link.yaml -C link.lock=link.lock proto | the Context rides in the request (field 536870911) |
| protoc | protoc --link_out=out --link_opt=target=c,lock=link.lock proto/thermo.proto | the kiln-abi helper runs kiln on the descriptor set from stdin and reads the Context; kiln must be on PATH |
| buf | a buf.gen.yaml plugin entry with opt: target=c,... | same as protoc |

The -C form is NAME.KEY=VALUE, repeatable, as kiln --help and the kiln README ("Generating code") give it; kiln's docs/plugins.md does not say how parameters reach a plugin (its tests only show a params file holding the parameter string), so how several -C values are joined into the request parameter is not documented and the plugin must be tested with it. Pin the kiln release in CI and the kiln-abi crate to the same version (the kiln must be new enough for stdin input and plugin-context). Set KILN_PLUGIN_CACHE=off in tests. The README says that kiln is required for protoc and buf users. Crate choices (YAML, SHA-256) under Bazel are open.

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
| cargo | plugin/Cargo.toml, edition 2024, rust-version pinned; dependencies: kiln-abi, serde and a maintained YAML crate with deny_unknown_fields, sha2 (or a 60-line hand SHA-256 to save a dependency). kiln plugin test builds and runs it |
| Bazel | rust_binary protoc-gen-link and rust_test over the same sources, crate_universe pinned lock, rules_rust 0.76.2, dependency @tpp_kiln.abi//rust:kiln_abi. kiln plugin test accepts BUILD.bazel only with a C binary, so under Bazel the golden tests run as rust_test with data = glob of testdata; kiln plugin test stays a Cargo and CI job. A genrule or macro link_generate wraps the plugin: lock as a declared input, generated files as outputs, check mode as a test |

### 9.4 Tests
| Test | Checks |
| --- | --- |
| Golden | each case under testdata/cases is generated for every target and compared with golden/<target>/; KILN_UPDATE=1 rewrites; the diff is read before committing |
| Determinism | each case runs twice, and once with the cache off; outputs equal; also kiln vs protoc output equal |
| Lock | cases for first run, append, removal, rename with and without renamed_from, kind change, collision, limit, edited digest, stale check |
| Digest | unit tests with the numbers of 5.3 and 5.4 (the golden values; there is no other script) |
| Errors | one case per row of the error tables in section 3 and 5, comparing the message text |
| Cases | library (proto2, proto3, editions 2023 and 2024), thermometer, bounds (every row of section 8) |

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

Targets build text with plain string writers split by section; no template engine (kiln-abi has none), so each emitter file stays small and a change shows in the golden diff.

## 10. Open decisions
| No | Decision | Proposal |
| --- | --- | --- |
| 10.1 | Streaming methods: allow server streaming as a topic marker? | error in v1; revisit with ITEM and END |
| 10.2 | Schema digest in link.lock? | no: a field change would force a lock change on every proto edit; the digest is visible in the generated header diff |
| 10.3 | Who writes nanopb options | Buffers (0029); until then hand-written, with the assertion of section 8 |
| 10.4 | Longest common prefix search in the handshake | not in v1; costs a second SETUP round |
| 10.5 | One lock per run covers all services of the run; per-service locks? | one lock per run; a project with several devices uses one lock per device protocol, selected by separate runs |
| 10.6 | Runtime names (tpp_link_*, tpp::link, codec struct, tpp_link_publish_msg, tpp_link_reply_msg) | api.md decides; generated code follows |
| 10.7 | A topic is written as a unary method returning google.protobuf.Empty | yes in v1, because link.yaml marks it with kind: topic and the proto stays plain; alternative: events as messages, proposal 0024, where a topic would not need a fake response type |
