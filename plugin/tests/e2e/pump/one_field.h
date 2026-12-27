/* The protobuf codec of a message that is one uint32 in field 1 (the messages of the Pump and the Relay tests): the interface is tpp_link_codec of
   generator.md 13.1, and the largest encoding is 6 bytes. */
#ifndef ONE_FIELD_H
#define ONE_FIELD_H
#include <stdint.h>
#include <tpp/link.h>

/* The message is a struct that starts with its one uint32; zero is not written (proto3). */
static inline int32_t one_enc(const void *msg, uint8_t *out, uint32_t cap, uint32_t *len) {
    uint32_t v = *(const uint32_t *)msg, n = 0;
    if (v != 0) {
        if (cap < 6) return TPP_LINK_E_BUFFER_TOO_SMALL;
        out[n++] = 0x08;
        do { out[n++] = (uint8_t)(v | (v >= 0x80 ? 0x80 : 0)); v >>= 7; } while (v != 0);
    }
    *len = n;
    return TPP_LINK_OK;
}
static inline int32_t one_dec(const uint8_t *in, uint32_t len, void *msg) {
    uint32_t v = 0, n = 0, s = 0;
    *(uint32_t *)msg = 0;
    if (len == 0) return TPP_LINK_OK;
    if (in[n++] != 0x08) return TPP_LINK_E_INVALID_ARGUMENT;
    for (;;) {
        if (n >= len || s > 28) return TPP_LINK_E_INVALID_ARGUMENT;
        v |= (uint32_t)(in[n] & 0x7f) << s;
        if (!(in[n++] & 0x80)) break;
        s += 7;
    }
    *(uint32_t *)msg = v;
    return n == len ? TPP_LINK_OK : TPP_LINK_E_INVALID_ARGUMENT;
}
#endif
