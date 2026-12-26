/* End-to-end test of the generated C: two links over an in-memory pair. The device publishes a reading, the host
   calls SetInterval and gets the answer, and a call to the removed id 34 fails. Uses the stand-in nanopb header. */
#include <stdio.h>
#include <stdlib.h>
#include "acme/thermo/v1/thermo.link.h"
#include "standin_codecs.h"

typedef struct side {
    tpp_link *link;
    thermo_link_handlers h;
    uint64_t mem[2048];
} side;

static const thermo_link_codecs k_codecs = {
    sizeof(thermo_link_codecs),
    THERMO_LINK_READING_CODEC(standin_reading_encode, standin_reading_decode),
    THERMO_LINK_SET_INTERVAL_REQUEST_CODEC(standin_ms_encode, standin_ms_decode),
    THERMO_LINK_SET_INTERVAL_RESPONSE_CODEC(standin_ms_encode, standin_ms_decode),
};
static const uint8_t k_proto[1] = {TPP_LINK_CODEC_PROTOBUF};

static int g_reading_seen, g_interval_ms, g_result_ms, g_results, g_bad_status;
static acme_thermo_v1_Reading g_reading;

static int32_t on_reading(void *user, const acme_thermo_v1_Reading *m) {
    (void)user;
    g_reading = *m;
    g_reading_seen++;
    return TPP_LINK_OK;
}
static uint64_t g_now = 1000;
static int32_t on_set_interval(void *user, const thermo_link_call_ctx *cx, const acme_thermo_v1_SetIntervalRequest *req) {
    acme_thermo_v1_SetIntervalResponse rep;
    (void)user;
    g_interval_ms = (int)req->ms;
    rep.ms = req->ms;
    return thermo_link_reply_set_interval(cx, 0, &rep, g_now) == TPP_LINK_OK ? TPP_LINK_OK : TPP_LINK_E_BUSY;
}
static void on_result(void *user, const tpp_link_result *r) {
    acme_thermo_v1_SetIntervalResponse rep;
    (void)user;
    if (r->status == 0 && k_codecs.set_interval_response.decode(r->payload, r->payload_len, &rep) == TPP_LINK_OK) {
        g_result_ms = (int)rep.ms;
        g_results++;
    }
}
static void on_bad(void *user, const tpp_link_result *r) {
    (void)user;
    g_bad_status = (int)r->status;
}

static int start(side *s, uint32_t nonce) {
    tpp_link_config cfg;
    memset(&cfg, 0, sizeof cfg);
    cfg.struct_size = sizeof cfg;
    cfg.abi_version = TPP_LINK_ABI_VERSION;
    thermo_link_fill_config(&cfg);
    cfg.codecs = k_proto;
    cfg.codecs_len = 1;
    cfg.transport_flags = TPP_LINK_T_BOUNDARIES | TPP_LINK_T_INTEGRITY | TPP_LINK_T_ORDERED | TPP_LINK_T_RELIABLE;
    cfg.max_packet = 244;
    cfg.mtu = 20;
    cfg.channels = THERMO_LINK_CHANNELS_NEEDED;
    cfg.max_message = 256;
    cfg.rx_slots = 2;
    cfg.tx_slots = 2;
    cfg.max_calls = 2;
    cfg.user = &s->h;
    cfg.on_message = thermo_link_on_message;
    cfg.on_request = thermo_link_on_request;
    s->h.struct_size = sizeof s->h;
    s->h.codecs = &k_codecs;
    if (tpp_link_state_size(&cfg) > sizeof s->mem) return -1;
    if (tpp_link_init(s->mem, sizeof s->mem, &cfg, &s->link) != TPP_LINK_OK) return -2;
    return tpp_link_transport_up(s->link, nonce, g_now) == TPP_LINK_OK ? 0 : -3;
}

static int move(side *from, side *to) {
    uint8_t unit[300];
    uint32_t n = 0, moved = 0;
    while (tpp_link_poll_send(from->link, unit, sizeof unit, &n, g_now) == TPP_LINK_OK && n > 0) {
        (void)tpp_link_receive(to->link, unit, n, g_now);
        moved++;
    }
    return (int)moved;
}
static void run(side *a, side *b, int ms) {
    int i, quiet = 0;
    for (i = 0; i < ms && quiet < 3; i++) {
        int moved;
        g_now++;
        tpp_link_tick(a->link, g_now);
        tpp_link_tick(b->link, g_now);
        moved = move(a, b) + move(b, a);
        quiet = moved ? 0 : quiet + 1;
    }
}

#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main(void) {
    static side host, device;
    acme_thermo_v1_Reading r = {-215, 42};
    acme_thermo_v1_SetIntervalRequest req = {1500};
    tpp_link_call_args raw;
    uint32_t call_id = 0, i;
    CHECK(start(&host, 0x11u) == 0 && start(&device, 0x22u) == 0);
    host.h.reading = on_reading;
    device.h.set_interval = on_set_interval;
    for (i = 0; i < 100 && !(tpp_link_get_state(host.link) == TPP_LINK_STATE_OPEN && tpp_link_get_state(device.link) == TPP_LINK_STATE_OPEN); i++) run(&host, &device, 5);
    CHECK(tpp_link_get_state(host.link) == TPP_LINK_STATE_OPEN);
    CHECK(tpp_link_get_state(device.link) == TPP_LINK_STATE_OPEN);

    CHECK(thermo_link_publish_reading(device.link, &k_codecs, &r, g_now) == TPP_LINK_OK);
    run(&host, &device, 50);
    CHECK(g_reading_seen == 1 && g_reading.centi_c == -215 && g_reading.uptime_s == 42);

    CHECK(thermo_link_call_set_interval(host.link, &k_codecs, &req, THERMO_LINK_SET_INTERVAL_DEFAULT_DEADLINE_MS, on_result, NULL, &call_id, g_now) == TPP_LINK_OK);
    run(&host, &device, 100);
    CHECK(g_interval_ms == 1500 && g_results == 1 && g_result_ms == 1500);

    memset(&raw, 0, sizeof raw);
    raw.struct_size = sizeof raw;
    raw.abi_version = TPP_LINK_ABI_VERSION;
    raw.user = NULL;
    raw.on_result = on_bad;
    raw.channel = 2;
    raw.id = 34;
    raw.deadline_ms = 500;
    g_bad_status = 0;
    CHECK(tpp_link_call(host.link, &raw, &call_id, g_now) == TPP_LINK_OK);
    run(&host, &device, 100);
    CHECK(g_bad_status != 0);
    printf("e2e c ok: reading %d/%u, interval %d, result %d, removed id 34 -> status %d\n", (int)g_reading.centi_c, (unsigned)g_reading.uptime_s, g_interval_ms, g_result_ms, g_bad_status);
    return 0;
}
