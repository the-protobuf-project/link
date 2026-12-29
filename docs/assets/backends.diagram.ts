// Backends: devices reach a backend through an MQTT broker, one device reaches it directly over UDP, and a phone reaches a device directly over Bluetooth.

import { boxWidth, box, INK, line, SOURCE, svg } from "./kit/diagram.ts";

/** Two arrows between the same points, one each way: a link carries units both ways. */
const both = (x1: number, x2: number, y: number, label: string): string =>
  line(x1, y - 5, x2, y - 5, label) + line(x2, y + 5, x1, y + 5);

const dev = boxWidth("device-005", "direct, over Bluetooth");
const bro = boxWidth("mqtt broker", "a third party");
const bak = boxWidth("backend", "Listen, one link per device");
const bx = 300;
const kx = 640;
const rows = [48, 118, 188];
const udpY = 300;
const bleY = 400;

/** The picture: three groups of ends, each joined by the transport it uses. */
export default svg(
  900,
  450,
  "Devices connect to an MQTT broker and a backend talks to all of them through it; the backend can also talk to one device directly over UDP, and an app talks to a device directly, for example over Bluetooth.",
  rows.map((y, i) => box(20, y - 28, dev, SOURCE, `device-00${i + 1}`, "Connect, over MQTT") + both(20 + dev, bx - 2, y, "mqtt")).join("") +
    box(bx, 20, bro, INK, "mqtt broker", "a third party", 196) +
    both(bx + bro, kx - 2, rows[1], "mqtt") +
    box(kx, 20, bak, INK, "backend", "Listen, one link per device", 340) +
    box(20, udpY - 28, dev, SOURCE, "device-004", "direct, over UDP") +
    both(20 + dev, kx - 2, udpY, "udp") +
    box(20, bleY - 28, dev, SOURCE, "device-005", "direct, over Bluetooth") +
    both(20 + dev, bx - 2, bleY, "bluetooth") +
    box(bx, bleY - 28, boxWidth("app", "a phone"), INK, "app", "a phone")
);
