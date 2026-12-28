# Link benchmarks: public reference numbers

Part of the benchmark definition (benchmarks.md). Nothing here is ours: each row is a number that another project published, with its source, its board, its transport and what it measured. **Boards and methods differ** from ours (a Renesas or an ESP32 board against a Mac, a logic analyser against two process clocks, raw UDP or ROS messages against a Link call), so these numbers are never put in one column or one table with ours (benchmarks.md, section 6), and no row says that Link is faster or slower than a project. They exist so that a reader can see what order of magnitude others report for a similar thing, and can follow the link to the method.

## 1. How a number of ours is read next to one of theirs

| Their figure | Ours, in our own table | What differs |
| --- | --- | --- |
| micro-ROS round trip of a timestamp message | round trip of `echo.8` (benchmarks.md, 3.1) | the stack, the board, the transport; their message is `Int64` (8 bytes, from the type: the page gives no payload size for the latency test) |
| Electric UI one-way time, 12, 128, 1024 bytes | half round trip of `echo.12`, `echo.128`, `echo.1024` | theirs is a true one-way time on one logic analyser; ours is half of a round trip with the handler inside it |
| Zenoh-Pico latency over Wi-Fi | `echo.12` on `udp_wifi` or `mqtt_wifi`, board runs only | their method is not described on the page |
| ESP-IDF Wi-Fi throughput | payload Mbit/s `one way` of `feed.N` or `sink.N` on `udp_wifi`, board runs only | theirs is raw UDP or TCP from the iperf example, with no message layer, at its best |

## 2. How the rows were read

Each row was read on the original page by the coordinator on 2026-12-28 (column "Read 2026-12-28"). This session then tried the same pages, the same day, through a fetch tool that returns a model's summary of the page; the figures were asked for as word-for-word quotes, and the column "Confirmed" says whether that returned the same number. "Confirmed" is not a human's second reading: a number that matters should be read on its page once more before it is cited. Where a figure is only in a chart image, none is given.

## 3. micro-ROS on a Renesas EK-RA6M5

