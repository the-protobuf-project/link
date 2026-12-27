/* The messages of the Relay service (acme.twoway.v1): Probe and Answer are one uint32 in field 1, so the one_enc and one_dec of one_field.h serve both. */
#ifndef ACME_TWOWAY_V1_TWOWAY_PB_H
#define ACME_TWOWAY_V1_TWOWAY_PB_H
#include <stdint.h>
#include "one_field.h"

typedef struct acme_twoway_v1_Probe { uint32_t value; } acme_twoway_v1_Probe;
typedef struct acme_twoway_v1_Answer { uint32_t value; } acme_twoway_v1_Answer;

#endif
