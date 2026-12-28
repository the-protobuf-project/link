# ESP32-S3

Put the thermometer device on an ESP32-S3 and talk to it from a phone or a computer. The device is C++ and builds with ESP-IDF 6.1.0.

> [!NOTE]
> Not tried by the author of this page: ESP-IDF is not installed here, so none of the commands below was run, and no board was flashed. What ran on a board is in the [record](https://github.com/the-protobuf-project/runtime-cpp/blob/HEAD/link/examples/esp32s3/README.md) of runtime-cpp.

ESP-IDF 6.1.0 and its Xtensa toolchain must already be on your machine. Nothing here downloads them.

```sh
cd runtime-cpp/link/examples/esp32s3
idf.py set-target esp32s3 build                                                            # Bluetooth, C++
idf.py -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.udp" set-target esp32s3 build   # UDP over Wi-Fi
idf.py -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.usb" set-target esp32s3 build   # serial over the chip's USB socket
idf.py -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.mqtt" set-target esp32s3 build  # MQTT over Wi-Fi
idf.py -p PORT flash monitor                                                               # flash the build, then read its log
```

The Bluetooth build is the default. Add `sdkconfig.c` to the list for the C twin of the program. The last line is the usual ESP-IDF flash command, and the record does not show it.

The program is the device of the [thermometer example](https://github.com/the-protobuf-project/runtime-cpp/tree/HEAD/link/examples/thermometer). Its source is the one the computer runs. One line names the wire:

```cpp
auto made = tpp::link::bluetooth::Connect(g_storage, g_bluetooth, CONFIG_LINK_EXAMPLE_NAME, thermometer::kConfig);
```

## Settings

Run `idf.py menuconfig`, menu "Thermometer example".

- Bluetooth advertises the name `tpp-thermometer` (`LINK_EXAMPLE_NAME`).
- UDP and MQTT need the Wi-Fi name and password (`LINK_EXAMPLE_WIFI_SSID`, `LINK_EXAMPLE_WIFI_PASSWORD`).
- `LINK_EXAMPLE_WIFI_OWN` makes the board create its own network. The app is its first client, on port 4001.
- Without it, `LINK_EXAMPLE_PEER` is the address of the app, and `LINK_EXAMPLE_PORT` is the board's port (4000).

> [!WARNING]
> The Wi-Fi password is kept in the `sdkconfig` of your build folder. Do not commit it.

## The other side

- **Bluetooth.** A phone. The Android test app is in [runtime-kotlin](https://github.com/the-protobuf-project/runtime-kotlin/tree/HEAD/android/bluetooth/examples/thermometer).
- **USB serial.** The computer sees a serial port. runtime-cpp has a program for it, `bazelisk run //link/examples:thermometer_app -- serial /dev/cu.usbmodem2101`. Use `udp DEVICE_ADDRESS:4000` for UDP. Not run here: Bazel.
- **A Go app.** The same ports and the same table, with `serial.Connect` or `udp.Connect` from [Transports](transports.md). It has never run against a board.

## What ran on a board

From the record, on 2026-12-28, on an ESP32-S3 with ESP-IDF 6.1.0:

- **Bluetooth**, once, with a Pixel 9 Pro on Android 17. It connected, published readings and answered the interval call.
- **Serial over the USB socket**, with the C++ program on the computer.
- **UDP over Wi-Fi**, on the board's own network, with the C++ program on the computer.
- **MQTT over Wi-Fi**, on the same network and with a test broker on the computer: 3,946 calls, none answered wrong.

Not run: UDP and MQTT through a router, the C twin, a run of minutes, a restart with a bond, and anything on iOS. Nothing has run on a Pico 2 W or an nRF52840 DK. They compile only.

## If it does not work

- **The phone cannot subscribe.** It keeps an old bond of the board. Forget the board in the phone's Bluetooth settings after every flash and after every restart. The board keeps no bonds across a restart.
- **The boot log says `SPI Flash Size : 2MB` on an 8 MB board.** A merged image or another flasher keeps the 2 MB of the header. Set `CONFIG_ESPTOOLPY_FLASHSIZE_8MB=y`, or flash with `idf.py flash`, which asks the chip. The record explains both.

See also: [Transports](transports.md), [Troubleshooting](troubleshooting.md).
