# Link benchmarks: the result format

Part of the benchmark definition (benchmarks.md). Every benchmark program of every runtime writes this one JSON, and only the table script (`tools/bench_tables`, section 5) reads it. Nothing here has been run; the example in section 4 has invented numbers that show the shape and are not results.

## 1. Rules of the format

- One file per process and per run of a program (`--out FILE`). A pair of processes writes two files that carry the same `pair_id` (the host makes it and gives it to the device with `--pair-id`): the host file has the round trips, the device file the device's own counts, and the script joins them.
- UTF-8, no comments, numbers are JSON numbers (no NaN or infinity: a number that does not exist is `null`). Every name ends in its unit when it has one: `_us` microseconds, `_ns` nanoseconds, `_ms` milliseconds, `_s` seconds, `_bytes` bytes, `_pct` percent; a rate is `X_per_s`; a count has none. Times are never strings.
- A **stat** is the object `{"median": n, "min": n, "max": n}` over the runs of one entry (benchmarks-method.md, section 3). A field written "stat" below is that object, in the unit of its name.
- Unknown fields are ignored by the script. The `format` string changes only when an existing field changes meaning or unit; a new field does not change it.
- A program writes the file after the measured phase (benchmarks-method.md, section 6), with the final newline, to a temporary name and renames it, so that a killed run leaves no half file.

## 2. The top-level fields

