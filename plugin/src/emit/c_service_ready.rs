//! NAME.service.c: the function that runs the ready step of a sender that was refused for lack of room (generator.md 12.7, "Ready"). The poll calls it once for
//! each slot that CAN_SEND turned from blocked to due: the served reply streams run the step of their steps struct, the callers of a request stream their callback.

use super::c_service::Plan;
use crate::model::members::Op;

/// The function PREFIX_ready: 1 when it ran a step, 0 when the member has none (the step is optional).
pub fn ready(pl: &Plan) -> String {
    let cp = &pl.cp;
    let mut o = format!(
        "/* Runs the ready step of the member that holds the slot s: the poll calls it once for a sender that was refused and whose CAN_SEND came. 1 when a step ran. */
static int32_t {cp}_ready({cp} *svc, {cp}_slot *s, uint64_t now_ms) {{\n"
    );
    let served: Vec<_> = pl.of(Op::Serve).filter(|m| m.rep_items()).collect();
    let callers: Vec<_> = pl.of(Op::Call).filter(|m| m.req_items()).collect();
    if served.is_empty() {
        o += "    (void)svc;\n";
    } else {
        o += &format!("    {cp}_call_ctx cx;\n");
    }
    if !served.is_empty() {
        o += "    if (s->side == TPP_LINK_SIDE_CALLEE) {\n        switch (s->id) {\n";
        for m in &served {
            o += &m.t("        case @ID@:
            if (svc->h_@n@ == NULL || svc->h_@n@->ready == NULL) return 0;
            @P@_ctx(svc, s, svc->link, &cx);
            svc->h_@n@->ready(svc->u_@n@, &cx, now_ms);
            return 1;\n");
        }
        o += "        default:\n            return 0;\n        }\n    }\n";
    }
    if !callers.is_empty() {
        o += "    if (s->side == TPP_LINK_SIDE_CALLER) {\n        switch (s->id) {\n";
        for m in &callers {
            o += &m.t("        case @ID@:
            if (s->fn.@n@.ready == NULL) return 0;
            s->fn.@n@.ready(s->user, s->call_id, now_ms);
            return 1;\n");
        }
        o += "        default:\n            return 0;\n        }\n    }\n";
    }
    o + "    return 0;\n}\n\n"
}
