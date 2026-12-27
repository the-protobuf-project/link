// The starter's three methods: which side starts each one.

import { box, boxWidth, INK, line, svg } from "./kit/diagram.ts";

const w = Math.max(boxWidth("device", "C or C++, or an ESP32-S3"), boxWidth("host", "Kotlin, or C in the tests"));
const x2 = 20 + w + 340;
const rows = [70, 130, 190];

export default svg(
  x2 + w + 20,
  290,
  "The device publishes readings to the host; the host calls ConfigureReporting on the device and replays its stored readings as a server stream.",
  box(20, 30, w, INK, "host", "Kotlin, or C in the tests", 230) +
    box(x2, 30, w, INK, "device", "C or C++, or an ESP32-S3", 230) +
    line(x2, rows[0], 22 + w, rows[0], "PublishReading: topic") +
    line(20 + w, rows[1], x2 - 2, rows[1], "ConfigureReporting: call") +
    line(x2, rows[1] + 26, 22 + w, rows[1] + 26, "reply", { dash: true }) +
    line(20 + w, rows[2], x2 - 2, rows[2], "ReplayReadings: server stream") +
    line(x2, rows[2] + 26, 22 + w, rows[2] + 26, "readings, in order", { dash: true }),
);
