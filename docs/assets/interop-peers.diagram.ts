// interop.md: the orchestrator drives two peers by text and carries their units across a bad link.

import { box, boxWidth, INK, line, svg, zone } from "./kit/diagram.ts";

const peers = [
  ["runtime-cpp", "linkpeer in C"],
  ["runtime-kotlin", "linkpeer in Kotlin"],
] as const;
const inner: Array<[name: string, note: string]> = [
  ["traffic", "a seeded schedule of messages and calls"],
  ["bad link", "drop, repeat, reorder, delay, corrupt"],
  ["ledger", "checks every delivery and result"],
];

const gap = 150;
const pw = Math.max(...peers.map(([n, o]) => boxWidth(n, o)));
const iw = Math.max(...inner.map(([n, o]) => boxWidth(n, o)));
const zw = iw + 48;
const zx = 20 + pw + gap;
const x3 = zx + zw + gap;
const mid = 158;
const iy = [50, 130, 210];

export default svg(
  x3 + pw + 20,
  310,
  "The orchestrator sends each peer commands on stdin and reads answers and units on stdout; it carries each peer's units to the other through a bad link and checks the results.",
  box(20, mid - 28, pw, INK, peers[0][0], peers[0][1]) +
    box(x3, mid - 28, pw, INK, peers[1][0], peers[1][1]) +
    zone(zx, 10, zw, 290, "orchestrator") +
    inner.map(([n, o], i) => box(zx + 24, iy[i], iw, INK, n, o)).join("") +
    line(zx, mid - 12, 22 + pw, mid - 12, "commands", { labelY: mid - 20 }) +
    line(20 + pw, mid + 12, zx - 2, mid + 12, "units, answers", { dash: true, labelY: mid + 32 }) +
    line(zx + zw, mid - 12, x3 - 2, mid - 12, "commands", { labelY: mid - 20 }) +
    line(x3, mid + 12, zx + zw + 2, mid + 12, "units, answers", { dash: true, labelY: mid + 32 }),
);
