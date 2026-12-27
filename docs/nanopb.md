# nanopb with Link: from thermo.proto to the device

How the two starter devices (C and C++, runtime-cpp `link/examples/starter`) get their messages and codecs from nanopb, from the proto to the build and the sizes. Every command is the one that was run
(2026-12-27, macOS, protoc 37.0), with the paths of the machine as variables. The adapter that joins nanopb to Link is `link/adapters/nanopb` of runtime-cpp; its README has the size rule and the tests.

<p align="center">
  <img src="assets/nanopb-files.svg" alt="protoc-gen-link writes the service API and the options file; nanopb reads the options file and writes the messages; the device builds both." width="900">
</p>

| | |
| --- | --- |
| nanopb | 0.4.9.3 tested (commit 93550bb52a62), licence **zlib**, https://github.com/nanopb/nanopb |
| In these repositories? | **Not vendored**: no file of nanopb is copied into link or runtime-cpp and nothing is downloaded; a build is given the folder of a checkout. What is committed is what nanopb's generator wrote (generated code) |
| The generator needs | python3 with the `protobuf` package (it writes nothing next to nanopb with `PYTHONDONTWRITEBYTECODE=1`), and protoc |

```sh
LINK=/path/to/link RUNTIME=/path/to/runtime-cpp            # the two repositories
PLUGIN=$LINK/plugin/target/debug/protoc-gen-link            # cd $LINK/plugin && cargo build; target/release/ after cargo build --release
NANOPB=/path/to/nanopb NANOPB_VENV=/path/to/venv           # a checkout of nanopb 0.4.9.3; a python venv with the protobuf package
OUT=/path/to/output; mkdir -p $OUT/link $OUT/nanopb         # protoc does not make its output directories
cd $LINK/examples/starter
```

## 1. The Link code and the options file

`target=c+cpp+nanopb` writes the C and C++ service API, and with `nanopb` the options file of each proto (docs/generator.md section 8). The run is for the role of the device; the options file is the same for every role.

```sh
protoc --plugin=protoc-gen-link=$PLUGIN -I proto -I $LINK/plugin/tests/common \
    --link_out=$OUT/link --link_opt=target=c+cpp+nanopb,api=service,role=device,config=link.yaml \
    proto/acme/thermo/v1/thermo.proto
```

`$LINK/plugin/tests/common` holds the stand-ins for `buf/validate` and `google/api`; the real modules do as well. The same run with kiln (checked: the same bytes):
`PATH=$(dirname $PLUGIN):$PATH kiln --emit=link=$OUT/link -I proto -C link.target=c+cpp+nanopb -C link.api=service -C link.role=device -C link.config=link.yaml proto`.

## 2. nanopb

nanopb reads `PATH.options` for each proto it sees; `-I$OUT/link` is where step 1 wrote `acme/thermo/v1/thermo.options`, so one `-I` serves every file. `-x` names the protos that need no code. The proto comes as
`thermo.binpb`, the descriptor set of the starter (the same files come out of the `.proto` sources, with the comments of the proto in the headers; the copies are made from the descriptor set).

```sh
PYTHONDONTWRITEBYTECODE=1 PATH=$NANOPB_VENV/bin:$PATH protoc --plugin=protoc-gen-nanopb=$NANOPB/generator/protoc-gen-nanopb \
    --descriptor_set_in=thermo.binpb --nanopb_out=$OUT/nanopb \
    --nanopb_opt="-I$OUT/link -x buf/validate/validate.proto -x google/api/annotations.proto -x google/api/field_behavior.proto" \
    acme/thermo/v1/thermo.proto google/protobuf/duration.proto
```

It prints a few lines "Breaking circular dependency at message buf_validate_...": the descriptor set holds the `buf.validate` types, which have callbacks and are not used. `google/protobuf/duration.proto` is named because the
messages hold a `Duration`.

## 3. The files

