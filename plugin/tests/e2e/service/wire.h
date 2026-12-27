/* The memory wire: two links in one process; what one link has ready to send, the other receives. */
#ifndef WIRE_H
#define WIRE_H
#include <stdint.h>
#include <tpp/link.h>

/** The two ends of the wire: end[0] is the device's link, end[1] the host's. */
typedef struct wire {
    tpp_link *end[2];
} wire;

/** Moves every unit that end[from] has ready into the other end; returns the number of units moved. */
static inline uint32_t wire_move(wire *w, int from, uint64_t now) {
    uint8_t unit[512];
    uint32_t n = 0u, moved = 0u;
    tpp_link *a = w->end[from], *b = w->end[1 - from];
    while (a != NULL && b != NULL && tpp_link_poll_send(a, unit, sizeof unit, &n, now) == TPP_LINK_OK && n > 0u) {
        (void)tpp_link_receive(b, unit, n, now);
        moved++;
    }
    return moved;
}
#endif
