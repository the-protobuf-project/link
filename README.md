<p align="center">
  <img src="docs/assets/logo.svg" alt="Link" width="140">
</p>

<h1 align="center">Link</h1>

<p align="center">
  Typed messages and calls between a device and anything else.<br>
  One <code>.proto</code> in, any wire out.
</p>

<p align="center">
  <a href="#link"><img src="https://img.shields.io/badge/status-in%20development-DB4236" alt="Status: in development"></a>
  <a href="#install"><img src="https://img.shields.io/badge/homebrew-with%20first%20release-FCC005" alt="Homebrew: with the first release"></a>
  <a href="#install"><img src="https://img.shields.io/badge/languages-C%20%7C%20C%2B%2B%20%7C%20Kotlin%20%7C%20Swift%20%7C%20Go%20%7C%20Rust-4186F5" alt="Languages: C, C++, Kotlin, Swift, Go, Rust"></a>
  <a href="docs/guides/transports.md"><img src="https://img.shields.io/badge/wires-Bluetooth%20%7C%20USB%20%7C%20Wi--Fi%20%7C%20MQTT%20%7C%20CAN-0F9C58" alt="Wires: Bluetooth, USB, Wi-Fi, MQTT, CAN"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="License: Apache 2.0"></a>
  <!-- Enable when the first release exists:
  <a href="https://github.com/the-protobuf-project/link/releases"><img src="https://img.shields.io/github/v/release/the-protobuf-project/link" alt="Latest release"></a>
  <a href="https://github.com/the-protobuf-project/link/actions/workflows/ci.yml"><img src="https://github.com/the-protobuf-project/link/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  -->
</p>

> [!WARNING]
> **Link is under development.** Nothing is released yet, and names and formats can still change. Do not use it in a product.

Write a `.proto`. Link generates the code for both sides and carries the messages over Bluetooth, USB, Wi-Fi, MQTT or CAN.

<p align="center"><img src="docs/assets/pipeline.svg" width="814" alt="A .proto becomes typed code for the device and for the app or backend, and Link carries the messages between them over Bluetooth, USB, Wi-Fi, MQTT or CAN."></p>

## Install

```sh
brew install protobuf
brew install --cask the-protobuf-project/tap/protoc-gen-link
```

