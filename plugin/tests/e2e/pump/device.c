/* The device of the Pump service (role=device) over the memory wire: serves Push, Pull and Chat. What it does is chosen by R.dev_mode (programs.h): it serves,
   fails the call at the third item, sends nothing (a silent Pull), or answers a Chat in its END step (which is BUSY while the host has no room). One call at a time. */
#include <string.h>
#include "link.table.h"
#include "acme/stream/v1/stream.service.h"
#include "codecs.h"
#include "programs.h"

static uint64_t g_mem[8192];
static tpp_link *g_link;
static wire *g_wire;
static tpp_link_hub g_hub;
static pump_link g_pump;
static uint64_t g_now;
static unsigned g_every = 1;
static struct { int active; } g_push;
static struct { pump_link_call_ctx cx; int active, silent; unsigned at, n; } g_pull;
static struct { pump_link_call_ctx cx; int active, end_seen; uint32_t q[48]; unsigned qn, qat; } g_chat;

static void on_ended(void *user, const pump_link_call_ctx *cx, int32_t status) {   /* cancelled, expired or lost: free the state of every method (one call at a time) */
    (void)user; (void)cx;
    R.ended_n++;
    R.ended_status = (unsigned)status;
    g_push.active = g_pull.active = g_chat.active = 0;
}
static int32_t push_start(void *user, const pump_link_call_ctx *cx) {
    (void)user; (void)cx;
    g_push.active = 1;
    R.dev_push_n = 0;
    return TPP_LINK_OK;
}
static int32_t push_item(void *user, const pump_link_call_ctx *cx, const acme_stream_v1_Item *it) {
    (void)user;
    if (R.dev_push_n < 64) R.dev_push[R.dev_push_n++] = it->value;
    if (R.dev_mode == MODE_FAIL && R.dev_push_n == 3) {      /* the device ends the call with a failure in the middle of the request stream */
        (void)pump_link_reply_push(cx, TPP_LINK_STATUS_INVALID_ARGUMENT, NULL, g_now);
        g_push.active = 0;
    }
    return TPP_LINK_OK;
}
static int32_t push_end(void *user, const pump_link_call_ctx *cx) {
    acme_stream_v1_Done d = { R.dev_push_n };
    (void)user;
    R.end_calls++;
    return pump_link_reply_push(cx, 0, &d, g_now) == TPP_LINK_OK ? TPP_LINK_OK : TPP_LINK_E_BUSY;
}
static const pump_link_push_steps g_push_steps = { .start = push_start, .item = push_item, .end = push_end, .ended = on_ended };

static int32_t pull_start(void *user, const pump_link_call_ctx *cx, const acme_stream_v1_PullRequest *req) {
    (void)user;
    g_pull.cx = *cx;                                         /* a handler may copy the context (7.2) */
    g_pull.active = 1;
    g_pull.silent = R.dev_mode == MODE_SILENT;
    g_pull.at = 0;
    g_pull.n = req->count;
    return TPP_LINK_OK;
}
static const pump_link_pull_steps g_pull_steps = { .start = pull_start, .ended = on_ended };

static int32_t chat_start(void *user, const pump_link_call_ctx *cx) {
    (void)user;
    g_chat.cx = *cx;
    g_chat.active = 1;
    g_chat.end_seen = 0;
    g_chat.qn = g_chat.qat = 0;
    R.dev_chat_n = 0;
    return TPP_LINK_OK;
}
static int32_t chat_item(void *user, const pump_link_call_ctx *cx, const acme_stream_v1_Item *it) {
    acme_stream_v1_Item echo = { it->value * 2u };
    (void)user;
    if (g_chat.qn >= 48) return TPP_LINK_E_BUSY;               /* no room to queue the echo: the item is sent again */
    if (R.dev_chat_n < 64) R.dev_chat[R.dev_chat_n++] = it->value;
    if (R.dev_mode == MODE_FAIL && R.dev_chat_n == 3) {
        (void)pump_link_fail_chat(cx, TPP_LINK_STATUS_INVALID_ARGUMENT, g_now);
        g_chat.active = 0;
        return TPP_LINK_OK;
    }
    g_chat.q[g_chat.qn++] = echo.value;                       /* the echoes go out as the credit allows (device_turn), or in the END step (MODE_DRAIN) */
    return TPP_LINK_OK;
}
static int32_t chat_end(void *user, const pump_link_call_ctx *cx) {
    (void)user;
    R.end_calls++;
    if (R.dev_mode != MODE_DRAIN) {
        g_chat.end_seen = 1;                                 /* device_turn finishes the call after the last echo */
        return TPP_LINK_OK;
    }
    while (g_chat.qat < g_chat.qn) {                         /* MODE_DRAIN: BUSY while the host has no room; the step runs again after CAN_SEND */
        acme_stream_v1_Item echo = { g_chat.q[g_chat.qat] };
        if (pump_link_send_chat(cx, &echo, g_now) != TPP_LINK_OK) {
            R.end_busy++;
            return TPP_LINK_E_BUSY;
        }
        g_chat.qat++;
    }
    g_chat.active = 0;
    return pump_link_finish_chat(cx, g_now) == TPP_LINK_OK ? TPP_LINK_OK : TPP_LINK_E_BUSY;
}
static const pump_link_chat_steps g_chat_steps = { .start = chat_start, .item = chat_item, .end = chat_end, .ended = on_ended };

