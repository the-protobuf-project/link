// Spec 14.4: a call as the side that makes it sees it.

import { box, INK, line, loop, svg, text } from "./kit/diagram.ts";

const w = 176;
const x1 = 20;
const x2 = 380;
const x3 = 740;
const top = 24;
const mid = 210;
const low = 360;
const c = 28;
const cx = x2 + w / 2;
const lines = ["send ITEM or END", "RITEM delivered", "GRANT in, RGRANT out"];

export default svg(
  x3 + w + 20,
  540,
  "A call waits for its REPLY, may send and receive stream items meanwhile; the REPLY may come before the REQUEST's ACK, and a deadline, a cancel or a failed stream message ends the call early.",
  box(x1, mid, w, INK, "Issued", "REQUEST on its way") +
    box(x2, top, w, INK, "Replied", "result reported") +
    box(x2, mid, w, INK, "Waiting", "device has it") +
    box(x2, low, w, INK, "Cancelling", "result reported") +
    box(x3, mid, w, INK, "done", "entry is free") +
    line(x1 + w, mid + c, x2 - 2, top + c, "REPLY came first", { labelX: 218, labelY: 130 }) +
    line(x1 + w, mid + c, x2 - 2, mid + c, "REQUEST ACK OK", { labelX: x2 - 60 }) +
    line(x1 + w, mid + c, x2 - 2, low + c, "deadline or cancel", { labelX: x2 - 72, labelY: low + c + 18 }) +
    line(cx - 40, mid + 56, cx - 40, low - 2, "deadline or cancel", { labelX: cx - 112, labelY: mid + 78 }) +
    line(cx + 40, mid + 56, cx + 40, low - 2, "stream message failed", { labelX: cx + 46, labelY: mid + 118 }) +
    line(x2 + w, top + c, x3 - 2, mid + c, "REQUEST ACK", { labelX: x2 + w + 50, labelY: top + c - 8 }) +
    line(x2 + w, mid + c, x3 - 2, mid + c, "REPLY", { labelX: x2 + w + 40 }) +
    line(x2 + w, low + c, x3 - 2, mid + c, "CANCEL ACK", { labelX: x2 + w + 50, labelY: low + c + 18 }) +
    loop(cx - 44, cx + 44, mid, -60) +
    lines.map((l, i) => text(cx, mid - 64 - 16 * (lines.length - 1 - i), l, "label")).join("") +
    loop(x1 + w / 2, x3 + w / 2, mid + 58, 270) +
    text((x1 + x3 + w) / 2, mid + 294, "REQUEST refused", "label"),
);
