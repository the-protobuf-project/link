/* The device program of generator.md 12.11 (role=device, two services, one hub, one link), as functions of one process over the memory wire. Every handler
   uses the now_ms it is given; the replay is sent from its start step and from its ready step, never from a poll of the turn. */
#include <string.h>
#include "tpp/link/core/options.h"   /* TPP_LINK_STREAMING: the window is 0 in a build without streaming */
#include "link.table.h"
#include "acme/thermo/v1/Device.service.h"
#include "acme/thermo/v1/Thermometer.service.h"
#include "codecs.h"
#include "programs.h"

static uint64_t g_mem[8192];
static tpp_link *g_link;
static wire *g_wire;
static tpp_link_hub g_hub;
static thermo_link g_thermometer;
static device_link g_device;
static uint64_t g_next_reading, g_interval_ms = 20;
static acme_thermo_v1_Reading g_store[16];
static uint32_t g_stored;
static struct { thermo_link_call_ctx cx; uint32_t at, end; int active; } g_replay;
static struct { device_link_call_ctx cx; int hold, held; } g_uptime;

/* The application's own events. The hub calls it last, after the services, once for every event (12.13.5). */
static void on_event(void *user, const tpp_link_event *e) {
    (void)user;
    if (e->code == TPP_LINK_EV_OPEN) R.dev_open++, R.dev_agreed = e->arg;
    if (e->code == TPP_LINK_EV_NAMES_DIFFER) R.dev_differ++;
    if (e->code == TPP_LINK_EV_CALL_CANCELLED) R.dev_cancelled++;
    if (e->code == TPP_LINK_EV_LOST) R.dev_lost++;
}
static int32_t on_configure_reporting(void *user, const thermo_link_call_ctx *cx, const acme_thermo_v1_ConfigureReportingRequest *req, uint64_t now_ms) {
    acme_thermo_v1_ConfigureReportingResponse rep = { .interval = req->interval };
    (void)user;
    seen(now_ms);
    if (millis(&req->interval) == 7777u) {                    /* a status that makes no sense sends nothing and is INVALID_ARGUMENT; the real reply follows */
        R.reply17_rc = thermo_link_reply_configure_reporting(cx, 17, &rep, now_ms);
        R.replyneg_rc = thermo_link_reply_configure_reporting(cx, -1, &rep, now_ms);
    }
    if (thermo_link_reply_configure_reporting(cx, 0, &rep, now_ms) != TPP_LINK_OK) return TPP_LINK_E_BUSY;   /* nothing done: sent again */
    g_interval_ms = R.device_interval_ms = millis(&req->interval);
    return TPP_LINK_OK;
}
static int32_t on_report_uptime(void *user, const device_link_call_ctx *cx, const acme_thermo_v1_ReportUptimeRequest *req, uint64_t now_ms) {
    acme_thermo_v1_ReportUptimeResponse rep = { .uptime = from_ms(now_ms) };
    (void)user; (void)req;
    seen(now_ms);
    if (g_uptime.hold) {                                      /* kept: the call is answered late, or it ends first */
        g_uptime.cx = *cx;
        g_uptime.held = 1;
        return TPP_LINK_OK;
    }
    return device_link_reply_report_uptime(cx, 0, &rep, now_ms) == TPP_LINK_OK ? TPP_LINK_OK : TPP_LINK_E_BUSY;
}
void device_hold_uptime(int on) { g_uptime.hold = on; }
int32_t device_late_uptime(uint64_t now) {
    acme_thermo_v1_ReportUptimeResponse rep = { .uptime = from_ms(now) };
    return device_link_reply_report_uptime(&g_uptime.cx, 0, &rep, now);
}

