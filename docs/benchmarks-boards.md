# Link benchmarks: the board programs

Part of the benchmark definition (benchmarks.md). The programs here run on an ESP32-S3 and are run by someone else: nothing is built or flashed by the author of this file, and nothing here has been run. The test hardware of the project is an ESP32-S3 board and a phone (Pixel 9 Pro, Android 17); the person who runs a case writes down what they really used (section 5).

Board numbers come only from a run of this program that the board's owner delivers (benchmarks.md, section 6): the file has `transport_label` `board` and `run.delivered_by`, a short label of the owner (never a name or an address) that the owner or the host program's `--delivered-by` writes. Nobody else, and no session without the board, writes such a file or fills such a cell.

The board is always the **device** (it serves `EchoData`, and `PublishReading` in case R); the **host** is a program on the Mac or the phone. Both write the JSON of benchmarks-format.md: the host file has the round trips (`role: host`), the board's file has the device's own counts (`role: device`), same `pair_id`.

## 1. The board program

Place and name (proposed, written later in runtime-cpp): `link/benches/esp32s3/`, one ESP-IDF project laid out like `link/examples/starter/esp32s3`, the C++ device of the bench service with the nanopb codec (the `gen` layer), and a build switch `BENCH_LAYER=raw` for the `raw` layer. The transport is chosen by an sdkconfig file, as in the starter: `sdkconfig.defaults` plus one of `sdkconfig.ble`, `sdkconfig.usb`, `sdkconfig.udp`, `sdkconfig.mqtt`. The SSID, the password, the host address and the broker are set with `idf.py menuconfig` and are not committed.

Rules of the program:

- The handler of `EchoData` returns the bytes it got. No `printf`, no `ESP_LOG*`, no `vTaskDelay`, no allocation, no time read other than the two cycle-counter reads of `handler_ns` below.
- After the link is OPEN the log level is set to none until the run has ended, and on the USB case the console is not on the transport's port (`CONFIG_ESP_CONSOLE_UART_DEFAULT` on the UART bridge, the transport on the native USB port); a board with only one USB port runs the USB case with the console off and prints the JSON at the end of the run, after the link is closed.
- Release: the optimisation level of the starter's `sdkconfig.defaults` unchanged and recorded (`CONFIG_COMPILER_OPTIMIZATION_*`), assertions silent, Wi-Fi power save off (`WIFI_PS_NONE`; with power save on, a call waits for a beacon and the numbers say nothing about Link).
- The Link configuration is the `config` of benchmarks.md section 2, except `max_calls`, `tx_slots` and `rx_slots` if the RAM does not allow them; what it used is in the JSON.

When the host closes the link (CLOSE) or the session is lost, the program prints one line, `BENCH_JSON ` and the JSON on one line, then waits for a reset. Its fields:

