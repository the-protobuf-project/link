/* The host of the Pump service (role=host, prefix h_pump_link, table htab) over the memory wire: calls Push, Pull and Chat as host_call says, sends the request items
   as credit allows (from the call and from the ready callback, which the service runs after a put that was refused), and takes the reply items at a pace that host_every sets. */
#include <string.h>
#include "htab.table.h"
#include "acme/stream/v1/stream.service.h"
#include "codecs_host.h"
#include "programs.h"

static uint64_t g_mem[8192];
static tpp_link *g_link;
static wire *g_wire;
static tpp_link_hub g_hub;
static h_pump_link g_pump;
static unsigned g_every = 1;
static struct { uint32_t call; unsigned next, n; int ended; } g_push, g_chat;
static uint32_t g_pull_call;

static void push_done(void *user, int32_t status, const acme_stream_v1_Done *rep, uint64_t now_ms) {
    (void)user;
    seen(now_ms);
    R.push_status = status;
    R.push_count = rep != NULL ? rep->count : 0u;   /* rep is NULL unless status is 0 */
    R.push_done = 1;
    g_push.call = 0;
}
static int32_t chat_item(void *user, uint32_t call_id, const acme_stream_v1_Item *it, uint64_t now_ms) {
    (void)user; (void)call_id;
    seen(now_ms);
    if (R.chat_n < 64) R.chat_items[R.chat_n++] = it->value;
    return TPP_LINK_OK;                                       /* taken: the poll of the service consumes it and the credit flows back */
}
static void chat_done(void *user, int32_t status, uint64_t now_ms) {
    (void)user;
    seen(now_ms);
    R.chat_status = status;
    R.chat_done = 1;
    g_chat.call = 0;
}
static int32_t pull_item(void *user, uint32_t call_id, const acme_stream_v1_Item *it, uint64_t now_ms) {
    (void)user; (void)call_id;
    seen(now_ms);
    if (R.pull_n < 64) R.pull_items[R.pull_n++] = it->value;
    return TPP_LINK_OK;
}
static void pull_done(void *user, int32_t status, uint64_t now_ms) {
    (void)user;
    seen(now_ms);
    R.pull_at = now_ms;
    R.pull_status = status;
    R.pull_done = 1;
    g_pull_call = 0;
}

/* The request items of Push as far as the credit goes, then its END. WOULD_BLOCK from either: the ready callback comes after CAN_SEND. */
static void push_pump(uint64_t now) {
    int32_t rc = TPP_LINK_OK;
    while (g_push.call != 0 && g_push.next <= g_push.n) {
        acme_stream_v1_Item it = { g_push.next };
        rc = h_pump_link_put_push(&g_pump, g_push.call, &it, now);
        if (rc != TPP_LINK_OK) break;
        g_push.next++;
    }
    if (rc == TPP_LINK_E_WOULD_BLOCK) R.host_would_block++;
    if (rc == TPP_LINK_OK && g_push.call != 0 && !g_push.ended) {
        rc = h_pump_link_end_push(&g_pump, g_push.call, now);
        g_push.ended = rc == TPP_LINK_OK;
        if (rc == TPP_LINK_E_WOULD_BLOCK) R.host_would_block++;
    }
}
static void push_ready(void *user, uint32_t call_id, uint64_t now_ms) {
    (void)user; (void)call_id;
    seen(now_ms);
    R.host_ready++;
    push_pump(now_ms);
}
static void chat_pump(uint64_t now) {
    int32_t rc = TPP_LINK_OK;
    while (g_chat.call != 0 && g_chat.next <= g_chat.n) {
        acme_stream_v1_Item it = { g_chat.next };
        rc = h_pump_link_put_chat(&g_pump, g_chat.call, &it, now);
        if (rc != TPP_LINK_OK) break;
        g_chat.next++;
    }
    if (rc == TPP_LINK_E_WOULD_BLOCK) R.host_would_block++;
    if (rc == TPP_LINK_OK && g_chat.call != 0 && !g_chat.ended) {
        rc = h_pump_link_end_chat(&g_pump, g_chat.call, now);
        g_chat.ended = rc == TPP_LINK_OK;
        if (rc == TPP_LINK_E_WOULD_BLOCK) R.host_would_block++;
    }
}
static void chat_ready(void *user, uint32_t call_id, uint64_t now_ms) {
    (void)user; (void)call_id;
    seen(now_ms);
    R.host_ready++;
    chat_pump(now_ms);
}