| Field | Type | Meaning |
| --- | --- | --- |
| `format` | string | `tpp-link-bench/1` |
| `run` | object | `run_id` (string, unique), `started_utc` and `finished_utc` (RFC 3339, Z), `host_label` (the operator's label, never a host name), `command` (the command line, without secrets), `role` (`host`, `device` or `both`), `delivered_by` (board runs only: the short label of the board's owner, never a name or an address) |
| `machine` | object | `model`, `chip`, `cores_performance`, `cores_efficiency`, `memory_bytes`, `os` (name and build), `kernel`, `power` (`ac` or `battery`), `low_power_mode` (bool), `thermal_before`, `thermal_after` (`pmset -g therm` summarised: `nominal` or the warning text), `load_1min_start`, `clock_name`, `clock_resolution_ns`, `clock_cost_ns` |
| `software` | object | `link_commit` (this repository), `runtime` (`name`, `commit`, `dirty`), `toolchain` (`name`, `version`, `vm_flags` for the JVM), `build_flags` (the flags really used, one string), `release_check` (bool, section 1 of benchmarks-method.md), `codec` (`name`, `version`), `bench_proto_sha256`, `link_lock_sha256`, `peer` (the other end's `runtime` and `toolchain`, or null), `baseline` (a list, empty when no baseline layer is in the file: for each of `mqtt_plain`, `grpc` and `connect` one `{layer, name, version, generator}`, benchmarks-transports.md, section 7) |
| `config` | object | the Link configuration of this end: `max_packet`, `max_message`, `channels`, `max_calls`, `tx_slots`, `rx_slots`, `frag_window`, `stream_window`, `ack_timeout_ms`, `retries`, `transport_facts` (list of names) |
| `results` | array | the entries of section 3 |
| `notes` | array of strings | free text for the reader (a rule that could not be followed, a transport detail); the script prints it under the table |

## 3. The fields of a result entry

Identity (what was run):

| Field | Type | Meaning |
| --- | --- | --- |
| `case` | string | `thermo.configure`, `thermo.publish`, `thermo.replay`, `echo.N`, `feed.N`, `sink.N` (N is the data length of benchmarks.md, section 3: `echo.128`), `echo.12.reading250` |
| `layer` | string | `gen`, `raw`, `codec`, `size`, or a baseline: `mqtt_plain`, `grpc`, `connect` (benchmarks.md, section 4) |
| `transport` | string | `memory`, `udp`, `serial_pty`, `mqtt`, `can_udp`, `bluetooth_fake`, `loopback_h2` (computers; the last for the baselines `grpc` and `connect` only); `bluetooth`, `serial_usb`, `udp_wifi`, `mqtt_wifi` (board programs, benchmarks-boards.md); `none` for `codec` and `size` |
| `transport_label` | string | What the transport is (benchmarks.md, section 6): `host` for `memory`, `udp`, `serial_pty`, `mqtt`, `loopback_h2` and `none`; `simulated` for `can_udp`; `fake radio` for `bluetooth_fake`; `board` for the four board transports. The script refuses a file in which it does not fit the transport |
| `fake` | bool | true exactly for `bluetooth_fake` |
| `unit_bytes` | integer | the transport unit size of benchmarks-transports.md section 1 |
| `role`, `pair_id` | string | `host`, `device` or `both`; the join key |
| `host_runtime`, `device_runtime` | string | `c`, `cpp`, `go`, `kotlin`, `rust`, `swift` |
| `data_len_bytes`, `request_bytes`, `reply_bytes` | integer | the length of `data`, and the encoded sizes the program measured (`reply_bytes` per item for streams) |
| `in_flight` | integer | 1 or 8 (1 for streams) |
| `reading_period_ms` | integer | 0, or 250 in case R |
| `variant` | string | `plain` (benchmarks-method.md, section 6), or `trace_off`, `trace_empty`, `trace_ring` (tracing-tests.md, T13); anything else is a named variant |

Validity (every entry has these; an invalid entry is kept and printed as invalid):

| Field | Type | Meaning |
| --- | --- | --- |
| `valid`, `invalid_reason` | bool, string or null | false when a call failed or was lost, a session was lost, retransmits were not 0 on a clean transport, the reply was not the request, or `warm` is false |
| `warm`, `noisy` | bool | the warm-up check passed; `spread_pct` of `rtt_p50_us` above 10 |
| `runs`, `calls_per_run`, `warmup_calls`, `pilot_p50_us`, `in_flight_max_seen` | integers, number | the numbers the program used (benchmarks-transports.md, sections 4 and 5) |

Measured (a field is `null` when the layer or case does not take it):

| Field | Type | Meaning |
| --- | --- | --- |
| `rtt_p50_us`, `rtt_p90_us`, `rtt_p99_us`, `rtt_max_us` | stat | round trip of a call, host side. A p50 that is not null needs a p99 and a max that are not null (benchmarks.md, section 6); the script refuses a file without them |
| `rtt_worst_us`, `spread_pct` | number | the worst call of all runs; (max - min) / median x 100 of `rtt_p50_us` |
| `calls_per_s`, `payload_bytes_per_s` | stat | at `in_flight`; `messages_per_s` for `thermo.publish` in the place of `calls_per_s` |
| `items_per_s`, `first_item_us` | stat | streams only |
| `encode_ns`, `decode_ns` | stat | `gen` and `codec` layers |
| `calls_total` | integer | calls of all runs together (the divisor of the totals below) |
| `tx_bytes_total`, `tx_units_total`, `rx_bytes_total`, `rx_units_total` | integer | this process, measured phase, at the transport driver (benchmarks-transports.md, section 4) |
| `allocs_per_call`, `alloc_bytes_per_call`, `alloc_method` | number or null, number or null, string | benchmarks-method.md, section 8 |
| `counters` | object | `retransmits`, `would_block`, `sessions_lost`, `refused` (all refusal counters summed): the difference over the measured phase |
| `over_100ms`, `slow_calls` | integer, array | case R: calls above 100 ms and, for the first 12, `{"n": call number, "at_ms": from the start of the run, "took_ms": duration}` |
| `rtt_histogram_us` | array | optional: `[[upper_bound_us, count], ...]` |
| `code_size` | object | `size` entries only: `text_kind` (`macho_text`, `elf_text`, `jvm_class_bytes`), `target` (`mac-arm64`, `cortex-m4`), `runtime_text_bytes`, `generated_text_bytes`, `codec_text_bytes` (numbers, not stats: a build is deterministic), `size_method` (the commands) |
| `notes` | array of strings | per entry |

## 4. An example (invented numbers, not a result)

```json
{
  "format": "tpp-link-bench/1",
  "run": {"run_id": "2026-12-29T10-00-00Z-go-go-udp", "started_utc": "2026-12-29T10:00:00Z", "finished_utc": "2026-12-29T10:07:41Z",
          "host_label": "mac-1", "command": "linkbench --role host --transport udp --case echo.200 --layer gen", "role": "host"},
  "machine": {"model": "Mac00,0", "chip": "Apple M0", "cores_performance": 6, "cores_efficiency": 6, "memory_bytes": 38654705664,
              "os": "macOS 27.2 (00A000)", "kernel": "Darwin 27.2.0", "power": "ac", "low_power_mode": false,
              "thermal_before": "nominal", "thermal_after": "nominal", "load_1min_start": 1.2,
              "clock_name": "CLOCK_UPTIME_RAW", "clock_resolution_ns": 41.7, "clock_cost_ns": 22.0},
  "software": {"link_commit": "c67f6f6", "runtime": {"name": "runtime-go", "commit": "3724592", "dirty": false},
               "toolchain": {"name": "go", "version": "go1.26.8"}, "build_flags": "go build", "release_check": true, "baseline": [],
               "codec": {"name": "google.golang.org/protobuf", "version": "v1.36.12"},
               "bench_proto_sha256": "00...", "link_lock_sha256": "00...", "peer": {"runtime": "cpp", "toolchain": "Apple clang 00"}},
  "config": {"max_packet": 1400, "max_message": 1536, "channels": 5, "max_calls": 8, "tx_slots": 4, "rx_slots": 4,
             "frag_window": 8, "stream_window": 4, "ack_timeout_ms": 400, "retries": 5, "transport_facts": ["boundaries"]},
  "results": [{
    "case": "echo.200", "layer": "gen", "transport": "udp", "transport_label": "host", "fake": false, "unit_bytes": 1400, "role": "host", "pair_id": "p-0001",
    "host_runtime": "go", "device_runtime": "cpp", "data_len_bytes": 200, "request_bytes": 203, "reply_bytes": 203,
    "in_flight": 1, "in_flight_max_seen": 1, "reading_period_ms": 0, "variant": "plain",
    "valid": true, "invalid_reason": null, "warm": true, "noisy": false, "runs": 7, "calls_per_run": 10000, "warmup_calls": 2000, "pilot_p50_us": 100.0,
    "rtt_p50_us": {"median": 100.0, "min": 98.0, "max": 104.0}, "rtt_p90_us": {"median": 120.0, "min": 115.0, "max": 130.0},
    "rtt_p99_us": {"median": 200.0, "min": 180.0, "max": 260.0}, "rtt_max_us": {"median": 900.0, "min": 600.0, "max": 3000.0},
    "rtt_worst_us": 3000.0, "spread_pct": 6.0,
    "calls_per_s": {"median": 9800.0, "min": 9600.0, "max": 10000.0}, "payload_bytes_per_s": {"median": 3980000.0, "min": 3900000.0, "max": 4060000.0},
    "items_per_s": null, "first_item_us": null, "encode_ns": {"median": 150.0, "min": 148.0, "max": 160.0}, "decode_ns": {"median": 120.0, "min": 118.0, "max": 130.0},
    "calls_total": 70000, "tx_bytes_total": 14700000, "tx_units_total": 70000, "rx_bytes_total": 14700000, "rx_units_total": 70000,
    "allocs_per_call": 12.0, "alloc_bytes_per_call": 900.0, "alloc_method": "runtime.MemStats",
    "counters": {"retransmits": 0, "would_block": 0, "sessions_lost": 0, "refused": 0},
    "over_100ms": null, "slow_calls": null, "code_size": null, "notes": []
  }],
  "notes": []
}
```

## 5. The table script

`tools/bench_tables` in this repository: Python 3, standard library only (the language of the other tools of this repository that parse data, `vectors/tools`), a folder with a `__main__.py` and modules `bt_*.py`, each at most 200 lines. Its test is `tools/test_bench_tables.sh` (two sample result files, a sample README and an expected README in `tools/testdata`; a Bazel `sh_test`), and the same command checks the README of this repository.

```
python3 -I -B tools/bench_tables [--runtime NAME[,NAME]] [--issues FILE] README.md RESULT.json...    # writes the tables
python3 -I -B tools/bench_tables --check [same arguments]                                           # writes nothing
```

Results are committed under `bench/results/` as `YYYY-MM-DD-LABEL-PAIR-TRANSPORT.json` (one per process). **The marker lines** are these two, each alone on its line in the README, once, begin before end:

```
<!-- bench-tables:begin -->
<!-- bench-tables:end -->
```

The script replaces everything between them and changes nothing else in the README; a README without the pair is refused. `--runtime` keeps only the entries whose `host_runtime` is in the list (the README of runtime-cpp takes `c,cpp`); `--issues` is the known-issues file of section 6 (default `bench/known_issues.json` beside this script's repository). Exit codes: 0 written, or current under `--check`; 1 `--check` found the README different from the JSON; 2 usage, a file it refuses, or a README without markers (the file and the reason are on stderr, nothing is written).

What it does, and refuses to do:

1. Checks every file against this format: `format`, the required fields, stats that are three numbers or null, no NaN or infinity, and the rules of benchmarks.md section 6: `transport_label` and `fake` fit the transport, a p50 has its p99 and max, an invalid entry has its reason, a board entry has `run.delivered_by` and an ESP-IDF `machine.os`, a baseline layer has its `software.baseline`. It cannot know whether a file is honest; it refuses one that does not fit.
2. Groups the files by `machine.model`, `chip`, `os` and `link_commit`. Each group has its own heading, with the commit, the runtimes and the run dates, and its own tables; files of two groups are never in one table, so no flag mixes them.
3. Prints, per transport in a group, one table headed with the transport and its `transport_label`: pair (host/device), case, layer (with the variant if it is not `plain`), p50, p99 and max, the half round trip of `echo.12`, `echo.128`, `echo.1024` (rtt p50 / 2, benchmarks.md section 3.1), calls per second, payload Mbit/s (`both ways` or `one way`) and wire bytes per call. `~` after a p50 marks `noisy`. An invalid entry prints `INVALID` and is listed under the table with its reason; a cell that does not exist prints `n/a`, never 0.
4. Wire bytes per call is (host `tx_bytes_total` + device `tx_bytes_total`) / `calls_total`, the device file found by the same `pair_id`, case, layer, transport, variant and `in_flight`; for `role: both` the one file already has both ends; with no device file it prints `n/a`. The `..._with_headers` variant of benchmarks-transports.md section 4 is not printed by this version (open).
5. Prints the generated-layer table: `gen` p50, `raw` p50, `gen_minus_raw_us`, `codec_ns` (encode plus decode of the `codec` entry of the same runtime and case) and `wrapper_us` (benchmarks.md, section 4), each `n/a` when an input is missing, and the code-size table with `text_kind` and `target` as columns (a `jvm_class_bytes` row is never computed against a `macho_text` one: nothing is subtracted across rows).
6. Prints the open known issues at the top and again above every table of the transport and device runtimes they name; prints `Board: no board run yet.` when no entry is labelled `board`; prints the notes of the files once each.
7. Never drops an entry, never averages across entries, never rounds a `null` to 0. It writes no chart: a chart is an SVG from the brand kit that another agent draws from the JSON.

## 6. The known-issues file

`bench/known_issues.json`, read by the script (`--issues`):

```json
{"format": "tpp-link-known-issues/1", "issues": [
  {"id": "mqtt-stall-c-cpp-device", "status": "open", "transport": "mqtt", "device_runtimes": ["c", "cpp"],
   "issue": "link#22", "text": "about 1 % of the calls over MQTT took 200 to 400 ms with a C or C++ device; ..."}]}
```

`status` is `open` or `fixed`; only `open` entries are printed. `device_runtimes` may be left out (any device). Changing `open` to `fixed` is a commit of its own that names the result file showing the fix (benchmarks.md, section 6, rule 4).
