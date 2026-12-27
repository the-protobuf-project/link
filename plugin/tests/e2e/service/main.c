/* End to end of the C service API: the device and the host program of generator.md 12.11, two services each, over the memory wire in one process.
   Every member of both services is used; a reply stream runs with a slow consumer; a cancel and a lost session reach the served stream as "ended";
   the hooks of the application see every event once, after the services. */
#include <stdio.h>
#include <string.h>
#include "htab.table.h"
#include "link.table.h"
#include "programs.h"

/* The tables of the device and of the host are equal: the count, the names digest, the schema digest (here) and every prefix digest (in main). */
_Static_assert(LINK_TABLE_N == H_TABLE_N && LINK_TABLE_NAMES_DIGEST == H_TABLE_NAMES_DIGEST && LINK_TABLE_SCHEMA_DIGEST == H_TABLE_SCHEMA_DIGEST, "tables of both sides");

results R;
static wire g_w;
static uint64_t g_now = 1000;

#define OK(c) do { int rc_ = (c); if (rc_ != TPP_LINK_OK) { printf("FAIL line %d: %s returned %d\n", __LINE__, #c, rc_); return 1; } } while (0)
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

static void tick(void) {
    g_now++;
    device_turn(g_now);
    host_turn(g_now);
}
static void ticks(int n) {
    while (n-- > 0) tick();
}
static void until(const int *flag, int max) {
    int i;
    for (i = 0; i < max && !*flag; i++) tick();
}

int main(void) {
    int i;
    uint64_t t0;
    CHECK(device_start(&g_w, g_now) == 0);
    CHECK(host_start(&g_w, g_now) == 0);
    for (i = 0; i < 2000 && !(device_open() && host_open()); i++) tick();
    CHECK(device_open() && host_open());
    CHECK(R.dev_open == 1 && R.host_open == 1);                  /* two services each saw OPEN; the hook of each side saw it once */
    CHECK(memcmp(link_table_prefix_digests, h_table_prefix_digests, sizeof link_table_prefix_digests) == 0);
    CHECK(R.dev_agreed == (int)LINK_TABLE_N && R.dev_differ == 0);   /* all four names agreed: the tables are equal */

    for (i = 0; i < 300 && R.readings < 3; i++) tick();           /* topic: publish_reading at the device, on_publish_reading at the host */
    CHECK(R.readings >= 3 && R.last_reading == 2150);

    OK(host_configure(1000, g_now));            /* unary call of the Thermometer: configure_reporting, serve, reply */
    until(&R.configure_done, 500);
    CHECK(R.configure_done && R.configure_status == 0 && R.configure_ms == 1000 && R.device_interval_ms == 1000);

    OK(host_uptime(g_now));                     /* unary call of the second service on the same link */
    until(&R.uptime_done, 500);
    CHECK(R.uptime_done && R.uptime_status == 0);

    host_poll_every(7);                                           /* a slow consumer: the host polls every 7 ms, so credit runs out */
    OK(host_replay(8, g_now));
    t0 = g_now;
    until(&R.replay_done, 3000);
    CHECK(R.replay_done && R.replay_status == 0 && R.old_n == 8);
    for (i = 0; i < 8; i++) CHECK(R.old_values[i] == 1000 + i);   /* in order, all of them, then the REPLY with status OK */
    CHECK(R.would_block > 0);                                     /* the device found no credit and waited */
    CHECK(R.max_unpolled <= 2);                                   /* never more than the window between two polls */
    CHECK(R.step_again_moved > 0);                                /* the step after a poll that consumed sent the GRANT at once */
    CHECK(g_now - t0 < 300);
    CHECK(R.ended_n == 0 && R.replays_started == 1);              /* a stream that the device finished itself has no ended step */

    OK(host_replay(100, g_now));                /* fail_replay_readings from inside the start step */
    until(&R.replay_done, 500);
    CHECK(R.replay_done && R.replay_status == TPP_LINK_STATUS_INVALID_ARGUMENT && R.old_n == 0);
    CHECK(R.replays_failed == 1 && R.ended_n == 0);

    OK(host_replay(8, g_now));                  /* a cancel reaches the served stream as ended(CANCELLED) */
    for (i = 0; i < 2000 && R.old_n < 2; i++) tick();
    CHECK(R.old_n >= 2 && !R.replay_done);
    OK(host_cancel(g_now));
    ticks(100);
    CHECK(R.replay_done && R.replay_status == TPP_LINK_STATUS_CANCELLED);
    CHECK(R.ended_n == 1 && R.ended_status == TPP_LINK_STATUS_CANCELLED);
    CHECK(R.dev_cancelled == 1 && R.ended_hook_seen == 0);        /* the hook saw the event once, after the step of the service */
    OK(host_replay(2, g_now));                  /* the state and the slot were freed: the next replay is served */
    until(&R.replay_done, 1000);
    CHECK(R.replay_done && R.replay_status == 0 && R.old_n == 2 && R.ended_n == 1);

    host_poll_every(1);
    OK(host_replay(8, g_now));                  /* a lost session ends the served stream with UNAVAILABLE */
    for (i = 0; i < 2000 && R.old_n < 2; i++) tick();
    CHECK(R.old_n >= 2 && !R.replay_done);
    device_down(g_now);
    CHECK(R.ended_n == 2 && R.ended_status == TPP_LINK_STATUS_UNAVAILABLE);
    CHECK(R.dev_lost == 1 && R.ended_hook_seen == 0);
    CHECK(R.dev_open == 1 && R.dev_cancelled == 1 && R.host_open == 1);
    printf("service e2e ok: %d readings, %d credit waits, cancel and loss ended once each\n", R.readings, R.would_block);
    return 0;
}
