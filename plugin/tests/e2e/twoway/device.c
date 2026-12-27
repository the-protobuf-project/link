/* The device side of the Relay service (role=device): serves AskDevice and AskDeviceLate, calls AskHost and AskHostLate. See side.inc. */
#include "link.table.h"
#include "acme/twoway/v1/twoway.service.h"

#define SIDE device
#define SVC_P relay_link
#define SVC_U RELAY_LINK
#define MY1 ask_device
#define MY2 ask_device_late
#define PEER1 ask_host
#define PEER2 ask_host_late
#define PEER1_ID RELAY_LINK_ID_ASK_HOST
#define PEER2_ID RELAY_LINK_ID_ASK_HOST_LATE
#define CHANNELS LINK_TABLE_CHANNELS_NEEDED
#define END 0
#define NONCE 0x11u
#include "side.inc"
