//! NAME.service.c: the answers of served calls that the core refused (WOULD_BLOCK) and the service keeps in a slot until the core takes them
//! (generator.md 12.7, spec.md sections 6.7 and 7.4): the helpers that every reply, finish and fail function calls, and the offer that the poll runs.

use super::c_service::Plan;

const OVER: &str = "/* True when the served call cannot be answered: it is over, or its answer is kept already. A stream has its slot in *s; a unary call has a slot only when its reply is kept. */
static uint32_t @P@_over(@P@ *svc, uint32_t call_id, uint32_t id, uint32_t stream, @P@_slot **s) {
    *s = @P@_find(svc, TPP_LINK_SIDE_CALLEE, call_id, stream != 0u ? id : 0u);
    return (uint32_t)((*s == NULL) == (stream != 0u) || (*s != NULL && (*s)->kept != 0u));
}

/* True when an answer of channel chan is kept: a newer answer of the channel must not pass it. */
static uint32_t @P@_waiting(const @P@ *svc, uint32_t chan) {
    uint32_t i;
    for (i = 0u; i < @U@_SLOTS; i++) {
        const @P@_slot *s = &svc->slots[i];
        if (s->used != 0u && s->side == TPP_LINK_SIDE_CALLEE && s->kept != 0u && s->kept_chan == chan) return 1u;
    }
    return 0u;
}

/* Keeps an answer that the core refused: in the slot s of a served stream, or in a free slot for a unary call. WOULD_BLOCK when there is none. */
static int32_t @P@_keep(@P@ *svc, @P@_slot *s, const @P@_call_ctx *cx, uint32_t id, uint32_t chan, uint32_t state, int32_t status, const uint8_t *bytes, uint32_t len) {
    if (len > @U@_REPLY_MAX_SIZE) return TPP_LINK_E_WOULD_BLOCK;
    if (s == NULL) {
        s = @P@_take(svc, TPP_LINK_SIDE_CALLEE, id);
        if (s == NULL) return TPP_LINK_E_WOULD_BLOCK;   /* no free slot */
        s->call_id = cx->call_id;
        s->deadline_ms = cx->deadline_ms;
    }
    s->kept = (uint8_t)state;
    s->kept_status = (uint8_t)status;
    s->kept_len = (uint16_t)len;
    s->kept_chan = (uint16_t)chan;
    s->kept_order = ++svc->kept_seq;
COPY    return TPP_LINK_OK;
}

/* Offers the kept answers to the core, oldest first; one that is refused again holds back the newer ones of its channel. Returns 1 when the core took one. */
static int32_t @P@_offer(@P@ *svc, uint64_t now_ms) {
    uint32_t blocked = 0u, after = 0u, first = 1u;
    int32_t any = 0;
    if (svc->link == NULL) return 0;
    for (;;) {   /* read the slots again at each turn: an event of the core may end other calls */
        @P@_slot *best = NULL;
        uint32_t i, call_id, bit;
        int32_t rc;
        for (i = 0u; i < @U@_SLOTS; i++) {
            @P@_slot *s = &svc->slots[i];
            if (s->used == 0u || s->side != TPP_LINK_SIDE_CALLEE || s->kept == 0u) continue;
            if ((first == 0u && (int32_t)(s->kept_order - after) <= 0) || (blocked & (1u << (s->kept_chan & 31u))) != 0u) continue;
            if (best == NULL || (int32_t)(best->kept_order - s->kept_order) > 0) best = s;
        }
        if (best == NULL) return any;
        first = 0u;
        after = best->kept_order;
        call_id = best->call_id;
        bit = 1u << (best->kept_chan & 31u);
        rc = tpp_link_reply(svc->link, call_id, best->kept_status, OFFER, best->kept_len, now_ms);
        if (rc == TPP_LINK_E_WOULD_BLOCK) {
            blocked |= bit;
            continue;
        }
        best = @P@_find(svc, TPP_LINK_SIDE_CALLEE, call_id, 0u);   /* the core took it, or the call is over (NOT_FOUND, NOT_OPEN): gone either way */
        if (best != NULL && best->kept != 0u) best->used = 0u;
        if (rc == TPP_LINK_OK) any = 1;
    }
}

/* Answers the served call of cx: sent at once, or kept (OK) when the core says WOULD_BLOCK. stream is 1 for a served stream and 0 for a unary call. */
static int32_t @P@_answer(const @P@_call_ctx *cx, uint32_t id, uint32_t chan, uint32_t stream, uint32_t state, int32_t status, const uint8_t *bytes, uint32_t len, uint64_t now_ms) {
    @P@ *svc = cx->svc;
    @P@_slot *s;
    int32_t rc;
    if (status < 0 || status > 16) return TPP_LINK_E_INVALID_ARGUMENT;
    if (@P@_over(svc, cx->call_id, id, stream, &s) != 0u) return TPP_LINK_E_NOT_FOUND;
    if (@P@_waiting(svc, chan) != 0u) {   /* an older answer of the channel is kept: it goes first, and this one never passes it */
        (void)@P@_offer(svc, now_ms);
        if (@P@_over(svc, cx->call_id, id, stream, &s) != 0u) return TPP_LINK_E_NOT_FOUND;
    }
    if (@P@_waiting(svc, chan) == 0u) {
        rc = tpp_link_reply(cx->link, cx->call_id, status, bytes, len, now_ms);
        if (rc != TPP_LINK_E_WOULD_BLOCK) {
            if (rc == TPP_LINK_OK && s != NULL) s->used = 0u;   /* the handler ended the call itself: no ended step */
            return rc;
        }
    }
    return @P@_keep(svc, s, cx, id, chan, state, status, bytes, len);
}

";

/// The helpers of the kept answers.
pub fn helpers(pl: &Plan) -> String {
    let (copy, offer) = if pl.reply_max() > 0 {
        ("    if (len != 0u) memcpy(s->reply, bytes, len);\n", "best->kept_len != 0u ? best->reply : NULL")
    } else {
        ("    (void)bytes;   /* no served method has a reply payload */\n", "NULL")
    };
    OVER.replace("COPY", copy).replace("OFFER", offer).replace("@P@", &pl.cp).replace("@U@", &pl.pre)
}