Source: eProsima Vulcanexus documentation, [benchmarking.rst](https://github.com/eProsima/vulcanexus/blob/main/docs/rst/microros_documentation/benchmarking/benchmarking.rst) (no publication date on the page). Board: Renesas EK-RA6M5, micro-ROS for Renesas e2 Studio. Measured: round trip of a publish and subscribe application that exchanges timestamps in `std_msgs/msg/Int64` messages, the board clock synchronised with the micro-ROS Agent through the time synchronisation API; the page states no payload size for it.

| Transport | Round trip | Note on the page | Read 2026-12-28 | Confirmed |
| --- | --- | --- | --- | --- |
| CAN-FD | 3.70 ms | nominal rate 0.5 Mbit/s, data rate 2 Mbit/s (stated in the throughput section) | yes | yes |
| USB-CDC | 2.55 ms | 115200 baud (throughput section) | yes | yes |
| UART | 8.81 ms | 115200 baud (throughput section) | yes | yes |
| UDP, FreeRTOS + TCP | 1.22 ms | the coordinator's list says wired UDP; the text that came back does not say wired | yes | yes |
| UDP, ThreadX + NetX | 1.26 ms | same | yes | yes |
| TCP over a PMOD Wi-Fi board | 3.59 ms | 460800 baud (throughput section) | yes | yes |

The baud rates and the CAN-FD rates are from the page's throughput section; it does not repeat them for the latency table.

## 4. Zenoh-Pico on an ESP32-WROOM-32

Source: zenoh.io blog, [Zenoh-Pico performance improvements](https://zenoh.io/blog/2025-04-09-zenoh-pico-performance/). The address says 2025-04-09 and the blog index lists the post as April 30, 2025; this file does not choose between them. Board: an ESP32-WROOM-32 dev board, over Wi-Fi. The page gives no payload size for these figures and does not describe the ping-pong method; it says medians of about a thousand measurements per payload size, and that the changes shipped with Zenoh 1.1.

| Figure | What it is | Read 2026-12-28 | Confirmed |
| --- | --- | --- | --- |
| about 10 ms | latency of Zenoh-Pico on the ESP32 over Wi-Fi, which the post puts down to Wi-Fi itself being slow (a statement in the text, not a table value) | yes | yes |
| about 4 ms | latency of Zenoh-Pico on a PC, measured on the same Wi-Fi network | yes | yes |

## 5. Espressif ESP32-S3 Wi-Fi throughput

Source: ESP-IDF v6.0 programming guide, [ESP32-S3 Wi-Fi Throughput](https://docs.espressif.com/projects/esp-idf/en/v6.0/esp32s3/api-guides/wifi-driver/wifi-performance-and-power-save.html#esp32-s3-wi-fi-throughput). Board: ESP32-S3, 240 MHz dual core. Measured: the best results of Espressif's own lab and of a shielded box with the iperf example (IDF commit 15575346); the page says the box test was a single stream with an ASUS RT-N66U router. The old URL `.../api-guides/wifi.html` only redirects.

| Type | In the lab, over the air | In a shielded box | Read 2026-12-28 | Confirmed |
| --- | --- | --- | --- | --- |
| UDP receive | 30 Mbit/s | 88 Mbit/s | yes | yes |
| UDP send | 30 Mbit/s | 98 Mbit/s | not in the coordinator's list | yes (extra row) |
| TCP receive | 20 Mbit/s | 73 Mbit/s | not in the coordinator's list | yes (extra row) |
| TCP send | 20 Mbit/s | 83 Mbit/s | not in the coordinator's list | yes (extra row) |

## 6. Electric UI, latency across wireless links

Source: [electricui.com/blog/latency-comparison](https://electricui.com/blog/latency-comparison), "Benchmarking latency across common wireless links for microcontrollers" (no date on the page; a Hackaday link in it is dated 2024-02-11). Measured: a one-way time, from a rising edge that triggers the sender to a pin that the receiver raises when a valid packet arrives, both captured by one Saleae logic analyser at 100 Msamples/s on one time line and processed with an R script. Payloads 12 bytes, 128 bytes and 1 kiB of their protocol.

Most figures on the page are in boxplot images. The rows below are only numbers that the page also has as text (the alt text of a figure, or a sentence); none is read from an image. Medians in ms, for 12 B, 128 B and 1 kiB.

| Board and link | 12 B | 128 B | 1 kiB | Where the text is | Read 2026-12-28 | Confirmed |
| --- | --- | --- | --- | --- | --- | --- |
| ESP32, BLE, Bluedroid, notify | 14.6 | 21 | 31 | alt text of a figure (a write instead of notify: 20 at 12 B) | in charts | yes, as alt text |
| ESP32, BLE, NimBLE, after their fixes | 22 | 24 | 37 | alt text | in charts | yes, as alt text |
| nRF52840-DK, BLE, Nordic UART, Zephyr | 13.4 | 13.8 | 24.6 | alt text of the last test | in charts | yes, as alt text |
| ESP32, ESP-NOW | 5.6 | 5.8 | 24 | alt text; the prose says about 5 ms for one packet and about 24 ms for the 1 kiB sequence of 5 packets | in charts | yes, prose and alt text |
| ESP32, Wi-Fi after tweaks | all sizes: TCP about 6, UDP about 9 | - | - | alt text of a 2 x 3 figure, outliers to 25 ms | in charts | yes, as alt text |

## 7. Code size of other RPC stacks

The coordinator's rule: a size is listed only where the page states a number with its conditions (target, compiler flags, what is counted). Otherwise the row says that no figure was found.

| Project | Result | Page |
| --- | --- | --- |
| pw_rpc (Pigweed) | no published figure found on the pw_rpc pages and the benchmarking page; the fetch tool truncated them, so this does not prove there is none. Pigweed has an extended size report for pw_rpc2: the part of that page that came back held only its title | [pigweed.dev/pw_rpc/](https://pigweed.dev/pw_rpc/), [benchmarking](https://pigweed.dev/pw_rpc/benchmarking.html), [pw_rpc2 size report](https://pigweed.dev/pw_rpc2/size_report.html) |
| eRPC (NXP and community) | no published figure with conditions found on the README: it states a code size below 5 kB in one sentence with no target, build or configuration, so it is not used. The documentation site page that came back had no footprint figure; its wiki was not read | [github.com/EmbeddedRPC/erpc](https://github.com/EmbeddedRPC/erpc), [embeddedrpc.github.io](https://embeddedrpc.github.io/) |

## 8. Numbers of companies for gRPC and Connect

None. No company page for gRPC or Connect was read for this file. A row is added only where the original page gives the number and the method, and goes in section 3's form: source, machine, what was measured. Our own gRPC and Connect baseline is measured, not cited (benchmarks-transports.md, section 7.2).
