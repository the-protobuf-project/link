// The README's picture of one call: four packets, and who does what.

import { line, step, svg, text, zone } from "./kit/diagram.ts";

const w = 250;
const x2 = 610;
const rows = [70, 122, 174, 226];
const middle = (w + 20 + x2) / 2;

export default svg(
  x2 + w + 20,
  282,
  "A call is four packets: the phone sends a REQUEST, the device acknowledges it, runs the handler once and sends a REPLY, which the phone acknowledges.",
  zone(20, 20, w, 242, "phone") +
    zone(x2, 20, w, 242, "device") +
    text(20 + w / 2, rows[0] + 4, "calls SetInterval") +
    text(x2 + w / 2, rows[1] + 4, "runs the handler once") +
    text(x2 + w / 2, rows[2] + 4, "answers") +
    text(20 + w / 2, rows[3] + 4, "has the result") +
    line(20 + w, rows[0], x2 - 2, rows[0], "REQUEST") +
    line(x2, rows[1], 22 + w, rows[1], "ACK", { dash: true }) +
    line(x2, rows[2], 22 + w, rows[2], "REPLY") +
    line(20 + w, rows[3], x2 - 2, rows[3], "ACK", { dash: true }) +
    rows.map((y, i) => step(middle - 60, y - 13, i + 1)).join(""),
);
