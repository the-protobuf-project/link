/* One Thermometer service (a topic, a call and a server stream) on one side of the wire, in the C service API. Included once for each instance, after the generated
   headers, with these macros defined by the includer (and undefined here at the end):
     SVC_DEVICE  1 for the device side (publishes, serves), 0 for the host side (subscribes, calls)
     SVC_P       the C prefix of the generated service (a_thermo_link): its functions, its object, its codecs struct
     SVC_U       the same in capitals (A_THERMO_LINK): the codec macros
     MSG_P       the C prefix of its messages (acme_a_v1_)
     N           the name of this instance (a_dev): what the statics of this instance are called */
#include <string.h>
#include "msgs.h"

#define CAT_(a, b) a##b
#define CAT(a, b) CAT_(a, b)
#define SF(n) CAT(SVC_P, CAT(_, n))   /* a function or type of the generated service */
#define SU(n) CAT(SVC_U, CAT(_, n))   /* a macro of the generated service */
#define ST(n) CAT(MSG_P, n)           /* a message type or one of its codec functions */
#define SN(n) CAT(N, CAT(_, n))       /* a name of this instance */

extern uint64_t g_now;                /* the clock, in main */
static SVC_P SN(svc);
static const SF(codecs) SN(codecs) = {
    .struct_size = sizeof(SF(codecs)), .codec_id = TPP_LINK_CODEC_PROTOBUF,
    .publish_reading_request = SU(PUBLISH_READING_REQUEST_CODEC)(ST(PublishReadingRequest_enc), ST(PublishReadingRequest_dec)),
    .configure_reporting_request = SU(CONFIGURE_REPORTING_REQUEST_CODEC)(ST(ConfigureReportingRequest_enc), ST(ConfigureReportingRequest_dec)),
    .configure_reporting_response = SU(CONFIGURE_REPORTING_RESPONSE_CODEC)(ST(ConfigureReportingResponse_enc), ST(ConfigureReportingResponse_dec)),
    .replay_readings_request = SU(REPLAY_READINGS_REQUEST_CODEC)(ST(ReplayReadingsRequest_enc), ST(ReplayReadingsRequest_dec)),
    .replay_readings_response = SU(REPLAY_READINGS_RESPONSE_CODEC)(ST(ReplayReadingsResponse_enc), ST(ReplayReadingsResponse_dec)),
};
/* What the instance saw: handlers run (device) or results (host), and the items of the replay. */
#define KEEP __attribute__((unused))   /* the device side does not read the host's results and the host side not the device's */
static int SN(configured) KEEP, SN(published) KEEP, SN(readings) KEEP, SN(conf_done) KEEP, SN(conf_value) KEEP = -2, SN(replay_done) KEEP, SN(replay_status) KEEP = -99;
static int SN(items_n) KEEP, SN(items)[8] KEEP;
static int32_t SN(conf_rc) KEEP = -99, SN(replay_rc) KEEP = -99, SN(conf_issued) KEEP, SN(replay_issued) KEEP;

#if SVC_DEVICE
static struct { SF(call_ctx) cx; int32_t at, end; int active; } SN(replay);
static uint64_t SN(next_reading);
static int32_t SN(on_configure)(void *user, const SF(call_ctx) *cx, const ST(ConfigureReportingRequest) *req, uint64_t now_ms) {
    ST(ConfigureReportingResponse) rep = { req->v + 1 };
    (void)user;
    if (SF(reply_configure_reporting)(cx, 0, &rep, now_ms) != TPP_LINK_OK) return TPP_LINK_E_BUSY;
    SN(configured)++;
    return TPP_LINK_OK;
}
/* The items of the replay as far as the credit goes, then its end: from the start step and from the ready step, which comes after a send that was refused. */
static void SN(pump)(uint64_t now_ms) {
    int32_t rc = TPP_LINK_OK;
    while (SN(replay).at < SN(replay).end) {
        ST(ReplayReadingsResponse) item = { SN(replay).at };
        rc = SF(send_replay_readings)(&SN(replay).cx, &item, now_ms);
        if (rc != TPP_LINK_OK) break;
        SN(replay).at++;
    }
    if (rc == TPP_LINK_OK) rc = SF(finish_replay_readings)(&SN(replay).cx, now_ms);
    if (rc != TPP_LINK_E_WOULD_BLOCK) SN(replay).active = 0;
}
static int32_t SN(on_start)(void *user, const SF(call_ctx) *cx, const ST(ReplayReadingsRequest) *req, uint64_t now_ms) {
    (void)user;
    if (SN(replay).active) return TPP_LINK_E_BUSY;
    SN(replay).cx = *cx;
    SN(replay).at = 0;
    SN(replay).end = req->v;
    SN(replay).active = 1;
    SN(pump)(now_ms);
    return TPP_LINK_OK;
}
static void SN(on_ready)(void *user, const SF(call_ctx) *cx, uint64_t now_ms) { (void)user; (void)cx; if (SN(replay).active) SN(pump)(now_ms); }
static void SN(on_failed)(void *user, const SF(call_ctx) *cx, int32_t status, uint64_t now_ms) { (void)user; (void)cx; (void)status; (void)now_ms; SN(replay).active = 0; }
static void SN(on_ended)(void *user, const SF(call_ctx) *cx, int32_t status, uint64_t now_ms) { (void)user; (void)cx; (void)status; (void)now_ms; SN(replay).active = 0; }
static const SF(replay_readings_steps) SN(steps) = { .start = SN(on_start), .failed = SN(on_failed), .ended = SN(on_ended), .ready = SN(on_ready) };

