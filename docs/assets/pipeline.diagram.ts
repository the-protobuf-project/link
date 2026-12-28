// The hero: one .proto becomes typed code in five languages, and every runtime, Swift too, carries it over Link.

import { box, boxWidth, INK, line, SOURCE, svg } from "./kit/diagram.ts";

type Item = [name: string, note: string];

/** Languages that protoc-gen-link writes code for, with the runtime that runs it. */
const written: Item[] = [
  ["C", "runtime-cpp"],
  ["C++", "runtime-cpp"],
  ["Kotlin", "runtime-kotlin"],
  ["Go", "runtime-go"],
  ["Rust", "runtime-rs"],
];
/** The one runtime with no generator target: its descriptors are written by hand. */
const swift: Item = ["Swift", "runtime-swift, by hand"];
const langs: Item[] = [...written, swift];
/** The transports of the specification, section 4. */
const transports: Item[] = [
  ["udp", "datagrams"],
  ["serial", "UART and USB CDC"],
  ["bluetooth", "BLE GATT"],
  ["mqtt", "MQTT 5, via a broker"],
  ["can", "classic and FD"],
];

const gap = 40;
const widest = (items: Item[]) => Math.max(...items.map(([n, o]) => boxWidth(n, o)));
const proto = boxWidth("thermo.proto", "the schema you author");
const gen = boxWidth("protoc-gen-link", "reads the schema");
const lw = widest(langs);
const lk = boxWidth("link", "packets, retries, calls");
const tw = widest(transports);
const gx = 20 + proto + gap;
const lx = gx + gen + gap;
const kx = lx + lw + gap;
const tx = kx + lk + gap;
const mid = 238;
const ly = langs.map((_, i) => mid - 175 + i * 70);
const ty = transports.map((_, i) => mid - 140 + i * 70);

export default svg(
  tx + tw + 20,
  mid + 175 + 28 + 20,
  "A .proto goes through protoc-gen-link into typed code for C, C++, Kotlin, Go and Rust; the Swift runtime has no generator target yet. Link carries the messages over UDP, serial, Bluetooth, MQTT or CAN.",
  box(20, mid - 28, proto, SOURCE, "thermo.proto", "the schema you author") +
    line(20 + proto, mid, gx - 2, mid) +
    box(gx, mid - 28, gen, INK, "protoc-gen-link", "reads the schema") +
    langs
      .map(([n, o], i) =>
        (i < written.length ? line(gx + gen, mid, lx - 2, ly[i]) : "") +
        box(lx, ly[i] - 28, lw, INK, n, o) +
        line(lx + lw, ly[i], kx - 2, mid, undefined, i < written.length ? undefined : { dash: true })
      )
      .join("") +
    box(kx, mid - 28, lk, SOURCE, "link", "packets, retries, calls") +
    transports.map(([n, o], i) => line(kx + lk, mid, tx - 2, ty[i]) + box(tx, ty[i] - 28, tw, INK, n, o)).join(""),
);
