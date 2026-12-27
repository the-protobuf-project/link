/* A device with both services of two_services_one_package (the program of tests/e2e/service, role=device) and a host built from the starter alone, another table:
   the Thermometer only, prefix s_thermo_link, table solo. The names differ (api.md 6.3): the session opens with no usable id, and nothing of the services runs. */
#include <stdio.h>
#include "link.table.h"
#include "solo.table.h"
#include "solo/thermometer.service.h"
#include "programs.h"
#include "side.h"

uint64_t g_now = 1000;
results R;
static wire g_w;
static side g_host;

_Static_assert(LINK_TABLE_NAMES_DIGEST != S_TABLE_NAMES_DIGEST && LINK_TABLE_N == 4u && S_TABLE_N == 3u, "the foreign table");

#define SVC_DEVICE 0
#define SVC_P s_thermo_link
#define SVC_U S_THERMO_LINK
#define MSG_P acme_thermo_v1_
#define N solo
#include "thermo.inc"

#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main(void) {
    int i;
    CHECK(device_start(&g_w, g_now) == 0);
    CHECK(side_begin(&g_host) == 0 && s_thermo_link_attach(&g_host.hub, &solo_svc) == TPP_LINK_OK);
    CHECK(side_link(&g_host, &g_w, 1, S_TABLE_CHANNELS_NEEDED) == 0 && solo_use(g_host.link) == 0 && side_up(&g_host, 0x22u, g_now) == 0);
    for (i = 0; i < 600; i++) {
        g_now++;
        device_turn(g_now);
        if (side_open(&g_host)) solo_turn(g_now);
        side_turn(&g_host, g_now);
    }
    CHECK(R.dev_differ >= 1 && g_host.differs >= 1 && R.dev_agreed == 0 && g_host.agreed == 0);
    CHECK(solo_conf_rc == TPP_LINK_E_UNKNOWN_ID && solo_replay_rc == TPP_LINK_E_UNKNOWN_ID);
    CHECK(R.replays_started == 0 && R.readings == 0 && solo_readings == 0);
    printf("refuse: names differ, agreed 0, calls answered UNKNOWN_ID, no handler ran\n");
    return 0;
}