/* After side_link: takes the service on the link and serves the call and the stream; 0 when it worked. */
static int SN(use)(tpp_link *link) {
    if (SF(use)(&SN(svc), link, &SN(codecs)) != TPP_LINK_OK) return -1;
    if (SF(serve_configure_reporting)(&SN(svc), SN(on_configure), NULL) != TPP_LINK_OK) return -2;
    return SF(serve_replay_readings)(&SN(svc), &SN(steps), NULL) == TPP_LINK_OK ? 0 : -3;
}
/* One turn at now: a reading every 10 ms. The replay needs no turn: its steps send it. */
static void SN(turn)(uint64_t now) {
    if (now >= SN(next_reading)) {
        ST(PublishReadingRequest) pr = { (int32_t)(now % 100u) + 1 };
        if (SF(publish_reading)(&SN(svc), &pr, now) == TPP_LINK_OK) SN(published)++;
        SN(next_reading) = now + 10u;
    }
}
#else
static uint32_t SN(call_id);
static int32_t SN(on_reading)(void *user, const ST(PublishReadingRequest) *m, uint64_t now_ms) { (void)user; (void)m; (void)now_ms; SN(readings)++; return TPP_LINK_OK; }
static void SN(on_conf)(void *user, int32_t status, const ST(ConfigureReportingResponse) *rep, uint64_t now_ms) {
    (void)user; (void)now_ms;
    SN(conf_value) = rep != NULL ? rep->v : -1;
    SN(conf_done) = 1 + (status != 0);
}
static int32_t SN(on_item)(void *user, uint32_t call_id, const ST(ReplayReadingsResponse) *item, uint64_t now_ms) {
    (void)user; (void)call_id; (void)now_ms;
    if (SN(items_n) < 8) SN(items)[SN(items_n)++] = item->v;
    return TPP_LINK_OK;
}
static void SN(on_done)(void *user, int32_t status, uint64_t now_ms) { (void)user; (void)now_ms; SN(replay_status) = status; SN(replay_done) = 1; }

/* After side_link: takes the service on the link and subscribes to the topic; 0 when it worked. */
static int SN(use)(tpp_link *link) {
    if (SF(use)(&SN(svc), link, &SN(codecs)) != TPP_LINK_OK) return -1;
    return SF(on_publish_reading)(&SN(svc), SN(on_reading), NULL) == TPP_LINK_OK ? 0 : -2;
}
/* One turn at now, with the session open: each call that is not issued yet, until it is issued or refused for good. */
static void SN(turn)(uint64_t now) {
    if (!SN(conf_issued)) {
        ST(ConfigureReportingRequest) cr = { 7 };
        SN(conf_rc) = SF(configure_reporting)(&SN(svc), &cr, SN(on_conf), NULL, 0u, NULL, now);
        SN(conf_issued) = SN(conf_rc) != TPP_LINK_E_WOULD_BLOCK;
        if (SN(conf_rc) != TPP_LINK_OK && SN(conf_issued)) SN(conf_done) = 2;
    }
    if (!SN(replay_issued)) {
        ST(ReplayReadingsRequest) rr = { 3 };
        SN(replay_rc) = SF(replay_readings)(&SN(svc), &rr, SN(on_item), SN(on_done), NULL, 0u, &SN(call_id), now);
        SN(replay_issued) = SN(replay_rc) != TPP_LINK_E_WOULD_BLOCK;
        if (SN(replay_rc) != TPP_LINK_OK && SN(replay_issued)) SN(replay_done) = 2;
    }
}
#endif
#undef CAT_
#undef CAT
#undef SF
#undef SU
#undef ST
#undef SN
#undef KEEP
#undef SVC_DEVICE
#undef SVC_P
#undef SVC_U
#undef MSG_P
#undef N
