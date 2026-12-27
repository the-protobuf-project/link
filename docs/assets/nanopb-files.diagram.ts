// nanopb.md: from thermo.proto to the files the device builds.

import { box, boxWidth, INK, line, SOURCE, svg } from "./kit/diagram.ts";

const gap = 50;
const w1 = boxWidth("thermo.proto", "the schema you author");
const w2 = Math.max(boxWidth("protoc-gen-link", "target=c+cpp+nanopb"), boxWidth("nanopb", "0.4.9.3, not vendored"));
const w3 = boxWidth("thermo.service.{h,hpp}", "Link's service API");
const w4 = boxWidth("starter device", "C or C++, with the adapter");
const x1 = 20;
const x2 = x1 + w1 + gap;
const x3 = x2 + w2 + gap;
const x4 = x3 + w3 + gap;
const top = 30;
const low = 170;
const mid = (top + low) / 2;

export default svg(
  x4 + w4 + 20,
  low + 76,
  "protoc-gen-link writes the service API and the options file; nanopb reads the options file and writes the messages; the device builds both.",
  box(x1, mid - 28, w1, SOURCE, "thermo.proto", "the schema you author") +
    line(x1 + w1, mid, x2 - 2, top + 28) +
    line(x1 + w1, mid, x2 - 2, low + 28) +
    box(x2, top, w2, INK, "protoc-gen-link", "target=c+cpp+nanopb") +
    box(x2, low, w2, INK, "nanopb", "0.4.9.3, not vendored") +
    line(x2 + w2 / 2, top + 56, x2 + w2 / 2, low - 2, "thermo.options", { labelX: x2 + w2 / 2 + 60, labelY: mid + 4 }) +
    line(x2 + w2, top + 28, x3 - 2, top + 28) +
    box(x3, top, w3, INK, "thermo.service.{h,hpp}", "Link's service API") +
    line(x2 + w2, low + 28, x3 - 2, low + 28) +
    box(x3, low, w3, INK, "thermo.pb.{h,c}", "nanopb's messages") +
    line(x3 + w3, top + 28, x4 - 2, mid) +
    line(x3 + w3, low + 28, x4 - 2, mid) +
    box(x4, mid - 28, w4, INK, "starter device", "C or C++, with the adapter"),
);
