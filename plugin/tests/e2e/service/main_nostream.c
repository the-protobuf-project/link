/* The programs of the two services (device.c, host.c) with a runtime built without streaming (TPP_LINK_STREAMING=0): the session opens, the topic reaches the host,
   the unary calls of both services are served and answered, and the stream method is refused by its caller and never reaches the device. */
#include <stdio.h>
#include <string.h>
#include "htab.table.h"
#include "link.table.h"
#include "programs.h"

results R;
static wire g_w;
static uint64_t g_now = 1000;

#define OK(c) do { int rc_ = (c); if (rc_ != TPP_LINK_OK) { printf("FAIL line %d: %s returned %d\n", __LINE__, #c, rc_); return 1; } } while (0)
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

static void tick(void) {
    g_now++;
    R.clock = g_now;
    device_turn(g_now);
    host_turn(g_now);
}
static void until(const int *flag, int max) {
    int i;
    for (i = 0; i < max && !*flag; i++) tick();
}

int main(void) {
    int i;
    CHECK(TPP_LINK_STREAMING == 0);
    CHECK(device_start(&g_w, g_now) == 0 && host_start(&g_w, g_now) == 0);
    for (i = 0; i < 2000 && !(device_open() && host_open()); i++) tick();
    CHECK(device_open() && host_open() && R.dev_open == 1 && R.host_open == 1);
    CHECK(R.dev_agreed == (int)LINK_TABLE_N && R.dev_differ == 0);
    for (i = 0; i < 300 && R.readings < 3; i++) tick();                       /* the topic */
    CHECK(R.readings >= 3 && R.last_reading == 2150);
    OK(host_configure(1000, g_now));                                           /* a unary call of the Thermometer */
    until(&R.configure_done, 500);
    CHECK(R.configure_done && R.configure_status == 0 && R.configure_ms == 1000 && R.device_interval_ms == 1000);
    OK(host_uptime(0u, g_now));                                                    /* a unary call of the Device, on the same link */
    until(&R.uptime_done, 500);
    CHECK(R.uptime_done && R.uptime_status == 0);
    CHECK(host_replay(4, 0u, g_now) == TPP_LINK_E_UNSUPPORTED);                    /* the stream method: refused before the REQUEST, as the peer has no stream window */
    for (i = 0; i < 100; i++) tick();
    CHECK(R.replays_started == 0 && R.ended_n == 0 && !R.replay_done);
    printf("service nostream ok: topic, two unary calls served, stream refused (TPP_LINK_STREAMING=%d)\n", TPP_LINK_STREAMING);
    return 0;
}
