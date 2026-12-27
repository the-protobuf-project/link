//! NAME.service.c: what the hub calls of the service for messages, requests and items (tpp_link_hub_ops, generator.md 12.13.3).

use super::c_service::{M, Plan};
use crate::model::Shape;
use crate::model::members::Op;

const DECODE: &str = "        memset(&VAR, 0, sizeof VAR);
        if (svc->codecs->@rq@.decode == NULL || svc->codecs->@rq@.decode(SRC->payload, SRC->payload_len, &VAR) != TPP_LINK_OK) {
            return TPP_LINK_E_INVALID_ARGUMENT;
        }
";

const TOPIC: &str = "    case @ID@: {
        @REQ@ msg;
        if (svc->h_@n@ == NULL) return TPP_LINK_E_NO_HANDLER;
        if (svc->codecs == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
DECODE        return svc->h_@n@(svc->u_@n@, &msg, tpp_link_now_ms(m->link));
    }
";

const UNARY: &str = "    case @ID@: {
        @P@_call_ctx cx;
        @REQ@ req;
        if (svc->h_@n@ == NULL) return TPP_LINK_E_NO_HANDLER;
        if (svc->codecs == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
DECODE        cx.link = r->link;
        cx.codecs = svc->codecs;
        cx.call_id = r->call_id;
        cx.deadline_ms = r->deadline_ms;
        cx.svc = svc;
        return svc->h_@n@(svc->u_@n@, &cx, &req, tpp_link_now_ms(r->link));
    }
";

const STREAM: &str = "    case @ID@: {
        @P@_call_ctx cx;
        @P@_slot *s;
        int32_t rc = TPP_LINK_OK;
        if (svc->h_@n@ == NULL) return TPP_LINK_E_NO_HANDLER;
        if (svc->codecs == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
BODY        s = @P@_take(svc, TPP_LINK_SIDE_CALLEE, @ID@);
        if (s == NULL) return TPP_LINK_E_BUSY;   /* no free slot: the caller sends the REQUEST again */
        s->call_id = r->call_id;
        s->deadline_ms = r->deadline_ms;
        @P@_ctx(svc, s, r->link, &cx);
START        if (rc != TPP_LINK_OK) s->used = 0u;
        return rc;
    }
";

const ITEM: &str = "    case @ID@: {
        @REQ@ item;
        @P@_call_ctx cx;
        int32_t rc;
        if (svc->h_@n@->item == NULL) return TPP_LINK_E_NO_HANDLER;
        if (svc->codecs == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
DECODE        @P@_ctx(svc, s, it->link, &cx);
        rc = svc->h_@n@->item(svc->u_@n@, &cx, &item, tpp_link_now_ms(it->link));
        s = @P@_find(svc, TPP_LINK_SIDE_CALLEE, it->call_id, @ID@);   /* the handler may have ended the call */
        if (rc == TPP_LINK_OK && s != NULL) s->taken++;
        return rc;
    }
";

const RITEM: &str = "    case @ID@: {
        @REP@ item;
        int32_t rc;
        if (svc->codecs == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
DECODE        rc = s->fn.@n@.item(s->user, it->call_id, &item, tpp_link_now_ms(it->link));
        s = @P@_find(svc, TPP_LINK_SIDE_CALLER, it->call_id, @ID@);   /* the handler may have ended the call */
        if (rc == TPP_LINK_OK && s != NULL) s->taken++;
        return rc;
    }
";

fn decode(m: &M, var: &str, src: &str, rep: bool) -> String {
    let t = DECODE.replace("VAR", var).replace("SRC", src);
    m.t(&if rep { t.replace("@rq@", "@rp@") } else { t })
}

fn recv(pl: &Plan, id: u32, op: Op) -> Option<&M> {
    pl.ms.iter().find(|m| m.m.id == id && m.m.op == op)
}

/// The dispatch of a publish: the case of every topic, UNSUPPORTED for a call id, UNKNOWN_ID for the rest.
pub fn on_message(pl: &Plan) -> String {
    let mut o = String::from(
        "/* A publish arrived (hub): the handler of this service's topic, or UNKNOWN_ID when the id is not this service's. */\nstatic int32_t @P@_on_message(void *p, const tpp_link_message *m) {\n    @P@ *svc = (@P@ *)p;\n    (void)svc;\n    switch (m->id) {\n",
    );
    let mut seen = vec![];
    for m in &pl.ms {
        if seen.contains(&m.m.id) {
            continue;
        }
        seen.push(m.m.id);
        o += &match (m.i.kind == "topic", recv(pl, m.m.id, Op::Subscribe)) {
            (true, Some(s)) => s.t(&TOPIC.replace("DECODE", &decode(s, "msg", "m", false))),
            (true, None) => m.t("    case @ID@:\n        return TPP_LINK_E_NO_HANDLER;       /* not received by this role */\n"),
            _ => m.t("    case @ID@:\n        return TPP_LINK_E_UNSUPPORTED;      /* a call id in on_message */\n"),
        };
    }
    o += "    default:\n        return TPP_LINK_E_UNKNOWN_ID;           /* removed, or not an id of this service */\n    }\n}\n\n";
    o.replace("@P@", &pl.cp)
}

