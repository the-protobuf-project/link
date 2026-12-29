# Install

Homebrew first. Until the first release, build from source.

## Homebrew

```sh
brew install protobuf protoc-gen-go
brew install --cask the-protobuf-project/tap/protoc-gen-link
```

> [!NOTE]
> Not tried: the cask does not exist yet. It comes with the first release, and the tap has no `protoc-gen-link` entry today. Use [Build from source](#build-from-source).

## Build from source

Write the branch or tag once. Every command below reads these two lines.

```sh
REF=pairing           # branch or tag of link, runtime-cpp and runtime-kotlin
GO_RS_REF=feat/link   # branch or tag of runtime-go and runtime-rs
```

Clone the repositories side by side. The runtimes look for `link` beside them.

```sh
mkdir embedded && cd embedded
git clone -b "$REF"       https://github.com/the-protobuf-project/link.git
git clone -b "$REF"       https://github.com/the-protobuf-project/runtime-cpp.git
git clone -b "$REF"       https://github.com/the-protobuf-project/runtime-kotlin.git
git clone -b "$GO_RS_REF" https://github.com/the-protobuf-project/runtime-go.git
git clone -b "$GO_RS_REF" https://github.com/the-protobuf-project/runtime-rs.git
```

> [!NOTE]
> Not tried: `git clone` from GitHub. The sources were taken from local checkouts at their latest commit. runtime-swift has no remote yet; use a local checkout.

Build the plugin. `protoc-gen-link` has no dependencies, so `cargo` alone builds it.

```sh
cd link/plugin && cargo build --release
export PATH="$PWD/target/release:$PATH"
```

The plugin is `target/release/protoc-gen-link`. `protoc` finds it on `PATH`.

Install what the runtimes you pick need.

| Tool | For | Version |
| --- | --- | --- |
| `protoc`, `protoc-gen-go` | Running the plugin; the Go messages | protoc 37.0 |
| Rust (`cargo`) | The plugin; the Rust runtime | 1.99 or newer |
| CMake and a C++20 compiler | The C and C++ runtime | CMake 3.20 or newer |
| Go | The Go runtime | 1.26.4 or newer |
| Swift | The Swift runtime | 6.4 or newer |
| Bazelisk and a JDK 17 or newer | The Kotlin runtime | Bazel 9.4.0 |
| ESP-IDF | The ESP32-S3 | 6.1.0 |

```sh
brew install protobuf protoc-gen-go cmake go rust bazelisk   # Swift comes with Xcode
```

> [!NOTE]
> Not tried: this install line, and Linux. The runtimes' READMEs say Linux has not been tried.

## Libraries from a checkout

Nothing is published to a registry: no crates.io, Maven, Go proxy tag or Swift package index entry. Each runtime is used from the checkout beside your project. The paths below are from a project folder inside `embedded/`.

### C and C++

```cmake
set(TPP_BUILD_TESTS OFF CACHE BOOL "")
add_subdirectory(../runtime-cpp/link runtime-cpp-link)
target_include_directories(device PRIVATE ../runtime-cpp)
target_link_libraries(device PRIVATE tpp::link tpp::link_cpp tpp::link_udp tpp_link_os)
```

Add `tpp::link_serial` or `tpp::link_memory` for the other drivers. A [complete device](getting-started.md#a-device-in-c) is in Getting started.

### ESP32-S3

```cmake
list(APPEND EXTRA_COMPONENT_DIRS "../runtime-cpp/link/platforms/boards/esp32s3/tpp_link")  # before project()
idf_component_register(SRCS "main.cpp" INCLUDE_DIRS "." REQUIRES tpp_link)
```

```sh
idf.py set-target esp32s3 build
```

PlatformIO uses `runtime-cpp/link/library.json` (ESP32-S3 only).

> [!NOTE]
> Not tried: ESP-IDF and PlatformIO, here. The [ESP32-S3 guide](esp32.md) says what has run on a board.

### Kotlin

In `MODULE.bazel`, with the commit you want:

```starlark
bazel_dep(name = "tpp_runtime_kotlin", version = "0.0.0")
git_override(
    module_name = "tpp_runtime_kotlin",
    commit = "<commit>",
    remote = "https://github.com/the-protobuf-project/runtime-kotlin.git",
)
```

In `.bazelrc`, build with a JDK of 17 or newer:

```text
common --java_runtime_version=local_jdk
common --tool_java_runtime_version=local_jdk
```

Then depend on `@tpp_runtime_kotlin//link`, `@tpp_runtime_kotlin//link/core:api` and one driver: `//link/drivers/udp`, `//link/drivers/mqtt` or `//link/drivers/memory`. For Android add `//android/bluetooth/link:android_link`.

> [!NOTE]
> Not tried: Bazel, here, and the Android labels from outside the repository. There is no Gradle build and no Maven artifact.

### Swift

```swift
// Package.swift
dependencies: [.package(path: "../runtime-swift")],
// targets: .product(name: "Link", package: "runtime-swift"), and one of
// LinkUDP, LinkMemory, LinkBluetooth (LinkSecurity for encryption)
```

The package needs iOS 18 or macOS 15 and Swift tools 6.4. `target=swift` writes the typed calls; the [quick start of runtime-swift](https://github.com/the-protobuf-project/runtime-swift/blob/main/docs/guides/getting-started.md) shows them.

### Go

```sh
go mod edit -require=github.com/the-protobuf-project/runtime-go/link@v0.0.0 \
            -replace=github.com/the-protobuf-project/runtime-go/link=../runtime-go/link
go mod tidy
```

Import `github.com/the-protobuf-project/runtime-go/link` and a transport package: `link/udp`, `link/serial`, `link/mqtt`, `link/can` or `link/memory`.

### Rust

```toml
# Cargo.toml
tpp-link = { path = "../runtime-rs/link", features = ["program", "udp", "protobuf"] }
```

The library is imported as `link`. Add the feature `serial` for a serial line.

> [!NOTE]
> The Rust crate built and its tests ran on 2026-12-28. Not tried: a program of your own with a path dependency.

## Next

[Getting started](getting-started.md) runs a device and an app on one computer.
