/* End to end of the generated C service of the Pump service (case stream_service): the client stream Push, the server stream Pull and the bidi stream Chat, called by the host
   and served by the device over the memory wire in one process. Items both ways in order, credit with a slow consumer on each side, the final reply, a failure from
   each side, the END step that is BUSY and runs again after CAN_SEND, and a deadline that ends a served stream once. */
#include <stdio.h>
#include <string.h>
#include "programs.h"

results R;
static wire g_w;
static uint64_t g_now = 1000;

#define OK(c) do { int rc_ = (c); if (rc_ != TPP_LINK_OK) { printf("FAIL line %d: %s returned %d\n", __LINE__, #c, rc_); return 1; } } while (0)
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

static void tick(void) {
    g_now++;
    R.clock = g_now;
    device_turn(g_now);
    host_turn(g_now);
}
static void ticks(int n) {
    while (n-- > 0) tick();
}
static void until(const int *flag, int max) {
    int i;
    for (i = 0; i < max && !*flag; i++) tick();
}
/* The items of a list are first, first + step, ...: in order, each once. */
static int in_order(const unsigned *v, unsigned n, unsigned first, unsigned step) {
    unsigned i;
    for (i = 0; i < n; i++) if (v[i] != first + i * step) return 0;
    return 1;
}
/* Starts a stream call and waits for the result. */
static int run(int which, unsigned n, const int *done) {
    if (host_call(which, n, 0u, g_now) != TPP_LINK_OK) return -1;
    until(done, 30000);
    return *done;
}