/// The dispatch of a request: unary calls and the start of served streams.
pub fn on_request(pl: &Plan) -> String {
    let mut o = String::from(
        "/* A call arrived (hub): the handler of this service's call, or UNKNOWN_ID when the id is not this service's. */\nstatic int32_t @P@_on_request(void *p, const tpp_link_request *r) {\n    @P@ *svc = (@P@ *)p;\n    (void)svc;\n    switch (r->id) {\n",
    );
    let mut seen = vec![];
    for m in &pl.ms {
        if seen.contains(&m.m.id) {
            continue;
        }
        seen.push(m.m.id);
        o += &match (m.i.kind == "topic", recv(pl, m.m.id, Op::Serve)) {
            (true, _) => m.t("    case @ID@:\n        return TPP_LINK_E_UNSUPPORTED;      /* a topic id in on_request */\n"),
            (_, None) => m.t("    case @ID@:\n        return TPP_LINK_E_NO_HANDLER;       /* not received by this role */\n"),
            (_, Some(s)) if !s.stream() => s.t(&UNARY.replace("DECODE", &decode(s, "req", "r", false))),
            (_, Some(s)) if s.m.shape == Shape::ServerStream => {
                let start = "        rc = svc->h_@n@->start(svc->u_@n@, &cx, &req, tpp_link_now_ms(r->link));\n";
                s.t(&STREAM
                    .replace("BODY", &decode(s, "req", "r", false).replace("        memset", "        @REQ@ req;\n        memset"))
                    .replace("START", start))
            }
            (_, Some(s)) => {
                let body = "        if (r->payload_len != 0u) return TPP_LINK_E_INVALID_ARGUMENT;   /* the REQUEST of a request stream has no payload */\n";
                let start = "        if (svc->h_@n@->start != NULL) rc = svc->h_@n@->start(svc->u_@n@, &cx, tpp_link_now_ms(r->link));\n";
                s.t(&STREAM.replace("BODY", body).replace("START", start))
            }
        };
    }
    o += "    default:\n        return TPP_LINK_E_UNKNOWN_ID;           /* removed, or not an id of this service */\n    }\n}\n\n";
    o.replace("@P@", &pl.cp)
}

/// The dispatch of an ITEM at a served call (a request item).
pub fn on_item(pl: &Plan) -> String {
    let mut o = String::from(
        "/* An ITEM arrived at a served call (hub): NOT_FOUND when no slot of this service holds (callee, call id). */\nstatic int32_t @P@_on_item(void *p, const tpp_link_item *it) {\n    @P@ *svc = (@P@ *)p;\n    @P@_slot *s = @P@_find(svc, TPP_LINK_SIDE_CALLEE, it->call_id, 0u);\n    if (s == NULL || s->kept != 0u) return TPP_LINK_E_NOT_FOUND;   /* a kept reply: the call has ended for its handler */\n    switch (s->id) {\n",
    );
    for m in pl.of(Op::Serve).filter(|m| m.req_items()) {
        o += &m.t(&ITEM.replace("DECODE", &decode(m, "item", "it", false)));
    }
    o += "    default:\n        return TPP_LINK_E_NOT_FOUND;\n    }\n}\n\n";
    o.replace("@P@", &pl.cp)
}

/// The dispatch of an RITEM at an issued call (a reply item).
pub fn on_ritem(pl: &Plan) -> String {
    let mut o = String::from(
        "/* An RITEM arrived at an issued call (hub): NOT_FOUND when no slot of this service holds (caller, call id). */\nstatic int32_t @P@_on_ritem(void *p, const tpp_link_item *it) {\n    @P@ *svc = (@P@ *)p;\n    @P@_slot *s = @P@_find(svc, TPP_LINK_SIDE_CALLER, it->call_id, 0u);\n    if (s == NULL) return TPP_LINK_E_NOT_FOUND;\n    switch (s->id) {\n",
    );
    for m in pl.of(Op::Call).filter(|m| m.rep_items()) {
        o += &m.t(&RITEM.replace("DECODE", &decode(m, "item", "it", true)));
    }
    o += "    default:\n        return TPP_LINK_E_NOT_FOUND;\n    }\n}\n\n";
    o.replace("@P@", &pl.cp)
}
