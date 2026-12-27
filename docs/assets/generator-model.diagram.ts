// generator.md 3: what the plugin reads, the Model it builds once, and the targets that only spell names.

import { box, boxWidth, INK, line, SOURCE, svg, zone } from "./kit/diagram.ts";

const inputs: Array<[name: string, note: string, hue: typeof INK | typeof SOURCE]> = [
  ["the request", "protos and descriptors", SOURCE],
  ["link.yaml", "kinds, channels, deadlines", INK],
  ["link.lock", "the ids so far", INK],
  ["kiln facts", "optional", INK],
];
const targets: Array<[name: string, note: string]> = [
  ["c, cpp, kotlin", "service API and table unit"],
  ["contract", "the Model as JSON"],
  ["nanopb", "the options file"],
];

const gap = 50;
const iw = Math.max(...inputs.map(([n, o]) => boxWidth(n, o)));
const mw = boxWidth("Model", "ids, channels, sizes, digests");
const tw = Math.max(...targets.map(([n, o]) => boxWidth(n, o)));
const x1 = 20;
const zx = x1 + iw + gap;
const mx = zx + 24;
const zw = mw + 48;
const x3 = zx + zw + gap;
const iy = inputs.map((_, i) => 30 + i * 70);
const mid = 30 + (inputs.length * 70 - 14) / 2;
const ty = targets.map((_, i) => mid - 28 - 70 + i * 70);

export default svg(
  x3 + tw + 20,
  30 + inputs.length * 70 + 10,
  "The plugin reads the request, link.yaml, the lock and optional facts, builds one Model with every default and check, and the targets only spell names from it.",
  zone(zx, mid - 84, zw, 168, "protoc-gen-link") +
    inputs.map(([n, o, hue], i) => box(x1, iy[i], iw, hue, n, o) + line(x1 + iw, iy[i] + 28, mx - 2, mid)).join("") +
    box(mx, mid - 28, mw, INK, "Model", "ids, channels, sizes, digests") +
    targets.map(([n, o], i) => line(mx + mw, mid, x3 - 2, ty[i] + 28) + box(x3, ty[i], tw, INK, n, o)).join(""),
);
