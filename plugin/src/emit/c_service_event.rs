//! NAME.service.c: the steps of a served stream, the events, the poll that consumes, the hub's function table, attach and use.

use super::c_service::{M, Plan};
use crate::model::members::Op;

const STEP_FN: &str = "/* Runs one step of the served call of @n@; the result matters for the END step only. */
static int32_t @P@_step_@n@(@P@ *svc, const @P@_call_ctx *cx, uint32_t step, int32_t status) {
    const @P@_@n@_steps *st = svc->h_@n@;
    if (st == NULL) return TPP_LINK_OK;
    if (step == @U@_STEP_END) return END;
    if (step == @U@_STEP_FAILED) {
        if (st->failed != NULL) st->failed(svc->u_@n@, cx, status);
    } else if (st->ended != NULL) {
        st->ended(svc->u_@n@, cx, status);
    }
    return TPP_LINK_OK;
}

";

fn step_fn(m: &M) -> String {
    let end = if m.req_items() { "st->end != NULL ? st->end(svc->u_@n@, cx) : TPP_LINK_OK" } else { "TPP_LINK_OK" };
    m.t(&STEP_FN.replace("END;", &format!("{end};")))
}

/// The steps, the events, the owner test and the poll.
pub fn events(pl: &Plan) -> String {
    let (cp, pre) = (&pl.cp, &pl.pre);
    let mut o = format!("#define {pre}_STEP_END 1u\n#define {pre}_STEP_FAILED 2u\n#define {pre}_STEP_ENDED 3u\n\n");
    for m in pl.of(Op::Serve).filter(|m| m.stream()) {
        o += &step_fn(m);
    }
    o += &format!("/* Runs a step of the served call call_id, if this service holds it. ENDED frees the slot first, so nothing the handler does runs the step twice. */
static void {cp}_step({cp} *svc, tpp_link *link, uint32_t call_id, uint32_t step, int32_t status) {{
    {cp}_slot *s = {cp}_find(svc, TPP_LINK_SIDE_CALLEE, call_id, 0u);
    {cp}_call_ctx cx;
    uint32_t id;
    int32_t rc = TPP_LINK_OK;
    if (s == NULL) return;
    id = s->id;
    {cp}_ctx(svc, s, link, &cx);
    if (step == {pre}_STEP_ENDED) s->used = 0u;
    switch (id) {{\n");
    for m in pl.of(Op::Serve).filter(|m| m.stream()) {
        o += &m.t("    case @ID@:\n        rc = @P@_step_@n@(svc, &cx, step, status);\n        break;\n");
    }
    o += &format!(
        "    default:\n        break;\n    }}
    if (rc != TPP_LINK_OK && step == {pre}_STEP_END) {{
        s = {cp}_find(svc, TPP_LINK_SIDE_CALLEE, call_id, id);
        if (s != NULL) s->retry = 1u;   /* BUSY: run again after TPP_LINK_EV_CAN_SEND */
    }}
}}

/* A session or call event (hub): the steps of a served stream, and the end of every served stream when the session is lost. */
static void {cp}_on_event(void *p, const tpp_link_event *e) {{
    {cp} *svc = ({cp} *)p;
    uint32_t i;
    switch (e->code) {{
    case TPP_LINK_EV_REQUEST_END:
        {cp}_step(svc, e->link, (uint32_t)e->arg, {pre}_STEP_END, 0);
        break;
    case TPP_LINK_EV_STREAM_FAILED:
        {cp}_step(svc, e->link, (uint32_t)e->arg, {pre}_STEP_FAILED, e->arg2);
        break;
    case TPP_LINK_EV_CALL_CANCELLED:
        {cp}_step(svc, e->link, (uint32_t)e->arg, {pre}_STEP_ENDED, TPP_LINK_STATUS_CANCELLED);
        break;
    case TPP_LINK_EV_CALL_EXPIRED:
        {cp}_step(svc, e->link, (uint32_t)e->arg, {pre}_STEP_ENDED, TPP_LINK_STATUS_DEADLINE_EXCEEDED);
        break;\n"
    );
    if pl.serves_end() {
        o += "    case TPP_LINK_EV_CAN_SEND:\n        svc->can_send = 1u;\n        break;\n";
    }
    o += &format!(
        "    case TPP_LINK_EV_LOST:
        for (i = 0u; i < {pre}_SLOTS; i++) {{   /* read again at each turn: a step may end other calls */
            if (svc->slots[i].used != 0u && svc->slots[i].side == TPP_LINK_SIDE_CALLEE) {{
                {cp}_step(svc, e->link, svc->slots[i].call_id, {pre}_STEP_ENDED, TPP_LINK_STATUS_UNAVAILABLE);
            }}
        }}
        break;
    default:
        break;
    }}
}}

/* The hub asks who holds the served call call_id. */
static int32_t {cp}_owns(void *p, uint32_t call_id) {{
    return {cp}_find(({cp} *)p, TPP_LINK_SIDE_CALLEE, call_id, 0u) != NULL;
}}

"
    );
    o
}

/// The poll of the service: consume what the handlers took, then run again the END steps that were refused.
pub fn poll(pl: &Plan) -> String {
    let (cp, pre) = (&pl.cp, &pl.pre);
    let mut o = format!("/* The poll (hub): consumes the items that handlers took, which queues the GRANTs; non-zero when it did something, so the loop steps again. */
static int32_t {cp}_poll(void *p, uint64_t now_ms) {{
    {cp} *svc = ({cp} *)p;
    uint32_t i;
    int32_t any = 0;
    if (svc->link == NULL) return 0;
    for (i = 0u; i < {pre}_SLOTS; i++) {{
        {cp}_slot *s = &svc->slots[i];
        if (s->used != 0u && s->taken != 0u && s->call_id != 0u) {{
            uint32_t n = s->taken;
            s->taken = 0u;
            (void)tpp_link_consume(svc->link, s->side, s->call_id, n, now_ms);   /* NOT_FOUND: the call ended meanwhile */
            any = 1;
        }}
    }}\n");
    if pl.serves_end() {
        o += &format!(
            "    if (svc->can_send != 0u) {{
        svc->can_send = 0u;
        for (i = 0u; i < {pre}_SLOTS; i++) {{
            if (svc->slots[i].used != 0u && svc->slots[i].side == TPP_LINK_SIDE_CALLEE && svc->slots[i].retry != 0u) {{
                svc->slots[i].retry = 0u;
                {cp}_step(svc, svc->link, svc->slots[i].call_id, {pre}_STEP_END, 0);
                any = 1;
            }}
        }}
    }}\n"
        );
    }
    o + "    return any;\n}\n\n"
}

/// The function table of the hub, attach and use.
pub fn table(pl: &Plan, table_c: &str) -> String {
    let (cp, pre) = (&pl.cp, &pl.pre);
    let mut ops = vec![format!(".on_message = {cp}_on_message"), format!(".on_request = {cp}_on_request")];
    if pl.serves_end() {
        ops.push(format!(".on_item = {cp}_on_item"));
    }
    if pl.any(|m| m.m.op == Op::Call && m.rep_items()) {
        ops.push(format!(".on_ritem = {cp}_on_ritem"));
    }
    if pl.serves_stream() {
        ops.push(format!(".owns = {cp}_owns"));
        ops.push(format!(".on_event = {cp}_on_event"));
    }
    if pl.polls() {
        ops.push(format!(".poll = {cp}_poll"));
    }
    format!(
        "/* What the hub calls of this service; const, so it lives in flash. */
static const tpp_link_hub_ops {cp}_ops = {{{}}};

int32_t {cp}_attach(tpp_link_hub *hub, {cp} *svc) {{
    if (hub == NULL || svc == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
    return tpp_link_hub_attach(hub, &svc->node, &{table_c}, &{cp}_ops, {pre}_STREAM_WINDOW_NEEDED);
}}

int32_t {cp}_use({cp} *svc, tpp_link *link, const {cp}_codecs *codecs) {{
    if (svc == NULL || link == NULL || codecs == NULL || svc->node.ops == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
    if (codecs->struct_size < (uint32_t)sizeof *codecs || codecs->codec_id != TPP_LINK_CODEC_PROTOBUF) return TPP_LINK_E_INVALID_ARGUMENT;
    svc->link = link;
    svc->codecs = codecs;
    return TPP_LINK_OK;
}}
",
        ops.join(", ")
    )
}
