/* The host side of the Relay service (role=host, prefix h_relay_link, table htab): serves AskHost and AskHostLate, calls AskDevice and AskDeviceLate. See side.inc. */
#include "htab.table.h"
#include "acme/twoway/v1/twoway.service.h"

#define SIDE host
#define SVC_P h_relay_link
#define SVC_U H_RELAY_LINK
#define MY1 ask_host
#define MY2 ask_host_late
#define PEER1 ask_device
#define PEER2 ask_device_late
#define PEER1_ID H_RELAY_LINK_ID_ASK_DEVICE
#define PEER2_ID H_RELAY_LINK_ID_ASK_DEVICE_LATE
#define CHANNELS H_TABLE_CHANNELS_NEEDED
#define END 1
#define NONCE 0x22u
#include "side.inc"
