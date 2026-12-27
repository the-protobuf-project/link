/* The device and the host program of the Pump service over the memory wire, in one process; main.c drives both. What each side saw goes in R. */
#ifndef PUMP_PROGRAMS_H
#define PUMP_PROGRAMS_H
#include <stdint.h>
#include "wire.h"

enum { MODE_NORMAL = 0, MODE_FAIL = 1, MODE_SILENT = 2, MODE_DRAIN = 3 };   /* what the device does: serve, fail the call at the third item, send nothing, answer in the END step */
enum { CALL_PUSH = 1, CALL_CHAT = 2, CALL_PULL = 3 };

typedef struct results {
    int dev_mode;                                  /* set by main before a call */
    unsigned push_items[64], push_n, chat_items[64], chat_n, pull_items[64], pull_n;      /* the items the host got back, in order */
    unsigned dev_push[64], dev_push_n, dev_chat[64], dev_chat_n;                           /* the items the device got, in order */
    int push_done, push_status, chat_done, chat_status, pull_done, pull_status;
    unsigned push_count, ended_n, ended_status, end_calls, end_busy, dev_would_block, host_would_block, max_unpolled;
} results;
extern results R;

int device_start(wire *w, uint64_t now);
void device_turn(uint64_t now);
void device_every(unsigned n);                     /* the device polls its services every n ms: a slow consumer */
int host_start(wire *w, uint64_t now);
void host_turn(uint64_t now);
void host_every(unsigned n);
int host_call(int which, unsigned n, uint64_t now);   /* Push or Chat with n items then END; Pull of n items */
int host_cancel(int which, uint64_t now);
int device_open(void);
int host_open(void);
#endif
