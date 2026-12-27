/* Two services of one name in two packages (case two_services_two_packages: acme.a.v1.Thermometer and acme.b.v1.Thermometer) in ONE C program, as the device and as
   the host, over the memory wire. The device files are role=device (prefixes a_thermo_link, b_thermo_link, table link), the host files role=host with other prefixes
   and file names (h_a_thermo_link, h_b_thermo_link, table htab), the foreign host the package b alone (s_b_thermo_link, table solo): another table.
   Run with "agree" (device and host of one table) or "refuse" (the foreign host); the statics of an instance serve one run. */
#include <stdio.h>
#include <string.h>
#include "link.table.h"
#include "htab.table.h"
#include "solo.table.h"
#include "acme/thermo_a.service.h"
#include "acme/thermo_b.service.h"
#include "hosts/thermo_a.service.h"
#include "hosts/thermo_b.service.h"
#include "solo/thermo_b.service.h"
#include "side.h"

uint64_t g_now = 1000;
static wire g_w;
static side g_dev, g_host;

/* The tables of the device and of the host are equal: the count, the digests and every prefix digest; the foreign one is not. */
_Static_assert(LINK_TABLE_N == H_TABLE_N && LINK_TABLE_NAMES_DIGEST == H_TABLE_NAMES_DIGEST && LINK_TABLE_SCHEMA_DIGEST == H_TABLE_SCHEMA_DIGEST, "tables of both sides");
_Static_assert(LINK_TABLE_NAMES_DIGEST != S_TABLE_NAMES_DIGEST && LINK_TABLE_N == 6u && S_TABLE_N == 3u, "the foreign table");

#define SVC_DEVICE 1
#define SVC_P a_thermo_link
#define SVC_U A_THERMO_LINK
#define MSG_P acme_a_v1_
#define N a_dev
#include "thermo.inc"
#define SVC_DEVICE 1
#define SVC_P b_thermo_link
#define SVC_U B_THERMO_LINK
#define MSG_P acme_b_v1_
#define N b_dev
#include "thermo.inc"
#define SVC_DEVICE 0
#define SVC_P h_a_thermo_link
#define SVC_U H_A_THERMO_LINK
#define MSG_P acme_a_v1_
#define N a_host
#include "thermo.inc"
#define SVC_DEVICE 0
#define SVC_P h_b_thermo_link
#define SVC_U H_B_THERMO_LINK
#define MSG_P acme_b_v1_
#define N b_host
#include "thermo.inc"
#define SVC_DEVICE 0
#define SVC_P s_b_thermo_link
#define SVC_U S_B_THERMO_LINK
#define MSG_P acme_b_v1_
#define N b_solo
#include "thermo.inc"

#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

static int start(int foreign) {
    if (side_begin(&g_dev) || side_begin(&g_host)) return -1;
    if (a_thermo_link_attach(&g_dev.hub, &a_dev_svc) || b_thermo_link_attach(&g_dev.hub, &b_dev_svc)) return -2;
    if (foreign) {
        if (s_b_thermo_link_attach(&g_host.hub, &b_solo_svc)) return -3;
    } else if (h_a_thermo_link_attach(&g_host.hub, &a_host_svc) || h_b_thermo_link_attach(&g_host.hub, &b_host_svc)) {
        return -3;
    }
    if (side_link(&g_dev, &g_w, 0, LINK_TABLE_CHANNELS_NEEDED) || side_link(&g_host, &g_w, 1, foreign ? S_TABLE_CHANNELS_NEEDED : H_TABLE_CHANNELS_NEEDED)) return -4;
    if (a_dev_use(g_dev.link) || b_dev_use(g_dev.link)) return -5;
    if (foreign ? b_solo_use(g_host.link) : (a_host_use(g_host.link) || b_host_use(g_host.link))) return -6;
    return side_up(&g_dev, 0x11u, g_now) || side_up(&g_host, 0x22u, g_now) ? -7 : 0;
}
static void tick(int foreign) {
    g_now++;
    a_dev_turn(g_now);
    b_dev_turn(g_now);
    side_turn(&g_dev, g_now);
    if (side_open(&g_host)) {
        if (foreign) b_solo_turn(g_now);
        else a_host_turn(g_now), b_host_turn(g_now);
    }
    side_turn(&g_host, g_now);
}

static int agree(void) {
    int i;
    CHECK(start(0) == 0);
    CHECK(memcmp(link_table_prefix_digests, h_table_prefix_digests, sizeof link_table_prefix_digests) == 0);
    for (i = 0; i < 5000 && !(a_host_conf_done && b_host_conf_done && a_host_replay_done && b_host_replay_done && a_host_readings >= 2 && b_host_readings >= 2); i++) tick(0);
    CHECK(g_dev.opens == 1 && g_host.opens == 1 && g_dev.agreed == (int)LINK_TABLE_N && g_host.agreed == (int)H_TABLE_N && g_dev.differs == 0 && g_host.differs == 0);
    CHECK(a_host_conf_done == 1 && b_host_conf_done == 1 && a_host_conf_value == 8 && b_host_conf_value == 8 && a_dev_configured == 1 && b_dev_configured == 1);
    CHECK(a_host_replay_status == 0 && b_host_replay_status == 0 && a_host_items_n == 3 && b_host_items_n == 3);
    CHECK(a_host_items[0] == 0 && a_host_items[1] == 1 && a_host_items[2] == 2 && b_host_items[0] == 0 && b_host_items[1] == 1 && b_host_items[2] == 2);
    CHECK(a_dev_published >= 2 && b_dev_published >= 2);
    printf("agree: opened on %d names, a: %d readings, b: %d readings, both replays and calls done\n", g_host.agreed, a_host_readings, b_host_readings);
    return 0;
}
static int refuse(void) {
    int i;
    CHECK(start(1) == 0);
    for (i = 0; i < 600; i++) tick(1);
    CHECK(g_dev.differs >= 1 && g_host.differs >= 1 && g_dev.agreed == 0 && g_host.agreed == 0);
    CHECK(b_solo_conf_rc == TPP_LINK_E_UNKNOWN_ID && b_solo_replay_rc == TPP_LINK_E_UNKNOWN_ID);
    CHECK(a_dev_configured == 0 && a_dev_published == 0 && b_dev_published == 0 && b_solo_readings == 0);
    printf("refuse: names differ, agreed 0, calls answered UNKNOWN_ID, no handler ran\n");
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "agree") == 0) return agree();
    if (argc == 2 && strcmp(argv[1], "refuse") == 0) return refuse();
    printf("usage: main_two agree|refuse\n");
    return 2;
}
