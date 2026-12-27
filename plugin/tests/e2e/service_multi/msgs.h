/* The messages of the cases two_services_one_package, two_services_two_packages and starter for the C tests of several services, by hand: every message is one
   int32 field v (field 1, a varint), all that these programs need. The service headers include the pb.h files of this folder, which include this one. */
#ifndef MSGS_H
#define MSGS_H
#include <stdint.h>
#include <tpp/link.h>

/* The codec of one varint field: the empty message when v is 0, else the tag 0x08 and the varint of v (small values only). */
static inline int32_t v_enc(int32_t v, uint8_t *o, uint32_t cap, uint32_t *len) {
    uint32_t n = 0, x = (uint32_t)v;
    if (v != 0) {
        if (cap < 1u) return TPP_LINK_E_BUFFER_TOO_SMALL;
        o[n++] = 0x08;
        do {
            if (n >= cap) return TPP_LINK_E_BUFFER_TOO_SMALL;
            o[n++] = (uint8_t)(x >= 0x80u ? (x | 0x80u) & 0xffu : x);
            x >>= 7;
        } while (x != 0);
    }
    *len = n;
    return TPP_LINK_OK;
}
static inline int32_t v_dec(const uint8_t *in, uint32_t len, int32_t *v) {
    uint32_t x = 0, i, shift = 0;
    *v = 0;
    if (len == 0u) return TPP_LINK_OK;
    if (in[0] != 0x08) return TPP_LINK_E_INVALID_ARGUMENT;
    for (i = 1; i < len && shift < 32u; i++, shift += 7) {
        x |= (uint32_t)(in[i] & 0x7f) << shift;
        if ((in[i] & 0x80) == 0) {
            *v = (int32_t)x;
            return TPP_LINK_OK;
        }
    }
    return TPP_LINK_E_INVALID_ARGUMENT;
}

/* One message type P##Name with its encode and decode functions, as the CODEC macros of the service headers take them. */
#define MSG(P, Name) \
    typedef struct P##Name { int32_t v; } P##Name; \
    static inline int32_t P##Name##_enc(const void *m, uint8_t *o, uint32_t cap, uint32_t *len) { return v_enc(((const P##Name *)m)->v, o, cap, len); } \
    static inline int32_t P##Name##_dec(const uint8_t *in, uint32_t len, void *m) { return v_dec(in, len, &((P##Name *)m)->v); }
/* The five messages of a Thermometer in the package whose C names start with P. */
#define THERMO_MSGS(P) MSG(P, PublishReadingRequest) MSG(P, ConfigureReportingRequest) MSG(P, ConfigureReportingResponse) \
    MSG(P, ReplayReadingsRequest) MSG(P, ReplayReadingsResponse)
THERMO_MSGS(acme_thermo_v1_)
THERMO_MSGS(acme_a_v1_)
THERMO_MSGS(acme_b_v1_)
#endif
