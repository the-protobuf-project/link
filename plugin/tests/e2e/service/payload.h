/* payload.h: the messages of the starter and the Device and their protobuf codecs, by hand, as generator.md 12.11 shows them. The interface is
   tpp_link_codec of 13.1; no nanopb. The package of the Device is acme.thermo.v1 in tests/cases/two_services_one_package. */
#ifndef PAYLOAD_H
#define PAYLOAD_H
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <tpp/link.h>

typedef struct google_protobuf_Duration { int64_t seconds; int32_t nanos; } google_protobuf_Duration;
typedef struct acme_thermo_v1_Reading { int32_t centi_celsius; google_protobuf_Duration uptime; } acme_thermo_v1_Reading;
typedef struct acme_thermo_v1_PublishReadingRequest { acme_thermo_v1_Reading reading; } acme_thermo_v1_PublishReadingRequest;
typedef struct acme_thermo_v1_ConfigureReportingRequest { google_protobuf_Duration interval; } acme_thermo_v1_ConfigureReportingRequest;
typedef struct acme_thermo_v1_ConfigureReportingResponse { google_protobuf_Duration interval; } acme_thermo_v1_ConfigureReportingResponse;
typedef struct acme_thermo_v1_ReplayReadingsRequest { int32_t count; } acme_thermo_v1_ReplayReadingsRequest;
typedef struct acme_thermo_v1_ReplayReadingsResponse { acme_thermo_v1_Reading reading; } acme_thermo_v1_ReplayReadingsResponse;
typedef struct acme_thermo_v1_ReportUptimeRequest { char dummy_field; } acme_thermo_v1_ReportUptimeRequest;
typedef struct acme_thermo_v1_ReportUptimeResponse { google_protobuf_Duration uptime; } acme_thermo_v1_ReportUptimeResponse;

static inline uint64_t millis(const google_protobuf_Duration *d) { return (uint64_t)d->seconds * 1000u + (uint64_t)d->nanos / 1000000u; }
static inline google_protobuf_Duration from_ms(uint64_t ms) { google_protobuf_Duration d = { (int64_t)(ms / 1000u), (int32_t)(ms % 1000u * 1000000u) }; return d; }

/* A message is a table of fields: number, kind (int32 or int64, sint32, nested message), size and offset in the struct. A nested message is at most 127 bytes. */
enum { PB_INT = 1, PB_SINT, PB_MSG };
typedef struct pb_desc pb_desc;
typedef struct pb_field { uint8_t num, kind, size; uint16_t off; const pb_desc *sub; } pb_field;
struct pb_desc { uint8_t n; const pb_field *f; };

