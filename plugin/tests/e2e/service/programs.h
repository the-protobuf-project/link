/* The two programs of generator.md 12.11 (device and host) as functions of one process, and what the test reads of them. */
#ifndef PROGRAMS_H
#define PROGRAMS_H
#include <stdint.h>
#include "wire.h"

/** What the programs record, read by main.c. */
typedef struct results {
    int dev_open, host_open, dev_cancelled, dev_lost, host_lost;   /* events of the application's hooks, one count each */
    int dev_agreed, dev_differ;                                    /* device: the id count of the latest OPEN, and the NAMES_DIFFER events */
    int readings, last_reading;                                    /* host: topic messages */
    int configure_done, configure_status;                          /* host: the unary call to the Thermometer */
    uint64_t configure_ms, device_interval_ms;
    int uptime_done, uptime_status;                                /* host: the unary call to the Device */
    int old_n, old_values[16], replay_done, replay_status;         /* host: the reply stream */
    int max_unpolled, step_again_moved;                            /* host: items taken between two polls; units sent by the step after a poll */
    int would_block;                                               /* device: sends refused for lack of credit */
    int ended_n, ended_status, ended_hook_seen;                    /* device: the ended step, and the hook count of its event at that time */
    int replays_started, replays_failed;                           /* device: served replays, and those the device failed */
} results;
extern results R;

int device_start(wire *w, uint64_t now);
void device_turn(uint64_t now);
void device_down(uint64_t now);
int host_start(wire *w, uint64_t now);
void host_turn(uint64_t now);
int host_configure(uint64_t ms, uint64_t now);
int host_uptime(uint64_t now);
int host_replay(int count, uint64_t now);
int host_cancel(uint64_t now);
void host_poll_every(unsigned n);
int host_open(void);
int device_open(void);
#endif
