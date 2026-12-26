/* STAND-IN for the nanopb output of thermo.proto. nanopb is not installed and is not downloaded; this header is
   hand-written for the end-to-end test: the message structs and the size macros a nanopb header would give.
   The C++ side sees the same structs in the proto namespace. Not generated, not part of the plugin. */
#ifndef ACME_THERMO_V1_THERMO_PB_H
#define ACME_THERMO_V1_THERMO_PB_H
#include <stdint.h>

typedef struct acme_thermo_v1_Reading {
    int32_t centi_c;
    uint32_t uptime_s;
} acme_thermo_v1_Reading;
typedef struct acme_thermo_v1_SetIntervalRequest {
    uint32_t ms;
} acme_thermo_v1_SetIntervalRequest;
typedef struct acme_thermo_v1_SetIntervalResponse {
    uint32_t ms;
} acme_thermo_v1_SetIntervalResponse;

#define acme_thermo_v1_Reading_size 12
#define acme_thermo_v1_SetIntervalRequest_size 6
#define acme_thermo_v1_SetIntervalResponse_size 6

#ifdef __cplusplus
namespace acme::thermo::v1 {
using Reading = ::acme_thermo_v1_Reading;
using SetIntervalRequest = ::acme_thermo_v1_SetIntervalRequest;
using SetIntervalResponse = ::acme_thermo_v1_SetIntervalResponse;
}  // namespace acme::thermo::v1
#endif
#endif
