// api.md 7: Link never calls the transport; the application or the pump moves the units.

import { box, boxWidth, INK, line, svg } from "./kit/diagram.ts";

const h = 96;
const w1 = boxWidth("transport", "udp, serial, memory, bluetooth");
const w2 = boxWidth("pump", "your loop, or the conn layer");
const w3 = boxWidth("link core", "no I/O, no clock");
const gap = 260;
const x1 = 20;
const x2 = x1 + w1 + gap;
const x3 = x2 + w2 + gap;
const y = 30;
const up = y + 30;
const down = y + 66;

export default svg(
  x3 + w3 + 20,
  y + h + 30,
  "Link never calls the transport: a pump moves units from the transport into the core with receive, and from the core to the transport with poll_send and send.",
  box(x1, y, w1, INK, "transport", "udp, serial, memory, bluetooth", h) +
    box(x2, y, w2, INK, "pump", "your loop, or the conn layer", h) +
    box(x3, y, w3, INK, "link core", "no I/O, no clock", h) +
    line(x1 + w1, up, x2 - 2, up, "receive: a unit") +
    line(x2, down, x1 + w1 + 2, down, "send: a unit") +
    line(x2 + w2, up, x3 - 2, up, "tpp_link_receive") +
    line(x3, down, x2 + w2 + 2, down, "tpp_link_poll_send"),
);
