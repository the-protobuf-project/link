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
    unsigned dev_ready, host_ready;                /* ready steps of the device's reply streams, and ready callbacks of the host's request streams, that ran */
    uint64_t clock, pull_at;                       /* the time of the tick that runs: every callback must get it; the now_ms of the done callback of the latest Pull */
    int cb_n, bad_time;                            /* callbacks counted, and those whose now_ms was not the clock */
} results;
extern results R;
/** Counts a callback and checks the time it was given. */
static inline void seen(uint64_t now_ms) {
    R.cb_n++;
    if (now_ms != R.clock) R.bad_time++;
}

int device_start(wire *w, uint64_t now);
void device_turn(uint64_t now);
void device_every(unsigned n);                     /* the device polls its services every n ms: a slow consumer */
int host_start(wire *w, uint64_t now);
void host_turn(uint64_t now);
void host_every(unsigned n);
int host_call(int which, unsigned n, uint32_t deadline_ms, uint64_t now);   /* Push or Chat with n items then END; Pull of n items; deadline_ms 0 is the default of the method */
int host_cancel(int which, uint64_t now);          /* the generated cancel function of the method */
int host_cancel_as(int which, int other, uint64_t now);   /* the cancel function of method other, given the call id of method which */
int device_open(void);
int host_open(void);
#endif