static inline int32_t pb_enc(const pb_desc *d, const void *msg, uint8_t *o, uint32_t cap, uint32_t *len) {
    uint32_t n = 0;
    for (uint8_t i = 0; i < d->n; i++) {
        const pb_field *f = &d->f[i];
        const uint8_t *p = (const uint8_t *)msg + f->off;
        if (f->kind == PB_MSG) {
            uint32_t sub = 0;
            if (n + 2 > cap) return TPP_LINK_E_BUFFER_TOO_SMALL;
            o[n] = (uint8_t)(f->num << 3 | 2);
            if (pb_enc(f->sub, p, o + n + 2, cap - n - 2, &sub) != TPP_LINK_OK) return TPP_LINK_E_BUFFER_TOO_SMALL;
            o[n + 1] = (uint8_t)sub;
            n += 2 + sub;
        } else {
            uint64_t v;
            if (f->size == 8) { int64_t x; memcpy(&x, p, 8); v = (uint64_t)x; }
            else { int32_t x; memcpy(&x, p, 4); v = f->kind == PB_SINT ? ((uint32_t)x << 1 ^ (uint32_t)(x >> 31)) : (uint64_t)(int64_t)x; }
            if (n + 1 > cap) return TPP_LINK_E_BUFFER_TOO_SMALL;
            o[n++] = (uint8_t)(f->num << 3);
            do { if (n >= cap) return TPP_LINK_E_BUFFER_TOO_SMALL; o[n++] = (uint8_t)(v | (v >= 0x80 ? 0x80 : 0)); v >>= 7; } while (v != 0);
        }
    }
    *len = n;
    return TPP_LINK_OK;
}
static inline int32_t pb_dec(const pb_desc *d, const uint8_t *in, uint32_t len, void *msg) {
    uint32_t n = 0;
    while (n < len) {
        uint64_t k = 0, v = 0;
        for (int s = 0, more = 1; more; s += 7) { if (n >= len || s > 63) return TPP_LINK_E_INVALID_ARGUMENT; more = in[n] & 0x80; k |= (uint64_t)(in[n++] & 0x7f) << s; }
        const pb_field *f = NULL;
        for (uint8_t i = 0; i < d->n; i++) if (d->f[i].num == (k >> 3) && (d->f[i].kind == PB_MSG) == ((k & 7) == 2)) f = &d->f[i];
        for (int s = 0, more = 1; more && (k & 7) != 5 && (k & 7) != 1; s += 7) { if (n >= len || s > 63) return TPP_LINK_E_INVALID_ARGUMENT; more = in[n] & 0x80; v |= (uint64_t)(in[n++] & 0x7f) << s; }
        if ((k & 7) > 2) return TPP_LINK_E_INVALID_ARGUMENT;      /* fixed-size fields are not in this example */
        if (f == NULL) { if ((k & 7) == 2) { if (v > len - n) return TPP_LINK_E_INVALID_ARGUMENT; n += (uint32_t)v; } continue; }
        uint8_t *p = (uint8_t *)msg + f->off;
        if (f->kind == PB_MSG) {
            if (v > len - n || pb_dec(f->sub, in + n, (uint32_t)v, p) != TPP_LINK_OK) return TPP_LINK_E_INVALID_ARGUMENT;
            n += (uint32_t)v;
        } else if (f->size == 8) { int64_t x = (int64_t)v; memcpy(p, &x, 8); }
        else { int32_t x = f->kind == PB_SINT ? (int32_t)(v >> 1) ^ -(int32_t)(v & 1) : (int32_t)v; memcpy(p, &x, 4); }
    }
    return TPP_LINK_OK;
}
#define PB_FIELD(T, num, kind, size, name, sub) { num, kind, size, (uint16_t)offsetof(T, name), sub }
static const pb_field pb_duration_f[] = { PB_FIELD(google_protobuf_Duration, 1, PB_INT, 8, seconds, NULL), PB_FIELD(google_protobuf_Duration, 2, PB_INT, 4, nanos, NULL) };
static const pb_desc pb_duration = { 2, pb_duration_f };
static const pb_field pb_reading_f[] = { PB_FIELD(acme_thermo_v1_Reading, 1, PB_SINT, 4, centi_celsius, NULL), PB_FIELD(acme_thermo_v1_Reading, 2, PB_MSG, 0, uptime, &pb_duration) };
static const pb_desc pb_reading = { 2, pb_reading_f };
/* One descriptor, one encode and one decode function for each message that a codec struct names. */
#define PB_ONE(T, num, kind, size, name, sub) \
    static const pb_field T##_f[] = { PB_FIELD(T, num, kind, size, name, sub) }; static const pb_desc T##_d = { 1, T##_f }; \
    static inline int32_t T##_enc(const void *m, uint8_t *o, uint32_t cap, uint32_t *len) { return pb_enc(&T##_d, m, o, cap, len); } \
    static inline int32_t T##_dec(const uint8_t *in, uint32_t len, void *m) { return pb_dec(&T##_d, in, len, m); }
PB_ONE(acme_thermo_v1_PublishReadingRequest, 1, PB_MSG, 0, reading, &pb_reading)
PB_ONE(acme_thermo_v1_ConfigureReportingRequest, 1, PB_MSG, 0, interval, &pb_duration)
PB_ONE(acme_thermo_v1_ConfigureReportingResponse, 1, PB_MSG, 0, interval, &pb_duration)
PB_ONE(acme_thermo_v1_ReplayReadingsRequest, 1, PB_INT, 4, count, NULL)
PB_ONE(acme_thermo_v1_ReplayReadingsResponse, 1, PB_MSG, 0, reading, &pb_reading)
PB_ONE(acme_thermo_v1_ReportUptimeResponse, 1, PB_MSG, 0, uptime, &pb_duration)
static inline int32_t acme_thermo_v1_ReportUptimeRequest_enc(const void *m, uint8_t *o, uint32_t cap, uint32_t *len) { (void)m; (void)o; (void)cap; *len = 0; return TPP_LINK_OK; }
static inline int32_t acme_thermo_v1_ReportUptimeRequest_dec(const uint8_t *in, uint32_t len, void *m) { static const pb_desc none = { 0, NULL }; return pb_dec(&none, in, len, m); }
#endif
