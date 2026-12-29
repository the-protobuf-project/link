// The hero: one .proto becomes typed code for both sides, and Link carries the messages between them over any wire.

import { box, boxWidth, INK, line, SOURCE, svg } from "./kit/diagram.ts";

const wires = "Bluetooth, USB, Wi-Fi, MQTT or CAN";
const proto = boxWidth("lamp.proto", "the service you write");
const gen = boxWidth("protoc-gen-link", "typed code for both");
const side = Math.max(boxWidth("your device", "C or C++"), boxWidth("your app or backend", "Kotlin, Swift, Go or Rust"), boxWidth("link", wires));
const gx = 20 + proto + 60;
const sx = gx + gen + 110;
const top = 20;
const mid = 140;
const low = 260;
const out = gx + gen;
const cx = sx + side / 2;

/** Two arrows down the column, one each way: a link carries messages both ways. */
const both = (y1: number, y2: number): string => line(cx - 8, y1, cx - 8, y2 - 2) + line(cx + 8, y2, cx + 8, y1 + 2);

export default svg(
  sx + side + 20,
  low + 76,
  "A .proto goes through protoc-gen-link into typed code for the device in C or C++ and for the app or backend in Kotlin, Swift, Go or Rust. Link carries the messages between them over Bluetooth, USB, Wi-Fi, MQTT or CAN.",
  box(20, mid, proto, SOURCE, "lamp.proto", "the service you write") +
    line(20 + proto, mid + 28, gx - 2, mid + 28) +
    box(gx, mid, gen, INK, "protoc-gen-link", "typed code for both") +
    line(out, mid + 28, sx - 2, top + 28) +
    line(out, mid + 28, sx - 2, low + 28) +
    box(sx, top, side, INK, "your device", "C or C++") +
    both(top + 56, mid) +
    box(sx, mid, side, SOURCE, "link", wires) +
    both(mid + 56, low) +
    box(sx, low, side, INK, "your app or backend", "Kotlin, Swift, Go or Rust"),
);