int host_start(wire *w, uint64_t now) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .transport_flags = TPP_LINK_T_BOUNDARIES | TPP_LINK_T_INTEGRITY | TPP_LINK_T_ORDERED | TPP_LINK_T_RELIABLE,
        .max_packet = 244, .mtu = 244, .channels = H_TABLE_CHANNELS_NEEDED, .max_message = 256, .rx_slots = 2, .tx_slots = 2, .max_calls = 4, .stream_window = 2 };
    if (h_pump_link_attach(&g_hub, &g_pump) != TPP_LINK_OK || tpp_link_hub_fill(&g_hub, &cfg) != TPP_LINK_OK) return -1;
    if (tpp_link_state_size(&cfg) > sizeof g_mem || tpp_link_init(g_mem, sizeof g_mem, &cfg, &g_link) != TPP_LINK_OK) return -2;
    if (h_pump_link_use(&g_pump, g_link, &g_codecs) != TPP_LINK_OK) return -3;
    g_wire = w;
    w->end[1] = g_link;
    return tpp_link_transport_up(g_link, 0x22u, now) == TPP_LINK_OK ? 0 : -4;
}

int host_call(int which, unsigned n, uint32_t deadline_ms, uint64_t now) {
    acme_stream_v1_PullRequest req = { n };
    int32_t rc;
    if (which == CALL_PUSH) {
        R.push_done = 0; R.push_n = 0;
        g_push.next = 1; g_push.n = n; g_push.ended = 0;
        rc = h_pump_link_push(&g_pump, push_done, push_ready, NULL, deadline_ms, &g_push.call, now);
        if (rc == TPP_LINK_OK) push_pump(now);
        return rc;
    }
    if (which == CALL_CHAT) {
        R.chat_done = 0; R.chat_n = 0;
        g_chat.next = 1; g_chat.n = n; g_chat.ended = 0;
        rc = h_pump_link_chat(&g_pump, chat_item, chat_done, chat_ready, NULL, deadline_ms, &g_chat.call, now);
        if (rc == TPP_LINK_OK) chat_pump(now);
        return rc;
    }
    R.pull_done = 0; R.pull_n = 0;
    return h_pump_link_pull(&g_pump, &req, pull_item, pull_done, NULL, deadline_ms, &g_pull_call, now);
}
int host_cancel(int which, uint64_t now) {                    /* the generated cancel function of the method */
    if (which == CALL_PUSH) return h_pump_link_cancel_push(&g_pump, g_push.call, now);
    if (which == CALL_CHAT) return h_pump_link_cancel_chat(&g_pump, g_chat.call, now);
    return h_pump_link_cancel_pull(&g_pump, g_pull_call, now);
}
int host_cancel_as(int which, int other, uint64_t now) {      /* the cancel function of method other with the call id of method which: not its call */
    uint32_t id = which == CALL_PUSH ? g_push.call : which == CALL_CHAT ? g_chat.call : g_pull_call;
    return other == CALL_PUSH ? h_pump_link_cancel_push(&g_pump, id, now) : other == CALL_CHAT ? h_pump_link_cancel_chat(&g_pump, id, now) : h_pump_link_cancel_pull(&g_pump, id, now);
}

void host_every(unsigned n) { g_every = n; }
void host_turn(uint64_t now) {
    do {                                                      /* the poll runs every g_every ms: a slow consumer */
        tpp_link_tick(g_link, now);
        (void)wire_move(g_wire, 1, now);
    } while (now % g_every == 0 && tpp_link_hub_poll(&g_hub, now) != 0);
}
int host_open(void) { return tpp_link_get_state(g_link) == TPP_LINK_STATE_OPEN; }
