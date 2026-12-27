/* A stand-in for tpp/link_hub.h of runtime-cpp (generator.md 12.13.3), which is not written yet: only the type that the table unit
 * of the generated C code needs. The compile test (tests/compile.rs) puts this directory after the runtime snapshot on the include
 * path, so the real header wins as soon as the runtime has one; then delete this file. Not part of any product. */
#ifndef STANDIN_TPP_LINK_HUB_H
#define STANDIN_TPP_LINK_HUB_H
#include <stdint.h>
#include <tpp/link.h>

/* The numbers of one table, written by the table unit and compared by value. */
typedef struct tpp_link_table {
    uint32_t struct_size;
    uint32_t names_count, names_digest, schema_digest;
    uint32_t channels_needed, stream_window_needed;
    const uint32_t *prefix_digests;                 /* names_count + 1 entries */
    const uint8_t *codecs;                          /* the codec ids, most preferred first */
    uint32_t codecs_len;
} tpp_link_table;
#endif
