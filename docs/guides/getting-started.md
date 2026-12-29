# Getting started

A lamp and an app on one computer, over UDP. You write a `.proto`, generate the code for both sides, and run them. Then a device in C++ in place of the Go one.

You need `protoc`, `protoc-gen-go`, `protoc-gen-link` on your `PATH` and Go. See [Install](install.md). The folder `lamp` sits beside the checkouts:

```text
embedded/
  link/  runtime-cpp/  runtime-go/  runtime-kotlin/  runtime-rs/
  lamp/
```

## The service

Make `lamp/proto/acme/lamp/v1/lamp.proto`. The lamp reports its level (a topic) and the app sets the brightness (a call).

```proto
syntax = "proto3";

package acme.lamp.v1;

import "google/protobuf/empty.proto";

option go_package = "example.test/lamp/gen/acme/lamp/v1;lampv1";

// A lamp that a phone or a server can switch.
service Lamp {
  // The lamp reports how bright it is.
  rpc PublishLevel(PublishLevelRequest) returns (google.protobuf.Empty);
  // The app sets the brightness; the lamp answers with what it set.
  rpc SetBrightness(SetBrightnessRequest) returns (SetBrightnessResponse);
}

message PublishLevelRequest {
  int32 percent = 1;
}

message SetBrightnessRequest {
  int32 percent = 1;
}

message SetBrightnessResponse {
  int32 percent = 1;
}
```

Make `lamp/link.yaml`. A method that returns `google.protobuf.Empty` is a call unless a rule says `topic`.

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

## Generate the code

Run it once for each side. The device gets the members it serves, the app the ones it calls. The first run writes `link.lock`, which keeps the ids stable as the service grows. Copy it next to `link.yaml` and commit it.

```sh
cd lamp
mkdir -p gen gen-device
protoc -I proto --go_out=. --go_opt=module=example.test/lamp --link_out=gen \
  --link_opt=target=go,api=service,role=host,config=link.yaml,lock=link.lock \
  proto/acme/lamp/v1/lamp.proto
cp gen/link.lock link.lock
protoc -I proto --link_out=gen-device \
  --link_opt=target=go,api=service,role=device,config=link.yaml,lock=link.lock \
  proto/acme/lamp/v1/lamp.proto
```

```text
gen/acme/lamp/v1/lamp.pb.go              the messages
gen/acme/lamp/v1/link/lamp.link.go       the app side
gen/link/link.table.go                   the table of names, ids and sizes
gen-device/acme/lamp/v1/link/lamp.link.go
gen-device/link/link.table.go            the same table, for the device
```

> [!TIP]
> `protoc` does not create its output folders, hence the `mkdir`. The [plugin README](../../plugin/README.md) has every option.

## The device

```go
// lamp/device/main.go: serves SetBrightness and publishes its level.
package main

import (
	"context"
	"fmt"
	"os"
	"sync/atomic"
	"time"

	lampv1 "example.test/lamp/gen/acme/lamp/v1"
	lamplink "example.test/lamp/gen-device/acme/lamp/v1/link"
	table "example.test/lamp/gen-device/link"
	"github.com/the-protobuf-project/runtime-go/link"
	"github.com/the-protobuf-project/runtime-go/link/udp"
)

func main() {
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	l, err := udp.Connect(ctx, "127.0.0.1:4001", table.Config(link.NewConfig()), udp.WithLocal("127.0.0.1:4000"))
	if err != nil {
		fmt.Println("lamp:", err)
		os.Exit(1)
	}
	defer l.Close()
	lamp := lamplink.UseLamp(l)

	var level atomic.Int32
	_, _ = lamp.SetBrightness.Serve(func(ctx context.Context, q *lampv1.SetBrightnessRequest) (*lampv1.SetBrightnessResponse, error) {
		level.Store(q.Percent)
		fmt.Println("lamp: brightness set to", q.Percent)
		return &lampv1.SetBrightnessResponse{Percent: q.Percent}, nil
	})

	_ = l.WaitOpen(ctx)
	for ctx.Err() == nil {
		_ = lamp.PublishLevel.Publish(ctx, &lampv1.PublishLevelRequest{Percent: level.Load()})
		time.Sleep(500 * time.Millisecond)
	}
}
```

## The app