int main(void) {
    unsigned ended, wb, rd;
    uint64_t t0;
    int i;
    CHECK(device_start(&g_w, g_now) == 0 && host_start(&g_w, g_now) == 0);
    for (i = 0; i < 2000 && !(device_open() && host_open()); i++) tick();
    CHECK(device_open() && host_open());

    device_every(5);                                          /* the device is the slow consumer: credit runs out, the host's put says WOULD_BLOCK */
    CHECK(run(CALL_PUSH, 20, &R.push_done) == 1);
    CHECK(R.push_status == 0 && R.push_count == 20 && R.dev_push_n == 20 && in_order(R.dev_push, 20, 1, 1));
    CHECK(R.host_would_block > 0 && R.end_calls == 1);        /* the final reply carries the count; END ran once */
    CHECK(R.host_ready > 0 && R.host_ready == R.host_would_block);   /* each refused put or end was followed by one ready callback, and nothing else was */
    device_every(1);

    host_every(5);                                            /* the host is the slow consumer: the device finds no credit for its echoes */
    CHECK(run(CALL_CHAT, 20, &R.chat_done) == 1);
    CHECK(R.chat_status == 0 && R.dev_chat_n == 20 && in_order(R.dev_chat, 20, 1, 1));
    CHECK(R.chat_n == 20 && in_order(R.chat_items, 20, 2, 2));   /* both directions, in order, then the final reply */
    CHECK(run(CALL_PULL, 12, &R.pull_done) == 1);
    CHECK(R.pull_status == 0 && R.pull_n == 12 && in_order(R.pull_items, 12, 1, 1));
    CHECK(R.dev_would_block > 0 && R.dev_ready > 0 && R.dev_ready <= R.dev_would_block);   /* the slow host: refused for credit, told when to go on */

    host_every(7);                                            /* the echoes wait for the END step: it is BUSY while the host has no room, and runs again after CAN_SEND */
    R.dev_mode = MODE_DRAIN;
    R.end_calls = 0;
    CHECK(run(CALL_CHAT, 20, &R.chat_done) == 1);
    CHECK(R.chat_status == 0 && R.chat_n == 20 && in_order(R.chat_items, 20, 2, 2));
    CHECK(R.end_busy > 0 && R.end_calls > R.end_busy);        /* refused at least once, then delivered again until the queue was empty */
    host_every(1);

    R.dev_mode = MODE_FAIL;                                   /* a failure from the device ends the call with its status, in the middle of the request stream */
    CHECK(run(CALL_PUSH, 20, &R.push_done) == 1 && R.push_status == TPP_LINK_STATUS_INVALID_ARGUMENT && R.dev_push_n >= 3);
    CHECK(run(CALL_CHAT, 20, &R.chat_done) == 1 && R.chat_status == TPP_LINK_STATUS_INVALID_ARGUMENT);
    CHECK(R.ended_n == 0);                                    /* the device ended those calls itself: no ended step */

    R.dev_mode = MODE_NORMAL;                                 /* a failure from the host: the cancel reaches the served stream as ended(CANCELLED), once */
    device_every(20);
    R.dev_push_n = R.dev_chat_n = 0;                          /* the device resets them at the start step; the loops below wait for the new call */
    OK(host_call(CALL_PUSH, 60, 0u, g_now));
    for (i = 0; i < 2000 && R.dev_push_n < 2; i++) tick();
    CHECK(R.dev_push_n >= 2 && !R.push_done);
    CHECK(host_cancel_as(CALL_PUSH, CALL_PULL, g_now) == TPP_LINK_E_NOT_FOUND);   /* the cancel of another method does not touch this call */
    OK(host_cancel(CALL_PUSH, g_now));                        /* the generated cancel function */
    CHECK(host_cancel(CALL_PUSH, g_now) == TPP_LINK_E_NOT_FOUND);
    ticks(100);
    CHECK(R.push_done && R.push_status == TPP_LINK_STATUS_CANCELLED && R.ended_n == 1 && R.ended_status == TPP_LINK_STATUS_CANCELLED);
    device_every(1);
    OK(host_call(CALL_CHAT, 60, 0u, g_now));
    for (i = 0; i < 2000 && R.dev_chat_n < 2; i++) tick();
    CHECK(R.dev_chat_n >= 2 && !R.chat_done);
    OK(host_cancel(CALL_CHAT, g_now));
    ticks(100);
    CHECK(R.chat_done && R.chat_status == TPP_LINK_STATUS_CANCELLED && R.ended_n == 2 && R.ended_status == TPP_LINK_STATUS_CANCELLED);
    CHECK(run(CALL_PUSH, 4, &R.push_done) == 1 && R.push_status == 0 && R.push_count == 4);   /* the slots were freed: the next call is served */

    R.dev_mode = MODE_SILENT;                                 /* the deadline of the caller, shorter than the default of the method: the call and the served stream end at that time */
    ended = R.ended_n;
    t0 = g_now;
    OK(host_call(CALL_PULL, 3, 300u, g_now));
    until(&R.pull_done, 2000);
    CHECK(R.pull_done && R.pull_status == TPP_LINK_STATUS_DEADLINE_EXCEEDED && R.pull_at >= t0 + 300u && R.pull_at <= t0 + 302u);
    ticks(10);
    CHECK(R.ended_n == ended + 1 && R.ended_status == TPP_LINK_STATUS_DEADLINE_EXCEEDED);
    R.dev_mode = MODE_SILENT;                                 /* a deadline: the silent Pull ends at its 10 s, the served stream hears ended once, the next call is served */
    ended = R.ended_n;
    CHECK(run(CALL_PULL, 3, &R.pull_done) == 1);
    ticks(300);
    CHECK(R.pull_status == TPP_LINK_STATUS_DEADLINE_EXCEEDED && R.ended_n == ended + 1 && R.ended_status == TPP_LINK_STATUS_DEADLINE_EXCEEDED);
    R.dev_mode = MODE_NORMAL;
    CHECK(run(CALL_PULL, 3, &R.pull_done) == 1 && R.pull_status == 0 && R.pull_n == 3 && R.ended_n == ended + 1);

    host_every(1000000);                                      /* ready, once after the credit returns: the host takes two items and consumes none, the third send is refused */
    wb = R.dev_would_block;
    rd = R.dev_ready;
    OK(host_call(CALL_PULL, 3, 0u, g_now));
    ticks(300);
    CHECK(R.pull_n == 2 && !R.pull_done);
    CHECK(R.dev_would_block > wb && R.dev_ready - rd == R.dev_would_block - wb - 1);   /* one refusal is waiting, and no ready came for it while the credit is out */
    host_every(1);
    until(&R.pull_done, 500);
    CHECK(R.pull_done && R.pull_status == 0 && R.pull_n == 3);
    CHECK(R.dev_ready - rd == R.dev_would_block - wb);        /* the credit came back: the waiting refusal got its ready, exactly once */
    ticks(100);
    CHECK(R.dev_ready - rd == R.dev_would_block - wb);        /* and nothing more */
    wb = R.dev_would_block;
    rd = R.dev_ready;
    CHECK(run(CALL_PULL, 1, &R.pull_done) == 1 && R.pull_status == 0 && R.pull_n == 1);   /* one item and the end fit the window: no refusal for credit, so no ready */
    ticks(50);
    CHECK(R.dev_ready - rd == R.dev_would_block - wb);        /* a ready needs a refusal before it, whatever caused it */
    CHECK(R.cb_n > 100 && R.bad_time == 0);                   /* every callback was given the time of the call into the runtime that led to it */
    printf("pump e2e ok: push, pull and chat in order, %u credit waits, END run %u times, deadline ended once\n", R.host_would_block + R.dev_would_block, R.end_calls);
    return 0;
}
