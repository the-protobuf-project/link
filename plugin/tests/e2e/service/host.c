/* The host program of generator.md 12.11 (role=host, two services, one hub, one link) over the memory wire. Its generated names carry the prefix h_
   (link.yaml of the host run: c_prefix h_thermo_link and h_device_link, table htab), because device and host are linked into one process here. */
#include <string.h>
#include "tpp/link/core/options.h"   /* TPP_LINK_STREAMING: the window is 0 in a build without streaming */
#include "htab.table.h"
#include "acme/thermo/v1/Device.service.h"
#include "acme/thermo/v1/Thermometer.service.h"
#include "codecs_host.h"
#include "programs.h"

static uint64_t g_mem[8192];
static tpp_link *g_link;
static wire *g_wire;
static tpp_link_hub g_hub;
static h_thermo_link g_thermometer;
static h_device_link g_device;
static unsigned g_every = 1;
static int g_unpolled;

static void on_event(void *user, const tpp_link_event *e) {   /* the application's events: last, once for every event */
    (void)user;
    if (e->code == TPP_LINK_EV_OPEN) R.host_open++;
    if (e->code == TPP_LINK_EV_LOST) R.host_lost++;
}
static int32_t on_reading(void *user, const acme_thermo_v1_PublishReadingRequest *m, uint64_t now_ms) {
    (void)user;
    seen(now_ms);
    R.readings++;
    R.last_reading = (int)m->reading.centi_celsius;
    return TPP_LINK_OK;
}
static void on_reporting(void *user, int32_t status, const acme_thermo_v1_ConfigureReportingResponse *rep, uint64_t now_ms) {
    (void)user;
    seen(now_ms);
    R.configure_status = status;
    R.configure_ms = rep != NULL ? millis(&rep->interval) : 0u;   /* rep is NULL unless status is 0 */
    R.configure_done = 1;
}
static void on_uptime(void *user, int32_t status, const acme_thermo_v1_ReportUptimeResponse *rep, uint64_t now_ms) {
    (void)user; (void)rep;
    seen(now_ms);
    R.uptime_at = now_ms;
    R.uptime_status = status;
    R.uptime_done = 1;
}
static int32_t on_old(void *user, uint32_t call_id, const acme_thermo_v1_ReplayReadingsResponse *item, uint64_t now_ms) {
    (void)user; (void)call_id;
    seen(now_ms);
    if (R.old_n < 16) R.old_values[R.old_n++] = (int)item->reading.centi_celsius;
    if (++g_unpolled > R.max_unpolled) R.max_unpolled = g_unpolled;
    return TPP_LINK_OK;                                       /* taken: the poll of the service consumes it and the credit flows back */
}
static void on_replay_done(void *user, int32_t status, uint64_t now_ms) {
    (void)user;
    seen(now_ms);
    R.replay_at = now_ms;
    R.replay_status = status;
    R.replay_done = 1;
}

/* One turn: step the link, then poll every service (a slow consumer polls every g_every ms), and step again while a poll did something. */
static void turn(uint64_t now) {
    int again = 0;
    do {
        uint32_t moved;
        tpp_link_tick(g_link, now);
        moved = wire_move(g_wire, 1, now);
        if (again && moved > 0u) R.step_again_moved++;        /* the GRANT of a consumed item went out in this very turn */
        again = 0;
        if (now % g_every == 0u && tpp_link_hub_poll(&g_hub, now) != 0) {
            again = 1;
            g_unpolled = 0;
        }
    } while (again);
}

int host_start(wire *w, uint64_t now) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .transport_flags = TPP_LINK_T_BOUNDARIES | TPP_LINK_T_INTEGRITY | TPP_LINK_T_ORDERED | TPP_LINK_T_RELIABLE,
        .max_packet = 244, .mtu = 244, .channels = H_TABLE_CHANNELS_NEEDED, .max_message = 256, .rx_slots = 2, .tx_slots = 2, .max_calls = 4, .stream_window = TPP_LINK_STREAMING ? 2 : 0 };
    if (tpp_link_hub_on_event(&g_hub, on_event, NULL) != TPP_LINK_OK) return -1;
    if (h_thermo_link_attach(&g_hub, &g_thermometer) != TPP_LINK_OK || h_device_link_attach(&g_hub, &g_device) != TPP_LINK_OK) return -2;
    if (tpp_link_hub_fill(&g_hub, &cfg) != TPP_LINK_OK) return -3;
    if (tpp_link_state_size(&cfg) > sizeof g_mem || tpp_link_init(g_mem, sizeof g_mem, &cfg, &g_link) != TPP_LINK_OK) return -4;
    if (h_thermo_link_use(&g_thermometer, g_link, &g_thermo_codecs) != TPP_LINK_OK || h_device_link_use(&g_device, g_link, &g_device_codecs) != TPP_LINK_OK) return -5;
    if (h_thermo_link_on_publish_reading(&g_thermometer, on_reading, NULL) != TPP_LINK_OK) return -6;
    g_wire = w;
    w->end[1] = g_link;
    return tpp_link_transport_up(g_link, 0x22u, now) == TPP_LINK_OK ? 0 : -7;
}

void host_turn(uint64_t now) { turn(now); }
int host_configure(uint64_t ms, uint64_t now) {
    acme_thermo_v1_ConfigureReportingRequest cr = { .interval = from_ms(ms) };
    R.configure_done = 0;
    return h_thermo_link_configure_reporting(&g_thermometer, &cr, on_reporting, NULL, 0u, NULL, now);   /* the default deadline, no call id wanted */
}
int host_uptime(uint32_t deadline_ms, uint64_t now) {
    acme_thermo_v1_ReportUptimeRequest ur = { 0 };
    R.uptime_done = 0;
    return h_device_link_report_uptime(&g_device, &ur, on_uptime, NULL, deadline_ms, &R.uptime_call, now);
}
int host_replay(int count, uint32_t deadline_ms, uint64_t now) {
    acme_thermo_v1_ReplayReadingsRequest rr = { .count = count };
    R.old_n = 0;
    R.replay_done = 0;
    g_unpolled = 0;
    return h_thermo_link_replay_readings(&g_thermometer, &rr, on_old, on_replay_done, NULL, deadline_ms, &R.replay_call_id, now);
}
int host_cancel(uint64_t now) { return h_thermo_link_cancel_replay_readings(&g_thermometer, R.replay_call_id, now); }
int host_cancel_uptime(uint32_t call_id, uint64_t now) { return h_device_link_cancel_report_uptime(&g_device, call_id, now); }
int host_cancel_replay(uint32_t call_id, uint64_t now) { return h_thermo_link_cancel_replay_readings(&g_thermometer, call_id ? call_id : R.replay_call_id, now); }
void host_poll_every(unsigned n) { g_every = n; }
int host_open(void) { return tpp_link_get_state(g_link) == TPP_LINK_STATE_OPEN; }