| File | Lines | What it is |
| --- | --- | --- |
| `$OUT/link/acme/thermo/v1/thermo.service.h`, `.c`, `thermo.link.h`, `.c`, `link.table.h`, `.c` | 144, 423, 99, 44, 21, 18 | the C service API (generated, as in the starter README) |
| `$OUT/link/acme/thermo/v1/thermo.service.hpp`, `thermo.link.hpp`, `link.table.hpp` | 85, 43, 34 | the C++ service API |
| `$OUT/link/link.lock` | 24 | the lock file of the numbers (also written, not used by nanopb) |
| `$OUT/link/acme/thermo/v1/thermo.options` | 4 | the options file; the starter's has only comments (no string, bytes or repeated field) |
| `$OUT/nanopb/acme/thermo/v1/thermo.pb.h`, `.c` | 151, 30 | the messages: C structs with C names (`acme_thermo_v1_Reading`), their field tables, `TYPE_size` |
| `$OUT/nanopb/google/protobuf/duration.pb.h`, `.c` | 51, 12 | `google_protobuf_Duration` |

The starter keeps copies as `golden/starter_nanopb/PATH.golden`: the four nanopb files and the options file, shared by the C and the C++ device. `nanopb_golden_test` compares them with the golden files of the adapter and of the plugin;
`regen_nanopb.sh` runs nanopb again and compares (below).

## 4. The lines that join them (C and C++)

A nested message of proto3 has a flag in nanopb's struct (`has_reading`): the encoder writes the field only when it is true, and the decoder sets it. The devices set it on every nested message they send.
C, `codecs.h` (included by `device.c` and `host_link.c` after `thermo.service.h`; one `DEFINE` for each payload type, the bound is the generated `THERMO_LINK_*_MAX_SIZE`):

```c
#include "tpp/link/nanopb.h"                                                   /* the adapter: includes pb_encode.h and pb_decode.h */
TPP_LINK_NANOPB_DEFINE(acme_thermo_v1_PublishReadingRequest, THERMO_LINK_PUBLISH_READING_REQUEST_MAX_SIZE);   /* x5: encode, decode, size check */
static const thermo_link_codecs g_codecs = {
    .struct_size = sizeof(thermo_link_codecs), .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .publish_reading_request = TPP_LINK_NANOPB_CODEC(acme_thermo_v1_PublishReadingRequest, THERMO_LINK_PUBLISH_READING_REQUEST_MAX_SIZE),   /* x5 */
};
```