int device_start(wire *w, uint64_t now) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .transport_flags = TPP_LINK_T_BOUNDARIES | TPP_LINK_T_INTEGRITY | TPP_LINK_T_ORDERED | TPP_LINK_T_RELIABLE,
        .max_packet = 244, .mtu = 244, .channels = LINK_TABLE_CHANNELS_NEEDED, .max_message = 256, .rx_slots = 2, .tx_slots = 2, .max_calls = 4, .stream_window = 2 };
    if (pump_link_attach(&g_hub, &g_pump) != TPP_LINK_OK || tpp_link_hub_fill(&g_hub, &cfg) != TPP_LINK_OK) return -1;
    if (tpp_link_state_size(&cfg) > sizeof g_mem || tpp_link_init(g_mem, sizeof g_mem, &cfg, &g_link) != TPP_LINK_OK) return -2;
    if (pump_link_use(&g_pump, g_link, &g_codecs) != TPP_LINK_OK) return -3;
    if (pump_link_serve_push(&g_pump, &g_push_steps, NULL) || pump_link_serve_pull(&g_pump, &g_pull_steps, NULL) || pump_link_serve_chat(&g_pump, &g_chat_steps, NULL)) return -4;
    g_wire = w;
    w->end[0] = g_link;
    return tpp_link_transport_up(g_link, 0x11u, now) == TPP_LINK_OK ? 0 : -5;
}

void device_every(unsigned n) { g_every = n; }
void device_turn(uint64_t now) {
    g_now = now;
    if (g_pull.active && !g_pull.silent) {                   /* a reply stream with credit: a send says WOULD_BLOCK when the host has no room */
        int32_t rc = TPP_LINK_OK;
        if (g_pull.at < g_pull.n) {
            acme_stream_v1_Item it = { g_pull.at + 1u };
            rc = pump_link_send_pull(&g_pull.cx, &it, now);
            if (rc == TPP_LINK_OK) g_pull.at++;
            if (rc == TPP_LINK_E_WOULD_BLOCK) R.dev_would_block++;
        }
        if (rc == TPP_LINK_OK && g_pull.at == g_pull.n) {
            rc = pump_link_finish_pull(&g_pull.cx, now);
            if (rc == TPP_LINK_OK) g_pull.active = 0;
        }
        if (rc == TPP_LINK_E_NOT_FOUND) g_pull.active = 0;
    }
    if (g_chat.active && R.dev_mode != MODE_DRAIN) {         /* the echoes, then the final reply, as the credit allows */
        int32_t rc = TPP_LINK_OK;
        if (g_chat.qat < g_chat.qn) {
            acme_stream_v1_Item echo = { g_chat.q[g_chat.qat] };
            rc = pump_link_send_chat(&g_chat.cx, &echo, now);
            if (rc == TPP_LINK_OK) g_chat.qat++;
            if (rc == TPP_LINK_E_WOULD_BLOCK) R.dev_would_block++;
        }
        if (rc == TPP_LINK_OK && g_chat.end_seen && g_chat.qat == g_chat.qn) rc = pump_link_finish_chat(&g_chat.cx, now);
        if (rc == TPP_LINK_E_NOT_FOUND || (rc == TPP_LINK_OK && g_chat.end_seen && g_chat.qat == g_chat.qn)) g_chat.active = 0;
    }
    do {                                                      /* the poll runs every g_every ms: the consumer is slow */
        tpp_link_tick(g_link, now);
        (void)wire_move(g_wire, 0, now);
    } while (now % g_every == 0 && tpp_link_hub_poll(&g_hub, now) != 0);
}
int device_open(void) { return tpp_link_get_state(g_link) == TPP_LINK_STATE_OPEN; }
