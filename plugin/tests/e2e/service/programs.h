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
    uint64_t clock;                                                /* the time of the tick that runs: every callback must be given exactly this now_ms */
    int cb_n, bad_time;                                            /* callbacks counted, and those whose now_ms was not the clock */
    int ready_n;                                                   /* device: ready steps of the replay that ran */
    int fail0_rc, fail17_rc, reply17_rc, replyneg_rc;              /* device: what a fail with status 0 or 17 and a reply with status 17 or -1 returned (all INVALID_ARGUMENT) */
    int uptime_held, late_rc;                                      /* device: a ReportUptime is held and not answered; the code of a reply to it after it ended */
    uint64_t uptime_at, replay_at;                                 /* host: the now_ms of the done callback of the latest uptime call and replay */
    uint32_t uptime_call, replay_call_id;                          /* host: the call ids that the call functions gave */
} results;
extern results R;

int device_start(wire *w, uint64_t now);
void device_turn(uint64_t now);
void device_down(uint64_t now);
int host_start(wire *w, uint64_t now);
void host_turn(uint64_t now);
int host_configure(uint64_t ms, uint64_t now);
int host_uptime(uint32_t deadline_ms, uint64_t now);       /* deadline_ms 0: the default of the method */
int host_replay(int count, uint32_t deadline_ms, uint64_t now);
int host_cancel(uint64_t now);                             /* the generated cancel of the replay */
int host_cancel_uptime(uint32_t call_id, uint64_t now);    /* the generated cancel of ReportUptime, for any call id */
int host_cancel_replay(uint32_t call_id, uint64_t now);    /* the generated cancel of ReplayReadings, for any call id */
void device_hold_uptime(int on);                           /* a ReportUptime is kept and not answered */
int32_t device_late_uptime(uint64_t now);                  /* answers the kept ReportUptime: its code */
void host_poll_every(unsigned n);
int host_open(void);
int device_open(void);

/** Counts a callback and checks the time it was given. */
static inline void seen(uint64_t now_ms) {
    R.cb_n++;
    if (now_ms != R.clock) R.bad_time++;
}
#endif