C++, `cpp/payload.hpp` (nanopb's types have C names, so the namespace names that the generated header uses are aliases; they come first, the generated header after them):

```cpp
#include "acme/thermo/v1/thermo.pb.h"                                          // nanopb's
#include "tpp/link/nanopb.hpp"                                                 // the adapter: CodecFor<T> over pb_encode and pb_decode
namespace acme::thermo::v1 { using Reading = ::acme_thermo_v1_Reading; /* ... x7 */ }
#include "acme/thermo/v1/thermo.service.hpp"                                   // generated; names the types as acme::thermo::v1::Reading
TPP_LINK_NANOPB_CODEC_FOR(acme::thermo::v1::PublishReadingRequest, acme_thermo_v1_PublishReadingRequest, acme::thermo::v1::link::kPublishReadingRequestMaxSize);   // x5
```

## 5. The build, with the path of nanopb

One variable, `TPP_NANOPB_DIR`, the folder that holds `pb.h` and `pb_encode.c`. It is never downloaded; without it a build skips what needs it, or fails with a message that names nanopb, its licence and its source.

```sh
# Bazel (in $RUNTIME): the line in the ignored user.bazelrc, or on the command line
echo "common --repo_env=TPP_NANOPB_DIR=$NANOPB" >> $RUNTIME/user.bazelrc
bazelisk test //link/examples/starter/... //link/adapters/nanopb/...        # 14 tests; add --config=asan, or --//link:streaming=false (5 skipped)
bazelisk test //... --repo_env=TPP_NANOPB_DIR=                              # no folder: the message "starter: nanopb SKIPPED ...", the golden tests still run

# CMake (the adapter and its tests: ctest -R nanopb, 4 tests)
cmake -S $RUNTIME/link -B /path/to/build -DTPP_NANOPB_DIR=$NANOPB && cmake --build /path/to/build && ctest --test-dir /path/to/build -R nanopb

# ESP-IDF 6, the four starter projects (C and C++, Bluetooth and UDP), offline; the folder is the variable, else the line of user.bazelrc
TPP_NANOPB_DIR=$NANOPB bash $RUNTIME/link/platforms/boards/esp32s3/build.sh /path/to/output
```

In a project of your own the ESP-IDF side is `starter/esp32s3/nanopb.cmake`: it reads `TPP_NANOPB_DIR` (CMake variable or environment), adds the adapter as the component `nanopb` (`EXTRA_COMPONENT_DIRS`) and the component that uses it says
`REQUIRES nanopb`. `idf.py -DTPP_NANOPB_DIR=$NANOPB set-target esp32s3 build` reads the same files; `idf.py` itself was not run, the board's script runs the same CMake.

## 6. Sizes: the direction of the check, and what nanopb costs

The generated bound (`NAME_MAX_SIZE`) is computed from the `buf.validate` bounds; nanopb's `TYPE_size` from the C struct, with every number at its full width. So nanopb's size is **equal or larger, never smaller**, and the
compile-time check of `TPP_LINK_NANOPB_DEFINE` is `TYPE_size >= MAX_SIZE` (the struct must hold every message the proto allows; `<=` would fail for correct input). The encoder writes at most `MAX_SIZE` bytes. The starter:

| Message | nanopb `TYPE_size` | generated bound | |
| --- | --- | --- | --- |
| PublishReadingRequest, ReplayReadingsResponse | 32 | 30 | `centi_celsius` (-5000 to 15000) is at most 3 bytes and the bounded `uptime` is shorter than a full `Duration`; nanopb counts every number at its full width |
| ConfigureReportingRequest, ...Response | 24 | 24 | equal |
| ReplayReadingsRequest | 11 | 2 | `count` (1 to 60) is 1 byte; nanopb counts a negative int32 (10 bytes) |

The ESP32-S3 images (ESP-IDF 6.1.0, bytes, `elf2image`; the codec by hand, then nanopb), from `link/examples/starter/README.md` in runtime-cpp:

| Project | text | data | Static RAM | Image |
| --- | --- | --- | --- | --- |
| `starter-bluetooth-c` | 364,943 / 370,799 | 90,228 / 90,956 | 32,652 / 32,652 | 455,280 / 461,872 |
| `starter-bluetooth-cpp` | 365,831 / 371,439 | 90,056 / 90,912 | 29,756 / 29,756 | 456,000 / 462,464 |
| `starter-udp-c` | 641,496 / 647,232 | 125,604 / 126,324 | 49,360 / 49,360 | 751,920 / 758,368 |
| `starter-udp-cpp` | 642,628 / 648,132 | 125,432 / 126,280 | 43,696 / 43,696 | 752,880 / 759,232 |

nanopb adds 6,352 to 6,592 bytes; its three files are 6,074 (Bluetooth) or 6,070 (UDP) of them, the generated messages 300. Static RAM does not move.

## 7. Check the copies

```sh
cd $RUNTIME/link/examples/starter
TPP_LINK_PLUGIN=$PLUGIN ./regen_nanopb.sh $NANOPB $NANOPB_VENV/bin/python3     # PASS: the 4 files of nanopb and the options file equal their copies
./regen_nanopb.sh                                                              # without the folder and the python: SKIPPED, compares nothing, exit 0
```

Not proved: `idf.py` itself (the board's script runs the same CMake files); any nanopb other than 0.4.9.3; the stack that `pb_encode` and `pb_decode` use; a flashed board.
