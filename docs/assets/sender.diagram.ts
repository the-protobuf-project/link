// Spec 14.2: the way of one acknowledged message through its channel.

import { box, boxWidth, INK, line, loop, svg, text } from "./kit/diagram.ts";

const states: Array<[name: string, note: string]> = [
  ["Idle", "channel is free"],
  ["Sending", "packets go out"],
  ["Waiting", "for the final ACK"],
  ["Lost", "session ends"],
];
const labels = ["send accepted", "last packet taken", "no retries left"];

const y = 118;
const w = states.map(([n, o]) => boxWidth(n, o) + 6);
const x: number[] = [20];
for (const [i, label] of labels.entries()) x.push(x[i] + w[i] + label.length * 7.3 + 34);
const cx = (i: number) => x[i] + w[i] / 2;
const busyW = boxWidth("BusyWait", "peer has no room");
const busyY = y + 130;

export default svg(
  Math.ceil(x[3] + w[3] + 20),
  busyY + 76,
  "A message goes from Idle through Sending and Waiting back to Idle; a BUSY peer delays it, a timer resends it, and without retries left the session is lost.",
  states.map(([n, o], i) => box(x[i], y, w[i], INK, n, o)).join("") +
    labels.map((l, i) => line(x[i] + w[i], y + 28, x[i + 1] - 2, y + 28, l)).join("") +
    loop(cx(2) - 16, cx(1) + 20, y - 2, -52) +
    text((cx(2) + cx(1)) / 2, y - 50, "timer, retries left", "label") +
    loop(cx(2) + 16, cx(0), y - 2, -118) +
    text((cx(2) + cx(0)) / 2, y - 98, "final ACK, any but BUSY", "label") +
    box(cx(2) - busyW / 2, busyY, busyW, INK, "BusyWait", "peer has no room") +
    line(cx(2), y + 56, cx(2), busyY - 2, "final ACK is BUSY", { labelX: cx(2) + 76, labelY: y + 98 }) +
    line(cx(2) - busyW / 2, busyY + 28, cx(1) + 24, y + 58, "delay over", { labelX: cx(1) + 110, labelY: busyY + 18 }),
);