```go
// lamp/app/main.go: reads the lamp's level and sets its brightness.
package main

import (
	"context"
	"fmt"
	"os"
	"time"

	lampv1 "example.test/lamp/gen/acme/lamp/v1"
	lamplink "example.test/lamp/gen/acme/lamp/v1/link"
	table "example.test/lamp/gen/link"
	"github.com/the-protobuf-project/runtime-go/link"
	"github.com/the-protobuf-project/runtime-go/link/udp"
)

func main() {
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	l, err := udp.Connect(ctx, "127.0.0.1:4000", table.Config(link.NewConfig()), udp.WithLocal("127.0.0.1:4001"))
	if err != nil {
		fmt.Println("app:", err)
		os.Exit(1)
	}
	defer l.Close()
	lamp := lamplink.UseLamp(l)
	if err := l.WaitOpen(ctx); err != nil {
		fmt.Println("app: no session:", err)
		os.Exit(1)
	}

	levels, _ := lamp.PublishLevel.Subscribe(ctx)
	fmt.Println("app: level", (<-levels).Percent)

	reply, err := lamp.SetBrightness.Call(ctx, &lampv1.SetBrightnessRequest{Percent: 80})
	if err != nil {
		fmt.Println("app: SetBrightness failed:", err)
		os.Exit(1)
	}
	fmt.Println("app: lamp answered", reply.Percent)

	for i := 0; i < 2; i++ {
		fmt.Println("app: level", (<-levels).Percent)
	}
}
```

## Run

```text
// lamp/go.mod
module example.test/lamp

go 1.26.4

require github.com/the-protobuf-project/runtime-go/link v0.0.0

// Nothing is published: use the checkout beside this folder.
replace github.com/the-protobuf-project/runtime-go/link => ../runtime-go/link
```

```sh
go mod tidy
go run ./device &
go run ./app
```

```text
app: level 0
app: lamp answered 80
app: level 80
app: level 80
```

The device prints one line, and stops after eight seconds:

```text
lamp: brightness set to 80
```

> [!TIP]
> To use another wire, change the `udp.Connect` line on both sides. [Transports](transports.md) has one line for each.

> [!NOTE]
> Not tried: `go mod tidy` with a network. It ran from a module cache with `GOPROXY=off`. Not tried: Linux.

## A device in C++

The same two sides, with the device in C++. This one has no generated code: both sides write by hand what the generator writes for you, which is an id and a channel for each message, a table of two names, and a four-byte payload. The device publishes a reading and serves `SetInterval`. The app reads the readings and calls `SetInterval`.

Make a folder `first-message` beside the checkouts, with `device/` and `app/` inside.

```cpp
// first-message/device/device.cc
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <span>

#include "link/drivers/udp/udp.hpp"
#include "link/platforms/os/os.h"

using namespace tpp::link;

struct Reading { std::int32_t centi_c; };   // hundredths of a degree
struct Interval { std::uint32_t ms; };

// Both messages are four bytes, copied as they are (little-endian machines). A real payload is protobuf.
template <class T>
struct FourBytes {
  static Result<std::size_t> encode(const T& v, std::span<std::byte> out) {
    if (out.size() < sizeof v) return Status::BufferTooSmall;
    std::memcpy(out.data(), &v, sizeof v);
    return sizeof v;
  }
  static Result<T> decode(std::span<const std::byte> in) {
    T v{};
    if (in.size() != sizeof v) return Status::InvalidArgument;
    std::memcpy(&v, in.data(), sizeof v);
    return v;
  }
};
template <> struct tpp::link::CodecFor<Reading> : FourBytes<Reading> {};
template <> struct tpp::link::CodecFor<Interval> : FourBytes<Interval> {};

// What the two sides agree on: ids, channels, and a table of two names.
constexpr Topic<Reading> kReading{.id = 32, .channel = 1, .acknowledged = true};
constexpr Method<Interval, Interval> kSetInterval{.id = 33, .channel = 2};
constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .max_message = 64};
constexpr Config kConfig{.names = {.count = 2, .digest = 0x7E31}, .codecs = {Codec::Raw}};

constinit Storage<kLimits> g_storage;  // the memory of the link is yours; nothing is allocated

int main() {
  auto made = udp::Connect(g_storage, "127.0.0.1:4001", kConfig, udp::Options{.bind_port = 4000});
  if (!made) { std::puts("device: cannot open UDP port 4000"); return 1; }
  const Connection link = made.value();

  std::uint32_t interval_ms = 1000;
  link->serve(kSetInterval, [&](const Interval& want, Reply<Interval> reply) -> Status {
    if (want.ms == 0) return reply.fail(Rpc::InvalidArgument);
    if (!reply.ok(want)) return Status::Busy;
    interval_ms = want.ms;
    std::printf("device: interval is now %u ms\n", static_cast<unsigned>(want.ms));
    return Status::Ok;
  });

  std::uint64_t due = 0;
  bool in_flight = false;
  int acked = 0;
  while (link.open() && acked < 5) {
    const std::uint64_t now = tpp_os_now_ms();
    if (!in_flight && now >= due && link->state() == State::Open) {
      const Reading r{2150 + acked};
      in_flight = static_cast<bool>(link->publish(kReading, r, now, [&](Rpc rpc) {
        in_flight = false;
        if (rpc == Rpc::Ok) { ++acked; std::printf("device: reading %d acknowledged\n", acked); }
      }));
      due = now + interval_ms;
    }
    const std::uint64_t next = link.pump(now);   // moves bytes; says when to come back
    link.wait(!in_flight && due < next ? due : next);
  }
  link.close();
  return 0;
}
```

