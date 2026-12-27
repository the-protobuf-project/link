/* End to end of the generated C service for two-way calls (case twoway): both sides call on the same channel in the same turn, so that each reply is refused with WOULD_BLOCK
   (its own REQUEST holds the channel position, spec.md 6.7 and 7.4). The service keeps the reply and sends it later: both calls end OK, with no BUSY and no resend. With few slots the
   reply function returns WOULD_BLOCK when none is free; a kept reply is dropped when its call is cancelled, expires or the session is lost, and a reply to a call that is over is NOT_FOUND. */
#include <stdio.h>
#include <string.h>
#include "programs.h"

static wire g_w;
static uint64_t g_now = 1000;
static int g_tight;                                           /* 1: the device was built with 3 slots: two issued calls and one kept reply */

#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

static void tick(void) {
    g_now++;
    device_send(g_now);                                       /* both links send before either delivers: two requests of one turn cross on the wire */
    host_send(g_now);
    host_deliver(g_now);                                      /* the host's request reaches the device first, while the device's own request is not acknowledged: the device is the side that keeps */
    device_deliver(g_now);
}
static void ticks(int n) {
    while (n-- > 0) tick();
}
static int idle(void) {
    return device_stats.done[0] + device_stats.done[1] + host_stats.done[0] + host_stats.done[1];
}
static void reset(void) {
    memset(&device_stats, 0, sizeof device_stats);
    memset(&host_stats, 0, sizeof host_stats);
}
/* Both sides call method k of the other, in one turn. */
static void both_call(int k, int *rc) {
    rc[0] = device_call(k, g_now);
    rc[1] = host_call(k, g_now);
}

int main(int argc, char **argv) {
    int rc[2], i;
    g_tight = argc > 1 && strcmp(argv[1], "tight") == 0;
    CHECK(device_start(&g_w, g_now) == 0 && host_start(&g_w, g_now) == 0);
    for (i = 0; i < 2000 && !(device_open() && host_open()); i++) tick();
    CHECK(device_open() && host_open());

    both_call(0, rc);                                         /* one channel, one turn: each reply is refused at first, kept and sent later */
    CHECK(rc[0] == 0 && rc[1] == 0);
    for (i = 0; i < 200 && idle() < 2; i++) tick();
    CHECK(device_stats.done[0] && host_stats.done[0] && device_stats.status[0] == 0 && host_stats.status[0] == 0);
    CHECK(device_stats.handled[0] == 1 && host_stats.handled[0] == 1);   /* each handler ran once: nobody was told BUSY, nobody sent a request again */
    CHECK(device_stats.would_block == 0 && host_stats.would_block == 0 && device_stats.reply_rc[0] == 0);
    ticks(5);
    CHECK(device_kept() == 0 && host_kept() == 0);            /* the kept replies went out: the slots are free */

    reset();                                                  /* two channels: the device keeps two replies, and has three slots when tight */
    both_call(0, rc);
    CHECK(rc[0] == 0 && rc[1] == 0);
    both_call(1, rc);
    CHECK(rc[0] == 0 && rc[1] == 0);
    for (i = 0; i < 3000 && idle() < 4; i++) tick();
    CHECK(idle() == 4 && device_stats.status[0] == 0 && device_stats.status[1] == 0 && host_stats.status[0] == 0 && host_stats.status[1] == 0);
    if (g_tight) CHECK(device_stats.would_block > 0 && device_stats.handled[0] + device_stats.handled[1] > 2);   /* no free slot: WOULD_BLOCK, BUSY, the request came again */
    else CHECK(device_stats.would_block == 0 && device_stats.handled[0] + device_stats.handled[1] == 2);
    ticks(5);

    for (int why = 0; why < 3; why++) {                       /* a kept reply is dropped when its call ends: cancelled, expired, or the session is lost */
        reset();
        device_every(100000);                                 /* the device does not poll: its kept reply stays kept */
        both_call(0, rc);
        for (i = 0; i < 200 && device_kept() == 0; i++) tick();
        CHECK(device_kept() == 1);
        CHECK(device_late_reply(0, g_now) == TPP_LINK_E_NOT_FOUND);   /* a second reply to a kept call */
        if (why == 0) {
            CHECK(host_cancel(0, g_now) == TPP_LINK_OK);
            ticks(20);
            CHECK(host_stats.status[0] == TPP_LINK_STATUS_CANCELLED);
        } else if (why == 1) {
            ticks(2500);                                      /* the deadline of 2 s passes on both sides */
            CHECK(host_stats.done[0] && host_stats.status[0] == TPP_LINK_STATUS_DEADLINE_EXCEEDED);
        } else {
            device_down(g_now);
        }
        CHECK(device_kept() == 0);                            /* dropped by the call event: the slot is free */
        if (why < 2) CHECK(device_late_reply(0, g_now) == TPP_LINK_E_NOT_FOUND);   /* a reply to a call that is over */
        if (why == 2) break;
        device_every(1);
        ticks(2500);                                          /* the rest of the exchange ends, and the session is as before */
        CHECK(device_open() && host_open());
    }
    CHECK(device_stats.bad_time == 0 && host_stats.bad_time == 0);   /* every handler and done function got the time of its turn */
    printf("twoway e2e ok (%s): both calls ended OK, slots %s\n", g_tight ? "tight" : "plenty", g_tight ? "ran out and WOULD_BLOCK came back" : "were enough");
    return 0;
}
