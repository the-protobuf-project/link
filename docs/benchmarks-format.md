# Link benchmarks: the result format

Part of the benchmark definition (benchmarks.md). Every benchmark program of every runtime writes this one JSON, and only the table script reads it. Nothing here has been run; the example in section 4 has invented numbers that show the shape and are not results.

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
| `run` | object | `run_id` (string, unique), `started_utc` and `finished_utc` (RFC 3339, Z), `host_label` (the operator's label, never a host name), `command` (the command line, without secrets), `role` (`host`, `device` or `both`) |
| `machine` | object | `model`, `chip`, `cores_performance`, `cores_efficiency`, `memory_bytes`, `os` (name and build), `kernel`, `power` (`ac` or `battery`), `low_power_mode` (bool), `thermal_before`, `thermal_after` (`pmset -g therm` summarised: `nominal` or the warning text), `load_1min_start`, `clock_name`, `clock_resolution_ns`, `clock_cost_ns` |
| `software` | object | `link_commit` (this repository), `runtime` (`name`, `commit`, `dirty`), `toolchain` (`name`, `version`, `vm_flags` for the JVM), `build_flags` (the flags really used, one string), `release_check` (bool, section 1 of benchmarks-method.md), `codec` (`name`, `version`), `bench_proto_sha256`, `link_lock_sha256`, `peer` (the other end's `runtime` and `toolchain`, or null) |
| `config` | object | the Link configuration of this end: `max_packet`, `max_message`, `channels`, `max_calls`, `tx_slots`, `rx_slots`, `frag_window`, `stream_window`, `ack_timeout_ms`, `retries`, `transport_facts` (list of names) |
| `results` | array | the entries of section 3 |
| `notes` | array of strings | free text for the reader (a rule that could not be followed, a transport detail); the script prints it under the table |

## 3. The fields of a result entry

Identity (what was run):

| Field | Type | Meaning |
| --- | --- | --- |
| `case` | string | `thermo.configure`, `thermo.publish`, `thermo.replay`, `echo.s`, `echo.m`, `echo.l`, `feed.s` (and `.m`, `.l`), `sink.s` (and `.m`, `.l`), `echo.s.reading250` |
| `layer` | string | `gen`, `raw`, `codec` or `size` (benchmarks.md, section 4) |
| `transport` | string | `memory`, `udp`, `serial_pty`, `mqtt`, `can_udp`, `bluetooth_fake` (computers); `bluetooth`, `serial_usb`, `udp_wifi`, `mqtt_wifi` (board programs, benchmarks-boards.md); `none` for `codec` and `size` |
| `fake` | bool | true for `bluetooth_fake` |
| `unit_bytes` | integer | the transport unit size of benchmarks-transports.md section 1 |
| `role`, `pair_id` | string | `host`, `device` or `both`; the join key |
| `host_runtime`, `device_runtime` | string | `c`, `cpp`, `go`, `kotlin`, `rust`, `swift` |
| `data_len_bytes`, `request_bytes`, `reply_bytes` | integer | the length of `data`, and the encoded sizes the program measured (`reply_bytes` per item for streams) |
| `in_flight` | integer | 1 or 8 (1 for streams) |
| `reading_period_ms` | integer | 0, or 250 in case R |
| `variant` | string | `plain` (benchmarks-method.md, section 6); anything else is a named variant |

Validity (every entry has these; an invalid entry is kept and printed as invalid):

| Field | Type | Meaning |
| --- | --- | --- |
| `valid`, `invalid_reason` | bool, string or null | false when a call failed or was lost, a session was lost, retransmits were not 0 on a clean transport, the reply was not the request, or `warm` is false |
| `warm`, `noisy` | bool | the warm-up check passed; `spread_pct` of `rtt_p50_us` above 10 |
| `runs`, `calls_per_run`, `warmup_calls`, `pilot_p50_us`, `in_flight_max_seen` | integers, number | the numbers the program used (benchmarks-transports.md, sections 4 and 5) |

Measured (a field is `null` when the layer or case does not take it):

| Field | Type | Meaning |
| --- | --- | --- |
| `rtt_p50_us`, `rtt_p90_us`, `rtt_p99_us`, `rtt_max_us` | stat | round trip of a call, host side |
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
          "host_label": "mac-1", "command": "linkbench --role host --transport udp --case echo.m --layer gen", "role": "host"},
  "machine": {"model": "Mac00,0", "chip": "Apple M0", "cores_performance": 6, "cores_efficiency": 6, "memory_bytes": 38654705664,
              "os": "macOS 27.2 (00A000)", "kernel": "Darwin 27.2.0", "power": "ac", "low_power_mode": false,
              "thermal_before": "nominal", "thermal_after": "nominal", "load_1min_start": 1.2,
              "clock_name": "CLOCK_UPTIME_RAW", "clock_resolution_ns": 41.7, "clock_cost_ns": 22.0},
  "software": {"link_commit": "c67f6f6", "runtime": {"name": "runtime-go", "commit": "3724592", "dirty": false},
               "toolchain": {"name": "go", "version": "go1.26.8"}, "build_flags": "go build", "release_check": true,
               "codec": {"name": "google.golang.org/protobuf", "version": "v1.36.12"},
               "bench_proto_sha256": "00...", "link_lock_sha256": "00...", "peer": {"runtime": "cpp", "toolchain": "Apple clang 00"}},
  "config": {"max_packet": 1400, "max_message": 1536, "channels": 5, "max_calls": 8, "tx_slots": 4, "rx_slots": 4,
             "frag_window": 8, "stream_window": 4, "ack_timeout_ms": 400, "retries": 5, "transport_facts": ["boundaries"]},
  "results": [{
    "case": "echo.m", "layer": "gen", "transport": "udp", "fake": false, "unit_bytes": 1400, "role": "host", "pair_id": "p-0001",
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

Name and place: `tools/bench_tables.py` in this repository (Python 3, standard library only, run with `python3 -I`; at most 200 lines like every hand-written file here, so it is split into modules under `tools/bench_tables/` if it grows). It is written later. Results are committed under `bench/results/` as `YYYY-MM-DD-LABEL-PAIR-TRANSPORT.json` (one per process), and the tables are generated, never edited, into `docs/benchmarks-results/`: one file per transport (`memory.md`, `udp.md`, `serial_pty.md`, `mqtt.md`, `can_udp.md`, `bluetooth_fake.md`) and `summary.md`, each at most 200 lines.

```
python3 -I tools/bench_tables.py bench/results/*.json --out docs/benchmarks-results
python3 -I tools/bench_tables.py --check bench/results/*.json     # validates format and rules, prints nothing when all pass
```

What it does, and refuses to do:

1. Checks every file against this format (`--check`): required fields, units in names, `format` string; a file that fails is named and the run stops.
2. Joins host and device files by `pair_id` and computes `wire_bytes_per_call` = (host + device `tx_bytes_total`) / `calls_total`, `units_per_call`, `wire_bytes_with_headers_per_call` (benchmarks-transports.md, section 4), and the sum of both ends' allocations per call.
3. Prints, per transport, a table per case: rows = pairs (the runtime with itself first, then the C++ device with each host), columns = the numbers of benchmarks-transports.md section 4 as `median (min to max)`, with a mark for `noisy`. Cells that do not exist print `n/a`; invalid ones print `INVALID` with the reason; a fake transport prints `fake` in its title and is never put in a table with a real one.
4. Prints the generated-layer differences with their inputs beside them (benchmarks.md, section 4): `gen_minus_raw_us`, `codec_ns`, `wrapper_us`, per runtime and case, and the code-size table with `text_kind` and `target` in its heading (a `jvm_class_bytes` row is never compared with a `macho_text` one).
5. Prints under every table the machine, the versions and the `notes` of the files it used, and refuses to mix files with different `machine` or `software.link_commit` in one table unless `--allow-mixed` is given, which it then prints in the heading.
6. Never drops an entry, never averages across entries, never rounds a `null` to 0.
