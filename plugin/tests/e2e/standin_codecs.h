/* STAND-IN for nanopb's pb_encode and pb_decode: hand-written protobuf codecs of the three thermometer messages,
   in the shape of tpp_link_codec. Include after the generated header. Not generated. */
#ifndef STANDIN_CODECS_H
#define STANDIN_CODECS_H
#include <stdint.h>
#include <string.h>
#include "acme/thermo/v1/thermo.pb.h"

static inline uint32_t standin_put(uint8_t *p, uint32_t v) {
    uint32_t n = 0;
    while (v >= 0x80u) p[n++] = (uint8_t)((v & 0x7Fu) | 0x80u), v >>= 7;
    p[n++] = (uint8_t)v;
    return n;
}
static inline int standin_get(const uint8_t *in, uint32_t len, uint32_t *i, uint32_t *v) {
    unsigned shift;
    *v = 0;
    for (shift = 0; shift < 35 && *i < len; shift += 7) {
        uint32_t b = in[(*i)++];
        *v |= (b & 0x7Fu) << shift;
        if ((b & 0x80u) == 0) return 1;
    }
    return 0;
}
/* Writes field 1 (and field 2 when has2) as varints; fails when cap is too small. */
static inline int32_t standin_encode(uint32_t f1, uint32_t f2, int has2, uint8_t *out, uint32_t cap, uint32_t *len) {
    uint8_t t[12];
    uint32_t n = 0;
    t[n++] = 0x08;
    n += standin_put(t + n, f1);
    if (has2) {
        t[n++] = 0x10;
        n += standin_put(t + n, f2);
    }
    if (n > cap) return TPP_LINK_E_BUFFER_TOO_SMALL;
    memcpy(out, t, n);
    *len = n;
    return TPP_LINK_OK;
}
static inline int standin_decode(const uint8_t *in, uint32_t len, uint32_t *f1, uint32_t *f2, int has2) {
    uint32_t i = 0;
    if (len < 2 || in[i++] != 0x08 || !standin_get(in, len, &i, f1)) return 0;
    if (!has2) return i == len;
    return i < len && in[i++] == 0x10 && standin_get(in, len, &i, f2) && i == len;
}
static inline int32_t standin_reading_encode(const void *m, uint8_t *out, uint32_t cap, uint32_t *len) {
    const acme_thermo_v1_Reading *r = (const acme_thermo_v1_Reading *)m;
    uint32_t zz = ((uint32_t)r->centi_c << 1) ^ (uint32_t)(r->centi_c >> 31);
    return standin_encode(zz, r->uptime_s, 1, out, cap, len);
}
static inline int32_t standin_reading_decode(const uint8_t *in, uint32_t len, void *m) {
    acme_thermo_v1_Reading *r = (acme_thermo_v1_Reading *)m;
    uint32_t zz = 0, up = 0;
    if (!standin_decode(in, len, &zz, &up, 1)) return TPP_LINK_E_INVALID_ARGUMENT;
    r->centi_c = (int32_t)(zz >> 1) ^ -(int32_t)(zz & 1u);
    r->uptime_s = up;
    return TPP_LINK_OK;
}
static inline int32_t standin_ms_encode(const void *m, uint8_t *out, uint32_t cap, uint32_t *len) {
    return standin_encode(*(const uint32_t *)m, 0, 0, out, cap, len);
}
static inline int32_t standin_ms_decode(const uint8_t *in, uint32_t len, void *m) {
    uint32_t ms = 0, unused = 0;
    if (!standin_decode(in, len, &ms, &unused, 0)) return TPP_LINK_E_INVALID_ARGUMENT;
    *(uint32_t *)m = ms;
    return TPP_LINK_OK;
}
#endif
