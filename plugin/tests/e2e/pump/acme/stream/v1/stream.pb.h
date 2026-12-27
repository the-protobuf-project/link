/* The messages of the Pump service (acme.stream.v1) and their protobuf codecs, by hand: Item, Done and PullRequest are one uint32 in field 1, so the
   one_enc and one_dec of one_field.h serve all three. */
#ifndef ACME_STREAM_V1_STREAM_PB_H
#define ACME_STREAM_V1_STREAM_PB_H
#include <stdint.h>
#include "one_field.h"

typedef struct acme_stream_v1_Item { uint32_t value; } acme_stream_v1_Item;
typedef struct acme_stream_v1_Done { uint32_t count; } acme_stream_v1_Done;
typedef struct acme_stream_v1_PullRequest { uint32_t count; } acme_stream_v1_PullRequest;

#endif