```cmake
# first-message/device/CMakeLists.txt
cmake_minimum_required(VERSION 3.20)
project(first_message LANGUAGES C CXX)

# The runtime-cpp checkout beside this folder; its Link member is a CMake project of its own.
set(RUNTIME_CPP "${CMAKE_CURRENT_SOURCE_DIR}/../../runtime-cpp" CACHE PATH "runtime-cpp checkout")
set(TPP_BUILD_TESTS OFF CACHE BOOL "")
add_subdirectory("${RUNTIME_CPP}/link" runtime-cpp-link)

add_executable(device device.cc)
target_include_directories(device PRIVATE "${RUNTIME_CPP}")
target_link_libraries(device PRIVATE tpp::link tpp::link_cpp tpp::link_udp tpp_link_os)
```

```go
// first-message/app/main.go
// The app side: reads the thermometer's readings and sets its interval, over UDP.
package main

import (
	"context"
	"encoding/binary"
	"fmt"
	"os"
	"time"

	"github.com/the-protobuf-project/runtime-go/link"
	"github.com/the-protobuf-project/runtime-go/link/udp"
)

func main() {
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()

	// The same ids, channels and table of two names as the device.
	cfg := link.NewConfig(link.WithNames(link.Names{Count: 2, Digests: []uint32{0, 0, 0x7E31}}, 0))
	l, err := udp.Connect(ctx, "127.0.0.1:4000", cfg, udp.WithLocal("127.0.0.1:4001"))
	if err != nil {
		fmt.Println("app: cannot open UDP port 4001:", err)
		os.Exit(1)
	}
	defer l.Close()
	if err := l.WaitOpen(ctx); err != nil {
		fmt.Println("app: no session:", err)
		os.Exit(1)
	}

	readings, _ := link.Subscribe[[]byte](ctx, l, link.Topic{ID: 32, Channel: 1, Acknowledged: true})
	interval := link.Method{ID: 33, Channel: 2, Deadline: 2 * time.Second}
	want := binary.LittleEndian.AppendUint32(nil, 500) // 500 ms
	if got, err := link.Call[[]byte, []byte](ctx, l, interval, want); err != nil {
		fmt.Println("app: SetInterval failed:", err)
		os.Exit(1)
	} else {
		fmt.Printf("app: interval set to %d ms\n", binary.LittleEndian.Uint32(got))
	}

	for n := 0; n < 5; n++ {
		r := <-readings
		fmt.Printf("app: %.2f C\n", float64(int32(binary.LittleEndian.Uint32(r)))/100)
	}
}
```

```text
// first-message/app/go.mod
module example.test/app

go 1.26.4

require github.com/the-protobuf-project/runtime-go/link v0.0.0

// Nothing is published: use the checkout beside this folder.
replace github.com/the-protobuf-project/runtime-go/link => ../../runtime-go/link
```

Start the device, then the app.

```sh
cd first-message/device
cmake -S . -B build && cmake --build build --target device
./build/device &
cd ../app
go mod tidy && go run .
```

```text
app: interval set to 500 ms
app: 21.50 C
app: 21.51 C
app: 21.52 C
app: 21.53 C
app: 21.54 C
```

The device prints these lines as it goes, and exits after five acknowledged readings:

```text
device: interval is now 500 ms
device: reading 1 acknowledged
device: reading 2 acknowledged
device: reading 3 acknowledged
device: reading 4 acknowledged
device: reading 5 acknowledged
```

> [!NOTE]
> The CMake run prints a line that says the nanopb adapter is skipped. The thermometer needs no nanopb.

> [!TIP]
> The app subscribes before the device publishes. A publish nobody subscribed to is answered `NO_HANDLER` and never acknowledged.

Both sides must agree on the names. If the two tables differ, the link still opens and both sides are told that the names differ (`EventNamesDiffer` in Go). A call then ends with `link: unknown id`. See [Troubleshooting](troubleshooting.md).

## Next

- [Transports](transports.md): UDP, serial, Bluetooth, MQTT and CAN, one line each.
- [Calls and streams](calls.md): publish, call, stream.
- [ESP32-S3](esp32.md): the same device on a board.
