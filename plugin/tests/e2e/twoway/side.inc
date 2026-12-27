/* One side of the Relay service over the memory wire, included by device.c and host.c after the generated headers, with these macros defined (and undefined at the end):
     SIDE      device or host: the prefix of the functions of programs.h        SVC_P / SVC_U   the C prefix of the generated service, and in capitals
     MY1, MY2  the methods this side serves (ask_device, ask_device_late)        PEER1, PEER2    the methods of the other side that it calls (ask_host, ask_host_late)
     PEER1_ID, PEER2_ID  the id macros of PEER1 and PEER2                        CHANNELS  the channels of its table
     END       the wire end (0 or 1)                                            NONCE     the id of the transport */
#include <string.h>
#include "programs.h"

#define CAT_(a, b) a##b
#define CAT(a, b) CAT_(a, b)
#define SF(n) CAT(SVC_P, CAT(_, n))
#define SN(n) CAT(SIDE, CAT(_, n))
#define SU(n) CAT(SVC_U, CAT(_, n))

stats CAT(SIDE, _stats);
#define ST CAT(SIDE, _stats)
static uint64_t g_mem[8192];
static tpp_link *g_link;
static wire *g_wire;
static tpp_link_hub g_hub;
static SVC_P g_svc;
static uint64_t g_now;
static unsigned g_every = 1;
static SF(call_ctx) g_cx[2];
static const SF(codecs) g_codecs = {
    .struct_size = sizeof(SF(codecs)), .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .probe = SU(PROBE_CODEC)(one_enc, one_dec), .answer = SU(ANSWER_CODEC)(one_enc, one_dec),
};

static int32_t reply_to(int k, const SF(call_ctx) *cx, uint64_t now) {
    acme_twoway_v1_Answer a = { 7u };
    return k == 0 ? SF(CAT(reply_, MY1))(cx, 0, &a, now) : SF(CAT(reply_, MY2))(cx, 0, &a, now);
}
static int32_t handle(int k, const SF(call_ctx) *cx, uint64_t now_ms) {
    int32_t rc;
    g_cx[k] = *cx;                                            /* a handler may copy the context (7.2) */
    ST.handled[k]++;
    if (now_ms != g_now) ST.bad_time++;                       /* the time of the receive that delivered the request: the turn */
    rc = ST.reply_rc[k] = reply_to(k, cx, now_ms);            /* WOULD_BLOCK: no free slot to keep the reply in */
    if (rc == TPP_LINK_E_WOULD_BLOCK) ST.would_block++;
    return rc == TPP_LINK_OK ? TPP_LINK_OK : TPP_LINK_E_BUSY;
}
static int32_t on_first(void *user, const SF(call_ctx) *cx, const acme_twoway_v1_Probe *req, uint64_t now_ms) { (void)user; (void)req; return handle(0, cx, now_ms); }
static int32_t on_second(void *user, const SF(call_ctx) *cx, const acme_twoway_v1_Probe *req, uint64_t now_ms) { (void)user; (void)req; return handle(1, cx, now_ms); }
static void on_done(void *user, int32_t status, const acme_twoway_v1_Answer *rep, uint64_t now_ms) {
    int k = (int)(intptr_t)user;
    if (now_ms != g_now) ST.bad_time++;
    ST.status[k] = status;
    ST.value[k] = rep != NULL ? rep->value : 0u;              /* rep is NULL unless status is 0 */
    ST.done[k] = 1;
}

int SN(start)(wire *w, uint64_t now) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config), .transport_flags = TPP_LINK_T_BOUNDARIES | TPP_LINK_T_INTEGRITY | TPP_LINK_T_ORDERED | TPP_LINK_T_RELIABLE,
        .max_packet = 244, .mtu = 244, .channels = CHANNELS, .max_message = 256, .rx_slots = 2, .tx_slots = 2, .max_calls = 6 };
    if (SF(attach)(&g_hub, &g_svc) != TPP_LINK_OK || tpp_link_hub_fill(&g_hub, &cfg) != TPP_LINK_OK) return -1;
    if (tpp_link_state_size(&cfg) > sizeof g_mem || tpp_link_init(g_mem, sizeof g_mem, &cfg, &g_link) != TPP_LINK_OK) return -2;
    if (SF(use)(&g_svc, g_link, &g_codecs) != TPP_LINK_OK) return -3;
    if (SF(CAT(serve_, MY1))(&g_svc, on_first, NULL) != TPP_LINK_OK || SF(CAT(serve_, MY2))(&g_svc, on_second, NULL) != TPP_LINK_OK) return -4;
    g_wire = w;
    w->end[END] = g_link;
    return tpp_link_transport_up(g_link, NONCE, now) == TPP_LINK_OK ? 0 : -5;
}
int SN(call)(int k, uint64_t now) {
    acme_twoway_v1_Probe p = { 1u };
    ST.done[k] = 0;
    return k == 0 ? SF(PEER1)(&g_svc, &p, on_done, (void *)(intptr_t)k, 0u, &ST.call_id[k], now) : SF(PEER2)(&g_svc, &p, on_done, (void *)(intptr_t)k, 0u, &ST.call_id[k], now);
}
int SN(cancel)(int k, uint64_t now) {                         /* the generated cancel of the method PEERk, with the call id that the call gave */
    return k == 0 ? SF(CAT(cancel_, PEER1))(&g_svc, ST.call_id[k], now) : SF(CAT(cancel_, PEER2))(&g_svc, ST.call_id[k], now);
}
int32_t SN(late_reply)(int k, uint64_t now) { return reply_to(k, &g_cx[k], now); }
int SN(kept)(void) {
    int n = 0;
    uint32_t i;
    for (i = 0; i < SU(SLOTS); i++) n += g_svc.slots[i].used && g_svc.slots[i].side == TPP_LINK_SIDE_CALLEE && g_svc.slots[i].kept != 0;
    return n;
}
void SN(every)(unsigned n) { g_every = n; }
void SN(down)(uint64_t now) { (void)tpp_link_transport_down(g_link, now); }
int SN(open)(void) { return tpp_link_get_state(g_link) == TPP_LINK_STATE_OPEN; }
void SN(send)(uint64_t now) {                              /* the first half of a turn: the link sends what is due, nothing is delivered yet */
    g_now = now;
    tpp_link_tick(g_link, now);
}
void SN(deliver)(uint64_t now) {                           /* the second half: what the link has ready goes to the other end, then the poll (every g_every ms) and a step again */
    do {
        (void)wire_move(g_wire, END, now);
    } while (now % g_every == 0 && tpp_link_hub_poll(&g_hub, now) != 0 && (tpp_link_tick(g_link, now), 1));
}
