/* One side of the memory wire for the C tests of several services: a hub, a link in caller storage, and a count of the events that the application hook saw.
   Order of use: side_begin, the attach of each service, side_link, the use and the handlers of each service, side_up, then side_turn for every tick. */
#ifndef SIDE_H
#define SIDE_H
#include <stdint.h>
#include <tpp/link.h>
#include <tpp/link_hub.h>
#include "wire.h"

/** One side: its hub and link, the wire end it sits on, and what its events told the application. */
typedef struct side {
    tpp_link_hub hub;
    uint64_t mem[8192];
    tpp_link *link;
    wire *w;
    int end, opens, agreed, differs, lost;   /* the wire end of this side; counts of OPEN, the id count of the latest OPEN (-1 before it), NAMES_DIFFER, LOST */
} side;

static void side_event(void *user, const tpp_link_event *e) {
    side *s = (side *)user;
    if (e->code == TPP_LINK_EV_OPEN) { s->opens++; s->agreed = e->arg; }
    if (e->code == TPP_LINK_EV_NAMES_DIFFER) s->differs++;
    if (e->code == TPP_LINK_EV_LOST) s->lost++;
}
/** Installs the application hook; 0 when it worked. */
static int side_begin(side *s) {
    s->agreed = -1;
    return tpp_link_hub_on_event(&s->hub, side_event, s) == TPP_LINK_OK ? 0 : -1;
}
/** After the attach of every service: fills the config from the hub (channels is the table's), makes the link and puts it on the end of the wire; 0 when it worked. */
static int side_link(side *s, wire *w, int end, uint32_t channels) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .transport_flags = TPP_LINK_T_BOUNDARIES | TPP_LINK_T_INTEGRITY | TPP_LINK_T_ORDERED | TPP_LINK_T_RELIABLE,
        .max_packet = 244, .mtu = 244, .channels = channels, .max_message = 256, .rx_slots = 2, .tx_slots = 2, .max_calls = 6, .stream_window = 2 };
    if (tpp_link_hub_fill(&s->hub, &cfg) != TPP_LINK_OK) return -1;
    if (tpp_link_state_size(&cfg) > sizeof s->mem || tpp_link_init(s->mem, sizeof s->mem, &cfg, &s->link) != TPP_LINK_OK) return -2;
    s->w = w;
    s->end = end;
    w->end[end] = s->link;
    return 0;
}
/** Brings the transport up (nonce id); 0 when it worked. */
static int side_up(side *s, uint32_t id, uint64_t now) { return tpp_link_transport_up(s->link, id, now) == TPP_LINK_OK ? 0 : -1; }
/** One turn: step the link and move what it sends, then poll every service and step again while a poll did something. */
static void side_turn(side *s, uint64_t now) {
    do {
        tpp_link_tick(s->link, now);
        (void)wire_move(s->w, s->end, now);
    } while (tpp_link_hub_poll(&s->hub, now) != 0);
}
/** True when the session is open. */
static int side_open(const side *s) { return tpp_link_get_state(s->link) == TPP_LINK_STATE_OPEN; }
#endif
