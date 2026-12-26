// The hero: one .proto becomes typed code, and link carries it over any transport.

import { box, boxWidth, INK, line, SOURCE, svg } from "./kit/diagram.ts";

const row: Array<[name: string, note: string, hue: typeof INK | typeof SOURCE]> = [
  ["thermo.proto", "the schema you author", SOURCE],
  ["protoc-gen-link", "reads the schema", INK],
  ["generated code", "C, C++ or Kotlin", INK],
  ["link", "packets, retries, calls", SOURCE],
];
const drivers: Array<[name: string, note: string]> = [
  ["udp", "both runtimes"],
  ["serial", "runtime-cpp"],
  ["bluetooth", "runtime-kotlin"],
];

const gap = 40;
const mid = 128;
const w = row.map(([n, o]) => boxWidth(n, o));
const x: number[] = [20];
for (let i = 1; i <= row.length; i++) x.push(x[i - 1] + w[i - 1] + gap);
const dw = Math.max(...drivers.map(([n, o]) => boxWidth(n, o)));
const dy = [mid - 80, mid, mid + 80];

export default svg(
  x[4] + dw + 20,
  256,
  "A .proto goes through protoc-gen-link into typed code for C, C++ or Kotlin, and link carries its messages over UDP, serial or Bluetooth.",
  row.map(([n, o, hue], i) => box(x[i], mid - 28, w[i], hue, n, o)).join("") +
    [0, 1, 2].map((i) => line(x[i] + w[i], mid, x[i + 1] - 2, mid)).join("") +
    drivers.map(([n, o], i) => line(x[3] + w[3], mid, x[4] - 2, dy[i]) + box(x[4], dy[i] - 28, dw, INK, n, o)).join(""),
);
