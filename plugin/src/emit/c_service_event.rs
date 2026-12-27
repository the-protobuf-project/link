//! NAME.service.c: the steps of a served stream, the events, the poll that consumes, the hub's function table, attach and use.

use super::c_service::Plan;
use crate::model::members::Op;

/// The steps, the events, the owner test and, for a service that serves, the poll's helpers; a service that only calls and sends gets the CAN_SEND case alone.
pub fn events(pl: &Plan) -> String {
    let (cp, pre) = (&pl.cp, &pl.pre);
    let mut o = if pl.readies() { super::c_service_ready::ready(pl) } else { String::new() };
    let now = "tpp_link_now_ms(e->link)";
    if pl.keeps() {
        o += &super::c_service_step::steps(pl);
    }
    o += &format!(
        "/* A session or call event (hub): the steps of a served stream, the end of every served call when the session is lost, and CAN_SEND, which wakes the poll and marks the senders that wait for it. */
static void {cp}_on_event(void *p, const tpp_link_event *e) {{
    {cp} *svc = ({cp} *)p;
    uint32_t i;
    (void)svc;
    (void)i;
    switch (e->code) {{\n"
    );
    if pl.keeps() {
        o += &format!(
            "    case TPP_LINK_EV_REQUEST_END:
        {cp}_step(svc, e->link, (uint32_t)e->arg, {pre}_STEP_END, 0, {now});
        break;
    case TPP_LINK_EV_STREAM_FAILED:
        {cp}_step(svc, e->link, (uint32_t)e->arg, {pre}_STEP_FAILED, e->arg2, {now});
        break;
    case TPP_LINK_EV_CALL_CANCELLED:
        {cp}_step(svc, e->link, (uint32_t)e->arg, {pre}_STEP_ENDED, TPP_LINK_STATUS_CANCELLED, {now});
        break;
    case TPP_LINK_EV_CALL_EXPIRED:
        {cp}_step(svc, e->link, (uint32_t)e->arg, {pre}_STEP_ENDED, TPP_LINK_STATUS_DEADLINE_EXCEEDED, {now});
        break;
    case TPP_LINK_EV_LOST:
        for (i = 0u; i < {pre}_SLOTS; i++) {{   /* read again at each turn: a step may end other calls */
            if (svc->slots[i].used != 0u && svc->slots[i].side == TPP_LINK_SIDE_CALLEE) {{
                {cp}_step(svc, e->link, svc->slots[i].call_id, {pre}_STEP_ENDED, TPP_LINK_STATUS_UNAVAILABLE, {now});
            }}
        }}
        break;\n"
        );
    }
    if pl.wakes() {
        o += &format!(
            "    case TPP_LINK_EV_CAN_SEND:   /* the senders that were refused wait for the poll to tell them */
        svc->can_send = 1u;
        for (i = 0u; i < {pre}_SLOTS; i++) {{
            if (svc->slots[i].used != 0u && svc->slots[i].blocked == 1u) svc->slots[i].blocked = 2u;
        }}
        break;\n"
        );
    }
    o += "    default:\n        break;\n    }\n}\n\n";
    if pl.keeps() {
        o += &format!(
            "/* The hub asks who holds the served call call_id. */
static int32_t {cp}_owns(void *p, uint32_t call_id) {{
    return {cp}_find(({cp} *)p, TPP_LINK_SIDE_CALLEE, call_id, 0u) != NULL;
}}

"
        );
    }
    o
}

/// The poll of the service: consume what the handlers took, then run again the END steps that were refused.
pub fn poll(pl: &Plan) -> String {
    let (cp, pre) = (&pl.cp, &pl.pre);
    let mut o = format!("/* The poll (hub): consumes the items that handlers took, which queues the GRANTs, and after CAN_SEND offers the kept replies and runs the END steps that were refused. Non-zero when it did something (the core took a reply, an item was consumed, an END step ran), so the loop steps again. */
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
    if pl.wakes() {
        let offer = if pl.keeps() {
            format!(
                "        if ({cp}_offer(svc, now_ms) != 0) any = 1;   /* only a reply that the core took counts: the loop cannot spin */\n"
            )
        } else {
            String::new()
        };
        let retry = if pl.serves_end() {
            format!(
                "        for (i = 0u; i < {pre}_SLOTS; i++) {{
            if (svc->slots[i].used != 0u && svc->slots[i].side == TPP_LINK_SIDE_CALLEE && svc->slots[i].retry != 0u) {{
                svc->slots[i].retry = 0u;
                {cp}_step(svc, svc->link, svc->slots[i].call_id, {pre}_STEP_END, 0, now_ms);
                any = 1;
            }}
        }}\n"
            )
        } else {
            String::new()
        };
        let ready = if pl.readies() {
            format!(
                "        for (i = 0u; i < {pre}_SLOTS; i++) {{   /* once for each sender that was refused; it may refuse itself again and wait for the next CAN_SEND */
            {cp}_slot *s = &svc->slots[i];
            if (s->used != 0u && s->blocked == 2u && s->kept == 0u) {{
                s->blocked = 0u;
                if ({cp}_ready(svc, s, now_ms) != 0) any = 1;
            }}
        }}\n"
            )
        } else {
            String::new()
        };
        o += &format!("    if (svc->can_send != 0u) {{\n        svc->can_send = 0u;\n{offer}{retry}{ready}    }}\n");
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
    if pl.keeps() {
        ops.push(format!(".owns = {cp}_owns"));
    }
    if pl.keeps() || pl.readies() {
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
