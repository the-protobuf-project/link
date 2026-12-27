// How protoc-gen-link is run, and what it writes.

import { box, boxWidth, INK, line, SOURCE, svg } from "./kit/diagram.ts";

const outputs: Array<[name: string, note: string]> = [
  ["thermo.service.{h,c}", "C service API"],
  ["thermo.service.hpp", "C++ service API"],
  ["ThermometerLink.kt", "Kotlin service API"],
  ["thermo.link.json", "the contract"],
  ["thermo.options", "nanopb sizes"],
  ["link.lock", "ids; you commit it"],
];

const gap = 40;
const pw0 = boxWidth("thermo.proto", "the schema you author");
const tw = Math.max(boxWidth("protoc or kiln", "runs the plugin"), boxWidth("link.yaml", "channels, kinds, deadlines"));
const pw = boxWidth("protoc-gen-link", "reads the request");
const ow = Math.max(...outputs.map(([n, o]) => boxWidth(n, o)));
const x1 = 20;
const x2 = x1 + pw0 + gap;
const x3 = x2 + tw + gap;
const x4 = x3 + pw + 70;
const oy = outputs.map((_, i) => 20 + i * 66);
const mid = 20 + (outputs.length * 66 - 10) / 2 - 40;

export default svg(
  x4 + ow + 20,
  oy[5] + 76,
  "protoc or kiln runs protoc-gen-link on a .proto; the plugin reads link.yaml and link.lock and writes C, C++ and Kotlin service code, a JSON contract, a nanopb options file and the lock.",
  box(x1, mid - 28, pw0, SOURCE, "thermo.proto", "the schema you author") +
    box(x2, mid - 28, tw, INK, "protoc or kiln", "runs the plugin") +
    line(x1 + pw0, mid, x2 - 2, mid) +
    box(x3, mid - 28, pw, INK, "protoc-gen-link", "reads the request") +
    line(x2 + tw, mid, x3 - 2, mid) +
    box(x2, mid + 60, tw, INK, "link.yaml", "channels, kinds, deadlines") +
    box(x2, mid + 130, tw, INK, "link.lock", "keeps the ids stable") +
    line(x2 + tw, mid + 88, x3 + pw / 2 - 20, mid + 30) +
    line(x2 + tw, mid + 158, x3 + pw / 2 + 20, mid + 30) +
    outputs.map(([n, o], i) => line(x3 + pw, mid, x4 - 2, oy[i] + 28) + box(x4, oy[i], ow, INK, n, o)).join(""),
);
