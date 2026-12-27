// vectors.md: the vectors are written from the spec and read by every runtime's harness.

import { box, boxWidth, INK, line, svg } from "./kit/diagram.ts";

const gap = 40;
const row: Array<[name: string, note: string]> = [
  ["spec.md", "the only source"],
  ["vectors/tools", "scripts written from the spec"],
  ["vectors/*.linkvec", "16 files of cases"],
];
const harness: Array<[name: string, note: string]> = [
  ["runtime-cpp", "link/tests/vectors"],
  ["runtime-kotlin", "link/tests/vectors"],
];
const w = row.map(([n, o]) => boxWidth(n, o));
const x: number[] = [20];
for (let i = 1; i <= row.length; i++) x.push(x[i - 1] + w[i - 1] + gap);
const hw = Math.max(...harness.map(([n, o]) => boxWidth(n, o)));
const mid = 100;
const hy = [mid - 40, mid + 40];

export default svg(
  x[3] + hw + 20,
  mid + 90,
  "The vectors are written by scripts from the spec, and the harness of each runtime reads every file and passes when every case passes.",
  row.map(([n, o], i) => box(x[i], mid - 28, w[i], INK, n, o)).join("") +
    [0, 1].map((i) => line(x[i] + w[i], mid, x[i + 1] - 2, mid)).join("") +
    harness.map(([n, o], i) => line(x[2] + w[2], mid, x[3] - 2, hy[i]) + box(x[3], hy[i] - 28, hw, INK, n, o)).join(""),
);
