//! NAME.service.c: the steps of the served streams and the function that runs one for a served call; ENDED also frees a kept reply.

use super::c_service::{M, Plan};
use crate::model::members::Op;

const STEP_FN: &str = "/* Runs one step of the served call of @n@; the result matters for the END step only. */
static int32_t @P@_step_@n@(@P@ *svc, const @P@_call_ctx *cx, uint32_t step, int32_t status, uint64_t now_ms) {
    const @P@_@n@_steps *st = svc->h_@n@;
    if (st == NULL) return TPP_LINK_OK;
    if (step == @U@_STEP_END) return END;
    if (step == @U@_STEP_FAILED) {
        if (st->failed != NULL) st->failed(svc->u_@n@, cx, status, now_ms);
    } else if (st->ended != NULL) {
        st->ended(svc->u_@n@, cx, status, now_ms);
    }
    return TPP_LINK_OK;
}

";

fn step_fn(m: &M) -> String {
    let end = if m.req_items() { "st->end != NULL ? st->end(svc->u_@n@, cx, now_ms) : TPP_LINK_OK" } else { "TPP_LINK_OK" };
    m.t(&STEP_FN.replace("END;", &format!("{end};")))
}

/// The steps of the served streams and the function that runs a step of the served call call_id, if this service holds it.
pub fn steps(pl: &Plan) -> String {
    let (cp, pre) = (&pl.cp, &pl.pre);
    let mut o = format!("#define {pre}_STEP_END 1u\n#define {pre}_STEP_FAILED 2u\n#define {pre}_STEP_ENDED 3u\n\n");
    if !pl.serves_stream() {
        return o + &format!(
            "/* ENDED: the call is over, so a reply that is kept for it is dropped (a unary handler learns it from NOT_FOUND). */
static void {cp}_step({cp} *svc, tpp_link *link, uint32_t call_id, uint32_t step, int32_t status, uint64_t now_ms) {{
    {cp}_slot *s = {cp}_find(svc, TPP_LINK_SIDE_CALLEE, call_id, 0u);
    (void)link;
    (void)status;
    (void)now_ms;
    if (s != NULL && step == {pre}_STEP_ENDED) s->used = 0u;
}}

"
        );
    }
    for m in pl.of(Op::Serve).filter(|m| m.stream()) {
        o += &step_fn(m);
    }
    o += &format!("/* Runs a step of the served call call_id, if this service holds it. ENDED frees the slot first, so nothing the handler does runs the step twice.
   A call whose finish, fail or reply is kept has ended for its handler: no step runs for it, and ENDED only frees it. */
static void {cp}_step({cp} *svc, tpp_link *link, uint32_t call_id, uint32_t step, int32_t status, uint64_t now_ms) {{
    {cp}_slot *s = {cp}_find(svc, TPP_LINK_SIDE_CALLEE, call_id, 0u);
    {cp}_call_ctx cx;
    uint32_t id;
    int32_t rc = TPP_LINK_OK;
    if (s == NULL) return;
    if (s->kept != 0u) {{
        if (step == {pre}_STEP_ENDED) s->used = 0u;
        return;
    }}
    id = s->id;
    {cp}_ctx(svc, s, link, &cx);
    if (step == {pre}_STEP_ENDED) s->used = 0u;
    switch (id) {{\n");
    for m in pl.of(Op::Serve).filter(|m| m.stream()) {
        o += &m.t("    case @ID@:\n        rc = @P@_step_@n@(svc, &cx, step, status, now_ms);\n        break;\n");
    }
    o + &format!(
        "    default:
        break;
    }}
    if (rc != TPP_LINK_OK && step == {pre}_STEP_END) {{
        s = {cp}_find(svc, TPP_LINK_SIDE_CALLEE, call_id, id);
        if (s != NULL) s->retry = 1u;   /* BUSY: run again after TPP_LINK_EV_CAN_SEND */
    }}
}}

"
    )
}
