// Spec 14.4: a call as the side that makes it sees it.

import { box, INK, line, loop, svg, text } from "./kit/diagram.ts";

const w = 176;
const x1 = 20;
const x2 = 380;
const x3 = 740;
const top = 24;
const mid = 128;
const low = 232;
const c = 28;

export default svg(
  x3 + w + 20,
  376,
  "A call waits for its REPLY; the REPLY may come before the REQUEST's ACK, and a deadline or a cancel ends the call early.",
  box(x1, mid, w, INK, "Issued", "REQUEST on its way") +
    box(x2, top, w, INK, "Replied", "result reported") +
    box(x2, mid, w, INK, "Waiting", "device has it") +
    box(x2, low, w, INK, "Cancelling", "result reported") +
    box(x3, mid, w, INK, "done", "entry is free") +
    line(x1 + w, mid + c, x2 - 2, top + c, "REPLY came first", { labelX: x2 - 66, labelY: top + c - 8 }) +
    line(x1 + w, mid + c, x2 - 2, mid + c, "REQUEST ACK OK", { labelX: x2 - 60 }) +
    line(x1 + w, mid + c, x2 - 2, low + c, "deadline or cancel", { labelX: x2 - 72, labelY: low + c + 18 }) +
    line(x2 + w / 2, mid + 56, x2 + w / 2, low - 2, "deadline or cancel", { labelX: x2 + w / 2 + 74, labelY: mid + 84 }) +
    line(x2 + w, top + c, x3 - 2, mid + c, "REQUEST ACK", { labelX: x2 + w + 50, labelY: top + c - 8 }) +
    line(x2 + w, mid + c, x3 - 2, mid + c, "REPLY", { labelX: x2 + w + 40 }) +
    line(x2 + w, low + c, x3 - 2, mid + c, "CANCEL ACK", { labelX: x2 + w + 50, labelY: low + c + 18 }) +
    loop(x1 + w / 2, x3 + w / 2, mid + 58, 200) +
    text((x1 + x3 + w) / 2, mid + 228, "REQUEST refused", "label"),
);
