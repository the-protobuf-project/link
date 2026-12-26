// Spec 14.3: the slot that puts one fragmented message together.

import { box, INK, line, loop, svg, text } from "./kit/diagram.ts";

const w = 190;
const x1 = 20;
const x2 = 380;
const y = 78;

export default svg(
  x2 + w + 20,
  236,
  "The first fragment takes a slot, each next fragment fills it, and the slot is free again when the message is complete, given up or the session is lost.",
  box(x1, y, w, INK, "Free", "no message in progress") +
    box(x2, y, w, INK, "Filling", "collects fragments") +
    line(x1 + w, y + 28, x2 - 2, y + 28, "first fragment") +
    loop(x2 + 130, x2 + 60, y - 2, -48) +
    text(x2 + 95, y - 48, "next fragment", "label") +
    loop(x2 + w / 2, x1 + w / 2, y + 58, 84) +
    text((x1 + x2 + w) / 2, y + 140, "complete, given up, or session lost", "label"),
);