> [!NOTE]
> The Homebrew package comes with the first release. Until then, [build it from source](docs/guides/install.md#build-from-source).

Then add the library for what you build. The paths point at checkouts beside your project ([all languages](docs/guides/install.md#libraries-from-a-checkout)).

**A device in C or C++** ([guide](docs/guides/install.md#c-and-c))

```cmake
set(TPP_BUILD_TESTS OFF CACHE BOOL "")
add_subdirectory(../runtime-cpp/link runtime-cpp-link)
target_include_directories(device PRIVATE ../runtime-cpp)
target_link_libraries(device PRIVATE tpp::link tpp::link_cpp tpp::link_udp tpp_link_os)
```

**An ESP32-S3** ([guide](docs/guides/esp32.md))

```cmake
list(APPEND EXTRA_COMPONENT_DIRS "../runtime-cpp/link/platforms/boards/esp32s3/tpp_link")  # before project()
idf_component_register(SRCS "main.cpp" INCLUDE_DIRS "." REQUIRES tpp_link)
```

**An Android or iPhone app** ([Android](docs/guides/install.md#kotlin), [iPhone](docs/guides/install.md#swift))

```text
Android, MODULE.bazel:  bazel_dep(name = "tpp_runtime_kotlin", version = "0.0.0")  plus a git_override
iPhone, Package.swift:  .package(path: "../runtime-swift")
```

**A backend in Go, Rust or Kotlin** ([Go](docs/guides/install.md#go), [Rust](docs/guides/install.md#rust), [Kotlin](docs/guides/install.md#kotlin))

```text
Go, go.mod:       replace github.com/the-protobuf-project/runtime-go/link => ../runtime-go/link
Rust, Cargo.toml: tpp-link = { path = "../runtime-rs/link", features = ["program", "udp", "protobuf"] }
```

## Quick start

**1. Describe the service** in `proto/acme/lamp/v1/lamp.proto`:

```proto
// A lamp that a phone or a server can switch.
service Lamp {
  // The lamp reports how bright it is.
  rpc PublishLevel(PublishLevelRequest) returns (google.protobuf.Empty);
  // The app sets the brightness; the lamp answers with what it set.
  rpc SetBrightness(SetBrightnessRequest) returns (SetBrightnessResponse);
}
```

**2. Say what is a report and what is a call** in `link.yaml`:

```yaml
version: v1
max_message: 64
methods:
  - match: "acme.lamp.v1.Lamp.PublishLevel"
    kind: topic
    direction: device_to_host
  - match: "acme.lamp.v1.Lamp.SetBrightness"
    kind: call
    deadline_ms: 2000
```

**3. Generate the code** for the app side. `protoc-gen-go` writes the messages, `protoc-gen-link` the typed calls. Commit `link.lock`: it keeps the ids stable.

```sh
mkdir -p gen
protoc -I proto --go_out=. --go_opt=module=example.test/lamp --link_out=gen \
  --link_opt=target=go,api=service,role=host,config=link.yaml,lock=link.lock \
  proto/acme/lamp/v1/lamp.proto
cp gen/link.lock link.lock
```

**4. Use it.** This is the app in Go:

```go
l, err := udp.Connect(ctx, "127.0.0.1:4000", table.Config(link.NewConfig()), udp.WithLocal("127.0.0.1:4001"))
lamp := lamplink.UseLamp(l)
_ = l.WaitOpen(ctx)

levels, _ := lamp.PublishLevel.Subscribe(ctx)
reply, err := lamp.SetBrightness.Call(ctx, &lampv1.SetBrightnessRequest{Percent: 80})
```

To use another wire, change the `Connect` line. The complete example, with the device, is in [Getting started](docs/guides/getting-started.md).

The `.proto` and `link.yaml` are shared and each side generates its own code. If the two sides were generated from different files, the link still opens, and both sides are told that the names digest differs.

## Runtimes

| Language | Repository | Use it for | Wires |
| --- | --- | --- | --- |
| C, C++ | [runtime-cpp](https://github.com/the-protobuf-project/runtime-cpp) | A device | UDP, serial, Bluetooth (peripheral), MQTT, CAN, memory |
| Kotlin | [runtime-kotlin](https://github.com/the-protobuf-project/runtime-kotlin) | An Android app, a backend | UDP, MQTT, memory, Bluetooth (central, Android) |
| Swift | runtime-swift | An iPhone or Mac app | UDP, memory, Bluetooth (central) |
| Go | [runtime-go](https://github.com/the-protobuf-project/runtime-go) | A backend, a tool | UDP, serial, MQTT, CAN, memory, Bluetooth (with your own client) |
| Rust | [runtime-rs](https://github.com/the-protobuf-project/runtime-rs) | A backend, a tool | UDP, serial, MQTT, memory |

## Protocols

| Wire | Choose it when | You need | Tried on |
| --- | --- | --- | --- |
| Bluetooth | A phone talks to a device nearby | A Bluetooth LE radio on the device | A board with a phone; a computer with a fake radio |
| USB and serial | A cable joins the device and a computer | A serial port or a USB socket | A board; a computer |
| UDP over Wi-Fi | A few devices on one network | An IP network | A board on its own network; a computer |
| MQTT | Many devices and a server | An MQTT 5 broker | A board with a test broker; a computer |
| CAN | Devices share a CAN bus | A CAN adapter | Simulated: no bus yet |
| Memory | Tests: both sides in one process | Nothing | A computer |

## Backends

A server talks to a device directly over UDP, or through an MQTT broker when there are many devices. This Go backend waits for a device on the broker and calls it:

```go
host, _ := mqtt.Listen(ctx, table.Config(link.NewConfig()), mqtt.WithBroker("tcp://127.0.0.1:1883"))
l, id, _ := host.Accept(ctx) // the first device that speaks
_ = l.WaitOpen(ctx)
lamp := lamplink.UseLamp(l)
reply, err := lamp.SetBrightness.Call(ctx, &lampv1.SetBrightnessRequest{Percent: 80})
fmt.Println(id, reply.GetPercent(), err)
```

<p align="center"><img src="docs/assets/backends.svg" width="900" alt="Devices connect to an MQTT broker and a backend talks to all of them through it; the backend can also talk to one device directly over UDP, and an app talks to a device directly, for example over Bluetooth."></p>

## Guides

| Guide | What you do |
| --- | --- |
| [Install](docs/guides/install.md) | Build from source and add a library to your project |
| [Getting started](docs/guides/getting-started.md) | Run a device and an app on one computer |
| [Transports](docs/guides/transports.md) | Bluetooth, USB, Wi-Fi, MQTT and CAN, and what works in which language |
| [Calls and streams](docs/guides/calls.md) | Publish, call, stream, and handle errors and reconnects |
| [ESP32-S3](docs/guides/esp32.md) | Put it on a board |
| [Encryption](docs/guides/encryption.md) | Protect a link with a shared key |
| [Firmware updates](docs/guides/updates.md) | Send new firmware to a device |
| [Tracing](docs/guides/tracing.md) | See where the time of a call goes |
| [Troubleshooting](docs/guides/troubleshooting.md) | Common errors and their fixes |

> [!CAUTION]
> Encryption has had no independent security review. It is off by default.

## Benchmarks

<!-- bench-tables:begin -->
No result file yet, and no board run yet. Known issue: link#22 (`mqtt`).
<!-- bench-tables:end -->

Results come with the first measured run. [How we measure](docs/benchmarks.md).

## Reference

[Wire specification](docs/spec.md) · [What Link promises](docs/promises.md) · [API](docs/api.md) · [Generator](docs/generator.md) · [Test vectors](docs/vectors.md) · [Examples](examples)

## License

[Apache 2.0](LICENSE)
