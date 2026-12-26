// Spec 14.1: how a session opens, and the two ways back.

import { box, boxWidth, INK, line, loop, svg, text } from "./kit/diagram.ts";

const states: Array<[name: string, note: string]> = [
  ["CLOSED", "no transport"],
  ["HELLO", "looks for the peer"],
  ["ESTABLISHED", "exchanges SETUP"],
  ["OPEN", "messages flow"],
];
const labels = ["transport up", "peer echoes my nonce", "both SETUPs done"];

const y = 30;
const w = states.map(([n, o]) => boxWidth(n, o) + 6);
const x: number[] = [20];
for (const [i, label] of labels.entries()) x.push(x[i] + w[i] + label.length * 7.3 + 30);
const cx = (i: number) => x[i] + w[i] / 2;
const bottom = y + 58;

export default svg(
  Math.ceil(x[3] + w[3] + 20),
  262,
  "A session opens in three steps; a lost session goes back to HELLO, and a lost transport or a close goes back to CLOSED.",
  states.map(([n, o], i) => box(x[i], y, w[i], INK, n, o)).join("") +
    labels.map((l, i) => line(x[i] + w[i], y + 28, x[i + 1] - 2, y + 28, l)).join("") +
    loop(cx(2), cx(1) + 24, bottom, 50) +
    loop(cx(3) - 14, cx(1), bottom, 96) +
    text((cx(3) + cx(1)) / 2, bottom + 90, "session lost", "label") +
    loop(cx(3) + 14, cx(0), bottom, 172) +
    text((cx(3) + cx(0)) / 2, bottom + 148, "transport down or close, from any state", "label"),
);
