/* The two sides of the Relay service over the memory wire in one process: both serve two methods and call the two of the other side, so that they can call in one turn.
   Each side has the same functions with its name in front (device_start, host_start, ...); main.c drives both. */
#ifndef RELAY_PROGRAMS_H
#define RELAY_PROGRAMS_H
#include <stdint.h>
#include "wire.h"

/** What one side saw: for each of its two served methods, the handler runs and the code of the latest reply; for each of the two calls it made, the result. */
typedef struct stats {
    int handled[2], would_block;               /* handler runs; replies that came back WOULD_BLOCK (the handler then answers BUSY) */
    int32_t reply_rc[2];                       /* the code of the latest reply of each served method */
    int done[2], status[2];                    /* the calls made: finished, and the status */
    uint32_t value[2];                         /* the reply payload of each call */
    uint32_t call_id[2];                       /* the call ids that the call functions gave */
    int bad_time;                              /* callbacks that were not given the time of the turn */
} stats;
extern stats device_stats, host_stats;

#define DECLARE(side)                                          \
    int side##_start(wire *w, uint64_t now);                   \
    void side##_send(uint64_t now);                            /* half a turn: the link sends what is due */ \
    void side##_deliver(uint64_t now);                         /* the other half: what it has ready goes to the other end, then the poll */ \
    void side##_every(unsigned n);                             /* polls every n ms: a large n keeps a kept reply kept */ \
    int side##_call(int k, uint64_t now);                      /* calls the method k (0 or 1) of the other side */ \
    int side##_cancel(int k, uint64_t now);                    \
    int32_t side##_late_reply(int k, uint64_t now);            /* replies again with the saved context of the served method k */ \
    int side##_kept(void);                                     /* replies that the service keeps now */ \
    void side##_down(uint64_t now);                            \
    int side##_open(void);
DECLARE(device)
DECLARE(host)
#endif
