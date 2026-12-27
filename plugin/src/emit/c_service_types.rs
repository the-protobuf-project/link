//! NAME.service.h: the call context, the steps of the served streams, the slot and the service object.

use super::c_service::Plan;
use super::line as p;
use crate::model::members::Op;

/// The call context and the steps of every served stream.
pub fn steps(pl: &Plan, o: &mut String) {
    let cp = &pl.cp;
    p(
        o,
        format!(
            "\n/** A call being served: what its handler needs to answer, now or later. The service fills it; a handler may copy it. */\ntypedef struct {cp}_call_ctx {{"
        ),
    );
    p(
        o,
        format!(
            "    tpp_link *link;                     /**< the link of the service */\n    const {cp}_codecs *codecs;          /**< the codecs of the service */\n    uint32_t call_id, deadline_ms;       /**< the id of the call; deadline_ms: what was left at delivery of the REQUEST */\n    {cp} *svc;                          /**< private: the service that holds the call */\n}} {cp}_call_ctx;"
        ),
    );
    for m in pl.of(Op::Serve).filter(|m| m.stream()) {
        o.push_str(&m.doc("the steps of a served call, all run in the callbacks of the link (api.md section 2). Every step gets now_ms, the time of the call into the runtime that led to it. A step that returns int32_t answers TPP_LINK_OK (taken) or TPP_LINK_E_BUSY (have it sent again). ended runs once, last, with CANCELLED, DEADLINE_EXCEEDED or UNAVAILABLE, only for a call the handler did not end itself; after it send and finish return NOT_FOUND."));
        let first = if m.req_items() {
            "(*start)(void *user, const @P@_call_ctx *cx, uint64_t now_ms)"
        } else {
            "(*start)(void *user, const @P@_call_ctx *cx, const @REQ@ *req, uint64_t now_ms)"
        };
        p(o, m.t("typedef struct @P@_@n@_steps {"));
        p(o, m.t(&format!("    int32_t {first};                        /**< the REQUEST arrived */")));
        if m.req_items() {
            p(o, m.t("    int32_t (*item)(void *user, const @P@_call_ctx *cx, const @REQ@ *item, uint64_t now_ms);   /**< a request item; the poll consumes it after OK */"));
            p(o, m.t("    int32_t (*end)(void *user, const @P@_call_ctx *cx, uint64_t now_ms);        /**< the request stream ended; BUSY runs it again after CAN_SEND */"));
        }
        p(o, m.t("    void (*failed)(void *user, const @P@_call_ctx *cx, int32_t status, uint64_t now_ms);   /**< a reply item or grant failed for the caller; optional */"));
        p(o, m.t("    void (*ended)(void *user, const @P@_call_ctx *cx, int32_t status, uint64_t now_ms);    /**< the call ended without the handler; optional */"));
        if m.rep_items() {
            p(o, m.t("    void (*ready)(void *user, const @P@_call_ctx *cx, uint64_t now_ms);   /**< a send that was refused for lack of room can go on (after CAN_SEND, run by the poll); optional */"));
        }
        p(o, m.t("} @P@_@n@_steps;"));
    }
}

/// The slot, and the service object with its handlers.
pub fn object(pl: &Plan, o: &mut String) {
    let (cp, pre) = (&pl.cp, &pl.pre);
    if pl.slots() {
        p(
            o,
            format!(
                "\n/** One open call of this side (private). side and call_id together name it: the two call tables number their calls apart. */\ntypedef struct {cp}_slot {{"
            ),
        );
        p(
            o,
            format!(
                "    {cp} *svc;\n    uint32_t call_id, deadline_ms, taken, id;   /**< taken: items the handler took, not yet consumed */\n    uint8_t used, side, retry, kept, blocked;   /**< kept: 0 none, 1 a reply, 2 the finish or fail of a served stream; the core refused it and it is sent later. blocked: 0, 1 a send, put or end was refused for lack of room, 2 CAN_SEND came and the poll runs the ready step */\n    void *user;"
            ),
        );
        if pl.keeps() {
            p(
                o,
                "    uint8_t kept_status;                /**< the status of the kept answer */\n    uint16_t kept_len, kept_chan;       /**< its payload bytes, and the channel of its method */\n    uint32_t kept_order;                /**< the order number: the lower goes first */",
            );
            if pl.reply_max() > 0 {
                p(o, format!("    uint8_t reply[{pre}_REPLY_MAX_SIZE];   /**< the encoded payload of a kept reply */"));
            }
        }
        let callers: Vec<_> = pl.of(Op::Call).collect();
        if !callers.is_empty() {
            p(o, "    union {");
            for m in callers {
                let done = if m.rep_items() {
                    "void (*done)(void *user, int32_t status, uint64_t now_ms);"
                } else {
                    "void (*done)(void *user, int32_t status, const @REP@ *rep, uint64_t now_ms);"
                };
                let item =
                    if m.rep_items() { " int32_t (*item)(void *user, uint32_t call_id, const @REP@ *item, uint64_t now_ms);" } else { "" };
                let ready = if m.req_items() { " void (*ready)(void *user, uint32_t call_id, uint64_t now_ms);" } else { "" };
                p(o, m.t(&format!("        struct {{{item} {done}{ready} }} @n@;")));
            }
            p(o, "    } fn;");
        }
        p(o, format!("}} {cp}_slot;"));
    }
    p(
        o,
        format!(
            "\n/** The service object: caller storage, zero before {cp}_attach. Its fields are private; the hub node is the first member. */\nstruct {cp} {{"
        ),
    );
    p(
        o,
        format!(
            "    tpp_link_hub_node node;             /**< the node of the hub list; the first member */\n    tpp_link *link;                     /**< the link, remembered by {cp}_use */\n    const {cp}_codecs *codecs;          /**< the codecs, remembered by {cp}_use */"
        ),
    );
    if pl.wakes() {
        p(
            o,
            "    uint32_t can_send;                  /**< TPP_LINK_EV_CAN_SEND came: the poll runs the kept replies and the END steps that were refused */",
        );
    }
    if pl.keeps() {
        p(o, "    uint32_t kept_seq;                  /**< the order number of the latest kept reply */");
    }
    for m in pl.ms.iter().filter(|m| matches!(m.m.op, Op::Subscribe | Op::Serve)) {
        let h = match (m.m.op, m.stream()) {
            (Op::Subscribe, _) => "int32_t (*h_@n@)(void *user, const @REQ@ *m, uint64_t now_ms);",
            (_, true) => "const @P@_@n@_steps *h_@n@;",
            _ => "int32_t (*h_@n@)(void *user, const @P@_call_ctx *cx, const @REQ@ *req, uint64_t now_ms);",
        };
        p(o, m.t(&format!("    {h} void *u_@n@;   /**< the handler of @n@ and its user pointer */")));
    }
    if pl.slots() {
        p(o, format!("    {cp}_slot slots[{pre}_SLOTS];   /**< the open calls of this side */"));
    }
    p(o, "};");
}
