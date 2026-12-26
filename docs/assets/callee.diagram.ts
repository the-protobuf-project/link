// Spec 14.5: a call as the side that serves it sees it.

import { box, boxWidth, INK, line, loop, svg, text } from "./kit/diagram.ts";

const states: Array<[name: string, note: string]> = [
  ["Reserved", "REQUEST arriving"],
  ["Handling", "handler runs once"],
  ["Replying", "REPLY on its way"],
  ["done", "entry is free"],
];
const labels = ["delivered", "reply accepted", "REPLY ACK"];
const stream = [
  "ITEM delivered",
  "END: REQUEST_END",
  "RGRANT in, GRANT out",
  "send RITEM",
  "STREAM_FAILED: stays",
];

const y = 150;
const w = states.map(([n, o]) => boxWidth(n, o) + 6);
const x: number[] = [20];
for (const [i, label] of labels.entries()) x.push(x[i] + w[i] + label.length * 7.3 + 34);
const cx = (i: number) => x[i] + w[i] / 2;
const bottom = y + 58;

export default svg(
  Math.ceil(x[3] + w[3] + 20),
  y + 198,
  "A REQUEST is delivered and handled once, the handler may exchange stream items meanwhile, and the call ends with a REPLY; it ends early when it is refused, times out, is cancelled or expires.",
  states.map(([n, o], i) => box(x[i], y, w[i], INK, n, o)).join("") +
    labels.map((l, i) => line(x[i] + w[i], y + 28, x[i + 1] - 2, y + 28, l)).join("") +
    loop(cx(1) - 40, cx(1) + 40, y, -50) +
    stream.map((l, i) => text(cx(1), y - 54 - 16 * (stream.length - 1 - i), l, "label")).join("") +
    loop(cx(1), cx(3) - 14, bottom, 66) +
    text((cx(1) + cx(3)) / 2, bottom + 68, "cancelled or expired", "label") +
    loop(cx(0), cx(3) + 14, bottom, 142) +
    text((cx(0) + cx(3)) / 2, bottom + 126, "refused or timed out", "label"),
);