| Field | Meaning |
| --- | --- |
| `run`, `software`, `config` | as in the format; `software.runtime` is runtime-cpp's commit, `toolchain` the xtensa GCC and ESP-IDF version (6.1.0 in docs/nanopb.md) |
| `machine` | `model` (the board's name), `chip` `ESP32-S3`, `cores_performance` 2, `memory_bytes` (internal RAM), `os` `ESP-IDF 6.1.0`, `clock_name` `esp_cpu_cycle_count`, `clock_resolution_ns` 4.2 at 240 MHz, `cpu_mhz` as a note; fields that do not apply are `null` |
| `results[0]` | `transport` (`bluetooth`, `serial_usb`, `udp_wifi` or `mqtt_wifi`; none is a fake), `role: device`, `case`, `layer`, `in_flight` as the host sent them, `calls_total` (the count of handler runs), `tx_bytes_total`, `tx_units_total`, `rx_bytes_total`, `rx_units_total` at the transport, `counters` of the core, `allocs_per_call` (0 expected), `code_size` with `text_kind` `elf_text` and the sizes of the image from `size` |
| `handler_ns` (stat, in `results[0]`) | the time inside the handler, from two reads of the CPU cycle counter, over the runs the host asked for (the run boundaries are the sessions) |
| `heap_free_min_bytes`, `stack_high_water_bytes` (in `results[0]`) | the minimum free internal heap during the run (`esp_get_minimum_free_heap_size`) and the high-water mark of the Link task's stack (`uxTaskGetStackHighWaterMark`) |

## 2. The host programs

Each host is the benchmark program of benchmarks-run.md with `--role host` and the same switches, so that the JSON and the rules are the same as for a computer pair. The calls and runs follow the rule of benchmarks-transports.md section 5 (a BLE call is slow, so 1000 calls and 7 or 3 runs).

| Transport | Host program | Where it runs |
| --- | --- | --- |
| Bluetooth (GATT, spec 4.6) | the Kotlin benchmark of runtime-kotlin as an Android app over `android/bluetooth` (central); alternatively the Swift one over CoreBluetooth on the Mac | the phone; the Mac |
| USB serial | the Go benchmark (`serial` driver) | the Mac, on `/dev/cu.usbmodemNNNN` |
| UDP over Wi-Fi | the Go benchmark (`udp` driver), or any runtime's | the Mac on the same network |
| MQTT over Wi-Fi | the Go benchmark (`mqtt` driver) with the Go test broker on the Mac | the Mac |

## 3. The command lines

Names in capitals are the person's values. Nothing here is run by the author.

```
# build the board program for one transport (offline build as in docs/nanopb.md section 5)
cd runtime-cpp/link/benches/esp32s3
idf.py -DTPP_NANOPB_DIR=$NANOPB -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.udp" set-target esp32s3 build    # .ble .usb .udp .mqtt
idf.py -p /dev/cu.usbserial-PORT flash monitor          # the console shows BENCH_JSON at the end; copy that line to a file

# UDP: the board is in the menuconfig as "HOST_IP:47001"; the board listens on 47000
linkbench --role host --transport udp --bind HOST_IP:47001 --addr BOARD_IP:47000 \
          --case echo.12 --layer gen --pair-id b-001 --out bench/results/LABEL-esp32s3-udp.json

# MQTT: the broker listens on the Mac's address on the isolated network (never 0.0.0.0, never a shared network)
broker -addr HOST_IP:1883
linkbench --role host --transport mqtt --broker tcp://HOST_IP:1883 --device bench-001 \
          --case echo.200 --layer gen --pair-id b-002 --out bench/results/LABEL-esp32s3-mqtt.json

# USB serial
linkbench --role host --transport serial --addr /dev/cu.usbmodemPORT --baud 921600 \
          --case echo.1024 --layer gen --pair-id b-003 --out bench/results/LABEL-esp32s3-serial.json

# Bluetooth from the phone (the person types these; the app writes its JSON in its own files folder)
adb shell am start -n dev.tpp.link.bench/.BenchActivity --es transport ble --es case echo.12 \
          --es layer gen --ei in_flight 1 --es pair_id b-004 --es out files/bench-b004.json
adb pull /sdcard/Android/data/dev.tpp.link.bench/files/bench-b004.json bench/results/LABEL-esp32s3-ble.json
```

The package and activity names of the Android app are proposed here; the author of the app may change them and then changes this file. Each case is run for every N of `--sizes` (default `echo.8`, `echo.12`, `echo.128`, `echo.200`, `echo.1024`), at in flight 1, and `echo.12` at in flight 8 where the transport has the room; case R (`--reading-period-ms 250`) is run on every transport that the board has.

## 4. What the board numbers mean, and what they do not

- They are the numbers of the whole path from the host's clock: host call, radio or cable, board stack, Link, handler, back. Link's own share is not separable from them except by the difference `gen` minus `raw` on the same transport and board, and by `handler_ns`.
- The board has no wall clock; its times are cycle counts since boot. Nothing in the board JSON is compared with the host's times except as a duration.
- A Bluetooth cell on a phone depends on the phone's connection interval, PHY, MTU and data length extension, which the phone's stack picks and may change during a run. The host records what it can read (`notes`), and the run is repeated when the reading changes.
- A real radio is noisy: the rule of benchmarks-method.md section 3 (median, min, max, a `noisy` mark) holds, and a run during which the session was lost is invalid and is not repeated silently.

## 5. What the person who runs it writes down

In `notes` of the host file, free text: the board (name, revision), the ESP-IDF version, the CPU frequency, the Wi-Fi access point and channel and the RSSI (UDP, MQTT), the phone model and Android build, the BLE connection interval, PHY and MTU (Bluetooth), the cable and the port (USB), the distance, other traffic on the radio, and anything that looked wrong. Missing notes do not make a result invalid; they make it less useful.

## 6. Not measured on the board

The energy, the current and the sleep behaviour; the boot time and the time to OPEN; a protected session; a board other than the ESP32-S3; the effect of another task using the radio. The image sizes in the board JSON are the build's, not a run's.
