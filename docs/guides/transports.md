# Transports

Open a link over Bluetooth, USB, serial, UDP, MQTT, CAN or memory. `Connect` opens the wire and owns it. `Use` borrows a wire you already hold and never closes it. To change the wire, change one line. The messages, the calls and the generated code stay as they are.

What works in which language is the [table at the end](#what-works-where).

## Bluetooth

The device is the peripheral. It advertises a name, and the phone connects to it.

```cpp
constinit tpp::link::bluetooth::Memory<> g_bluetooth;   // the binding's bytes; declare it before the Storage
constinit tpp::link::Storage<kLimits> g_storage;

auto made = tpp::link::bluetooth::Connect(g_storage, g_bluetooth, "tpp-thermometer", kConfig);
```

Choose it to reach a device from a phone with no network. The phone is the central: Kotlin on Android (`Bluetooth.connect(context, device, config, scope, options)`) and Swift on iPhone (`Bluetooth.connect(device, via: central, config:)`). Android asks for `BLUETOOTH_SCAN` and `BLUETOOTH_CONNECT`. On a computer, the C++ driver is a stub and answers `Unsupported`.

> [!NOTE]
> A phone that bonded with a board keeps its half of the bond. After you flash the board again, forget it in the phone's Bluetooth settings. Details are in the [ESP32-S3 guide](esp32.md).

Not tried: Swift on an iPhone or in a simulator. It ran only against a fake peripheral.

## USB and serial

A serial line carries a byte stream, so Link frames it itself. Here is the app side in Go. On a board with a USB socket, the device side is `serial::Connect(g_storage, "usb", kConfig)`, and its `Limits` need `.stream = true`.

```go
l, err := serial.Connect(ctx, "/dev/cu.usbmodem1101", cfg, serial.WithBaud(115200))
```

Choose it for a device on your desk, or a wired link to a gateway. It needs no network and no broker. On Linux the port has a name like `/dev/ttyACM0`.

Not tried: Go against a real serial port. The C++ program on a computer ran against the ESP32-S3's USB socket, and Go ran on a pty.

## UDP over Wi-Fi

```go
l, err := udp.Connect(ctx, "192.0.2.7:4000", cfg, udp.WithLocal(":4001"))
```

The address is the device's. Each side binds a port and names the other's, so the two programs cross their ports. A backend that serves many devices uses `udp.Listen` and `Accept`: the first datagram of a device makes its link. The device side is `udp::Connect(g_storage, "192.0.2.9:4001", kConfig, udp::Options{.bind_port = 4000})`.

Choose it when the device and the app share a network. The unit is 24 to 1400 bytes. UDP loses, repeats and reorders datagrams, and Link repairs that.

Not tried: UDP through a router. The board ran on its own Wi-Fi network, with a computer as its client.

## MQTT

```go
l, err := mqtt.Connect(ctx, cfg, mqtt.WithBroker("tcp://127.0.0.1:1883"), mqtt.WithDeviceID("thermo-001"))
```

Needs an MQTT 5 broker. Each unit is one PUBLISH, on `tpp/link/<device_id>/from-device` and `.../to-device`. A host listens to many devices with `mqtt.Listen`. Choose it when devices reach you across networks, through a broker you already run.

`Connect` returns before the broker answers. With no broker, `WaitOpen` waits until its context ends (`context deadline exceeded`).

> [!WARNING]
> Known issue, link#22: about 1 % of the calls over MQTT took 200 to 400 ms with a C or C++ device. The fix is in runtime-cpp and is not measured on a board yet.

Not tried: any broker except the Go test broker of runtime-go, and TLS. On an ESP32-S3, 3,946 calls over MQTT were answered correctly on 2026-12-28, before the fix of the known issue.

## CAN

```go
l, err := can.Connect(ctx, "can0", cfg, can.WithIDs(0x120, 0x121))   // SocketCAN, Linux only
```

Needs a CAN interface: SocketCAN on Linux, or an adapter that speaks the slcan text protocol (`"slcan:/dev/cu.usbmodem1101@57600"`, classic frames only). The two numbers are the ids of this node's frames and of its peer's. The C driver (`tpp_link_can_connect`) has ports for SocketCAN, ESP-IDF and Zephyr. Choose it for a vehicle or a machine that already has a bus.

Not tried: a real adapter or bus. Two links on a simulated bus ran in Go and published a message.

## Memory

```go
w := memory.NewWire()
a, _ := memory.Connect(ctx, w.A(), cfg)
b, _ := memory.Connect(ctx, w.B(), cfg)
```

Two links in one process, for tests. The wire can drop, repeat, reorder and delay units from a seed.

## What works where

| | C | C++ | Kotlin | Swift | Go | Rust | Tried |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bluetooth | yes | yes | yes | yes | with your own client | no | Board, once (C++ device, Android phone). Swift and Go: simulated |
| USB and serial | yes | yes | no | no | yes | yes | Board (C++ device). Computer, through a pty |
| UDP over Wi-Fi | yes | yes | yes | yes | yes | yes | Board (C++ device, the board's own network). Computer |
| MQTT | yes | yes | yes | no | yes | yes | Board (C++ device, test broker). Computer |
| CAN | yes | yes (C functions) | no | no | yes | no | Simulated. No real adapter or bus |
| Memory (tests) | yes | yes | yes | yes | yes | yes | Computer |
| Streams | yes | yes | yes | yes | yes | yes | Computer |
| Encryption | yes | yes | yes | yes | yes | yes | Computer |
| Firmware updates | yes | yes | host only | host only | host only | host only | Computer, fake flash. No board |
| Call tracing | yes | yes | yes | yes | yes | yes | Computer |

- **yes**: committed, with tests. **no**: not built.
- Bluetooth in Go has no Bluetooth stack of its own: the program gives Link a connected client.
- **Tried** says the furthest a wire went. *Board* is an ESP32-S3 run in the [record](https://github.com/the-protobuf-project/runtime-cpp/blob/HEAD/link/examples/esp32s3/README.md). *Computer* is a run on one Mac. *Simulated* is a bus or radio that is software.
- C and C++ are the device side. Bluetooth there is the peripheral. In Kotlin and Swift it is the central: Kotlin on Android only, Swift for iOS and macOS.
- The CAN driver has no C++ wrapper yet: C++ calls the C functions.
- Firmware updates in Kotlin, Swift, Go and Rust are the host side: they send. The device side is C.
- Go and Rust are for macOS, Linux and Windows, serial ports included (`COM3` on Windows). Their tests run on all three. A real serial port on Windows has not been tried.
- Not tried by anyone: the other runtimes on Linux and Windows, an iPhone, a real CAN bus, TLS.

See also: [Calls and streams](calls.md), [Encryption](encryption.md), [the runtime libraries](../../README.md#install).
