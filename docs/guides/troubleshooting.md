# Troubleshooting

The texts below are real. Each was printed by a program, except the rows that say "source", which are read from the code and were not seen.

| You see | Why | Fix |
| --- | --- | --- |
| `host: FAILED in phase 0: no session within 10s: context deadline exceeded` | The starter host found no device. | Start the device first, and cross the ports: device `4000 4001`, host `4001 4000`. |
| `device: cannot bind the port` | The device's UDP port is taken, often by an earlier device. | Stop it, or pick other ports. |
| `dial udp 127.0.0.1:4001->127.0.0.1:4000: bind: address already in use` | The local port of the Go app is taken. | Stop the other program, or change `udp.WithLocal`. |
| `link: not open` | A Go call before the session opened, or after it was lost. | `l.WaitOpen(ctx)` first. After a loss, wait for `EventOpen` and retry. |
| `link: call ended with status 14` | The session was lost during the call (`UNAVAILABLE`). | Retry once the session opens, if the call is safe to repeat. |
| `link: call ended with status 12` | The peer serves no such id (`UNIMPLEMENTED`). | `Serve` the method on the peer. Use the same ids at both ends. |
| `link: publish ended with status 12` (source) | Nobody subscribed on the peer (`NO_HANDLER`). | Subscribe before the other side publishes. |
| `link: unknown id` | The ids or the tables of the two sides differ. The link opened and sent `EventNamesDiffer`. | Make both links with the `Config` of the same generated table. |
| `context deadline exceeded` from `WaitOpen` | The peer is not there. Over MQTT, the broker is not reachable: `Connect` returned with no error. | Start the peer or the broker. Check the address and the ports. |
| `link/bluetooth: not implemented` | The Go runtime has no Bluetooth yet. | Use another wire, or the Kotlin or Swift runtime as the central. |
| `event: securityRefused(status: "auth")`, and the state stays `established` (Swift) | The two ends have different keys, or one has none. | Give both the same 32-byte key and key id. |
| `Error: Elapsed(())` from a `timeout` around `wait_open` (Rust) | The peer is not there, or a protected link was refused. | Start the peer. Compare the keys. Read the events. |
| `protoc-gen-link: program not found or is not executable` | `protoc` cannot find the plugin. | Pass `--plugin=protoc-gen-link=PATH`, or put `target/release` on `PATH`. |
| `unknown target "swift" (c, cpp, contract, kotlin, go, rust, nanopb)` | The generator has no Swift target. | Write the ids by hand (see the runtime-swift README), or use another target. |
| `go: the payload types of this file have no Go package; set option go_package in the proto, or go_packages in link.yaml` | The Go target cannot name the package of the messages. | Add `option go_package`, or `go_packages:` in `link.yaml`. |
| `protoc-gen-link: warning: ... returns google.protobuf.Empty and no rule of link.yaml names it: it became an acknowledged call, host to device` | A method that returns `Empty` is a call by default. | Add the rule with `kind: topic` and `direction: device_to_host` that the warning prints. |
| `replacement directory ../../nowhere/runtime-go/link does not exist` | The `replace` in `go.mod` points at no checkout. | Fix the path, or clone the runtime next to your project. |
| `add_subdirectory given source ".../runtime-cpp/link" which is not an existing directory` | CMake cannot find runtime-cpp. | Clone it next to your project, or set `-DRUNTIME_CPP=...`. |
| `nanopb adapter: SKIPPED, no nanopb folder was given` | Only a notice. The C and C++ starter devices need nanopb. | Pass `-DTPP_NANOPB_DIR=/path/to/nanopb` if you need it. |
| `` error: the crate `tpp-link` could not be found in registry index. `` | Nothing is published. | Use a path dependency. |
| `Dependencies could not be resolved because no versions of 'runtime-swift' match the requirement 1.0.0..<2.0.0` | Nothing is tagged or published. | Use a path dependency, or `branch: "main"`. |
| `Caught error: PeerMissing()` in the `linkpeer` tests of Swift | The tests look for `.build/debug/linkpeer`, and another `--scratch-path` hides it. | Run `swift test` with the default `.build`. |
| `the session is not open` (Kotlin, source) | A send before `Open`, or after the session was lost. | Wait for `link.state.first { it is LinkState.Open }`. |
| A phone cannot subscribe, status 133 (ESP32-S3) | The phone keeps an old bond of the board. | Forget the board in the phone's Bluetooth settings after every flash. |

If your text is not here, read the status codes of [the specification](../spec.md) and the events of your runtime. Then open an issue with the text and the runtime you used.

See also: [Transports](transports.md), [Calls and streams](calls.md), [ESP32-S3](esp32.md).