/* Sends the items of the replay until the host has no room (WOULD_BLOCK: the ready step comes after CAN_SEND), then ends the call with OK. NOT_FOUND is the end of the call. */
static void replay_pump(uint64_t now_ms) {
    int32_t rc = TPP_LINK_OK;
    while (g_replay.at < g_replay.end) {
        acme_thermo_v1_ReplayReadingsResponse item = { .reading = g_store[g_replay.at] };
        rc = thermo_link_send_replay_readings(&g_replay.cx, &item, now_ms);
        if (rc != TPP_LINK_OK) break;
        g_replay.at++;
    }
    if (rc == TPP_LINK_E_WOULD_BLOCK) {
        R.would_block++;
        return;
    }
    if (rc == TPP_LINK_OK) rc = thermo_link_finish_replay_readings(&g_replay.cx, now_ms);
    if (rc != TPP_LINK_E_WOULD_BLOCK) g_replay.active = 0;
}
static int32_t on_replay_start(void *user, const thermo_link_call_ctx *cx, const acme_thermo_v1_ReplayReadingsRequest *req, uint64_t now_ms) {
    uint32_t n = req->count > 0 && (uint32_t)req->count < g_stored ? (uint32_t)req->count : g_stored;
    (void)user;
    seen(now_ms);
    if (req->count > 60) {                                   /* the proto says 1..60: this call is refused from inside the start step */
        R.replays_failed++;
        R.fail0_rc = thermo_link_fail_replay_readings(cx, 0, now_ms);       /* OK is no failure: nothing is sent */
        R.fail17_rc = thermo_link_fail_replay_readings(cx, 17, now_ms);
        return thermo_link_fail_replay_readings(cx, TPP_LINK_STATUS_INVALID_ARGUMENT, now_ms) == TPP_LINK_OK ? TPP_LINK_OK : TPP_LINK_E_BUSY;
    }
    if (g_replay.active) return TPP_LINK_E_BUSY;             /* one replay at a time: the host sends the REQUEST again */
    g_replay.cx = *cx;                                        /* a handler may copy the context (7.2) */
    g_replay.at = g_stored - n;
    g_replay.end = g_stored;
    g_replay.active = 1;
    R.replays_started++;
    replay_pump(now_ms);
    return TPP_LINK_OK;
}
static void on_replay_ready(void *user, const thermo_link_call_ctx *cx, uint64_t now_ms) {
    (void)user; (void)cx;
    seen(now_ms);
    R.ready_n++;
    if (g_replay.active) replay_pump(now_ms);
}
static void on_replay_failed(void *user, const thermo_link_call_ctx *cx, int32_t status, uint64_t now_ms) {
    (void)user; (void)cx; (void)status;
    seen(now_ms);
    g_replay.active = 0;                                      /* a reply item failed for the host: the application decides */
}
static void on_replay_ended(void *user, const thermo_link_call_ctx *cx, int32_t status, uint64_t now_ms) {
    (void)user; (void)cx;
    seen(now_ms);
    R.ended_n++;
    R.ended_status = status;
    R.ended_hook_seen = status == TPP_LINK_STATUS_CANCELLED ? R.dev_cancelled : R.dev_lost;   /* 0: the hook comes after the services */
    g_replay.active = 0;                                      /* cancelled, expired or session lost: free the state, or every later request is BUSY */
}
static const thermo_link_replay_readings_steps g_replay_steps = { .start = on_replay_start, .failed = on_replay_failed, .ended = on_replay_ended, .ready = on_replay_ready };

/* One turn: step the link, then poll every service, and step again while a poll did something (its GRANTs, retries and ready steps are sent by a step). */
static void turn(uint64_t now) {
    do {
        tpp_link_tick(g_link, now);
        (void)wire_move(g_wire, 0, now);
    } while (tpp_link_hub_poll(&g_hub, now) != 0);
}

int device_start(wire *w, uint64_t now) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .transport_flags = TPP_LINK_T_BOUNDARIES | TPP_LINK_T_INTEGRITY | TPP_LINK_T_ORDERED | TPP_LINK_T_RELIABLE,
        .max_packet = 244, .mtu = 244, .channels = LINK_TABLE_CHANNELS_NEEDED, .max_message = 256, .rx_slots = 2, .tx_slots = 2, .max_calls = 4, .stream_window = TPP_LINK_STREAMING ? 2 : 0 };
    uint32_t i;
    for (i = 0; i < 8; i++) g_store[i].centi_celsius = 1000 + (int32_t)i;
    g_stored = 8;
    if (tpp_link_hub_on_event(&g_hub, on_event, NULL) != TPP_LINK_OK) return -1;
    if (thermo_link_attach(&g_hub, &g_thermometer) != TPP_LINK_OK || device_link_attach(&g_hub, &g_device) != TPP_LINK_OK) return -2;
    if (tpp_link_hub_fill(&g_hub, &cfg) != TPP_LINK_OK) return -3;
    if (tpp_link_state_size(&cfg) > sizeof g_mem || tpp_link_init(g_mem, sizeof g_mem, &cfg, &g_link) != TPP_LINK_OK) return -4;
    if (thermo_link_use(&g_thermometer, g_link, &g_thermo_codecs) != TPP_LINK_OK || device_link_use(&g_device, g_link, &g_device_codecs) != TPP_LINK_OK) return -5;
    if (thermo_link_serve_configure_reporting(&g_thermometer, on_configure_reporting, NULL) != TPP_LINK_OK) return -6;
    if (thermo_link_serve_replay_readings(&g_thermometer, &g_replay_steps, NULL) != TPP_LINK_OK) return -7;
    if (device_link_serve_report_uptime(&g_device, on_report_uptime, NULL) != TPP_LINK_OK) return -8;
    if (thermo_link_serve_configure_reporting(&g_thermometer, on_configure_reporting, NULL) == TPP_LINK_OK) return -9;   /* a second serve is refused */
    g_wire = w;
    w->end[0] = g_link;
    return tpp_link_transport_up(g_link, 0x11u, now) == TPP_LINK_OK ? 0 : -10;
}

void device_turn(uint64_t now) {
    if (now >= g_next_reading) {
        acme_thermo_v1_PublishReadingRequest pr = { .reading = { .centi_celsius = 2150, .uptime = from_ms(now) } };
        g_next_reading = now + (thermo_link_publish_reading(&g_thermometer, &pr, now) == TPP_LINK_OK ? g_interval_ms : 5u);
    }
    turn(now);
}

void device_down(uint64_t now) { (void)tpp_link_transport_down(g_link, now); }
int device_open(void) { return tpp_link_get_state(g_link) == TPP_LINK_STATE_OPEN; }
