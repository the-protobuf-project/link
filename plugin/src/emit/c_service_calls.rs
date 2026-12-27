//! NAME.service.c: the functions that publish, subscribe and start calls, and put and end the request stream of a caller.

use super::c_service::{M, Plan};
use super::c_service_sig::{Func, funcs};
use crate::model::Shape;
use crate::model::members::Op;

const PUBLISH: &str = "{
@SRQ@
    if (svc == NULL || m == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
    if (svc->link == NULL || svc->codecs == NULL) return TPP_LINK_E_NOT_OPEN;
    return tpp_link_publish_msg(svc->link, @CH@u, @ID@, @FLAGS@, &svc->codecs->@rq@, m, scratch, sizeof scratch, now_ms);
}
";

const ON: &str = "{
    if (svc == NULL || fn == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
    svc->h_@n@ = fn;
    svc->u_@n@ = user;
    return TPP_LINK_OK;
}
";

/// The trampoline that the core calls when the call ends: it frees the slot, decodes the reply and runs done.
const DONE_REPLY: &str = "/* The end of a call of @n@: frees the slot, decodes the reply, runs done. */
static void @P@_done_@n@(void *user, const tpp_link_result *r) {
    @P@_slot *s = (@P@_slot *)user;
    void (*done)(void *user, int32_t status, const @REP@ *rep) = s->fn.@n@.done;
    void *u = s->user;
    const @P@_codecs *c = s->svc->codecs;
    @REP@ rep;
    int32_t status = (int32_t)r->status;
    s->used = 0u;
    if (status != 0) {
        done(u, status, NULL);
        return;
    }
    memset(&rep, 0, sizeof rep);
    if (c == NULL || c->@rp@.decode == NULL || c->@rp@.decode(r->payload, r->payload_len, &rep) != TPP_LINK_OK) {
        done(u, TPP_LINK_STATUS_INTERNAL, NULL);
        return;
    }
    done(u, 0, &rep);
}

";

const DONE_STATUS: &str = "/* The end of a call of @n@: frees the slot, runs done. */
static void @P@_done_@n@(void *user, const tpp_link_result *r) {
    @P@_slot *s = (@P@_slot *)user;
    void (*done)(void *user, int32_t status) = s->fn.@n@.done;
    void *u = s->user;
    s->used = 0u;
    done(u, (int32_t)r->status);
}

";

const CALL_HEAD: &str = "{
@SRQ@
    @P@_slot *s;
    int32_t rc;
    if (svc == NULL || ARGS) return TPP_LINK_E_INVALID_ARGUMENT;
    if (svc->link == NULL || svc->codecs == NULL) return TPP_LINK_E_NOT_OPEN;
STREAM    s = @P@_take(svc, TPP_LINK_SIDE_CALLER, @ID@);
    if (s == NULL) return TPP_LINK_E_WOULD_BLOCK;
    s->user = user;
SET";

const CALL_MSG: &str = "    rc = tpp_link_call_msg(svc->link, @CH@u, @ID@, @DL@, &svc->codecs->@rq@, req, scratch, sizeof scratch, @P@_done_@n@, s, &s->call_id, now_ms);
";

const CALL_RAW: &str = "    {
        tpp_link_call_args a = {TPP_LINK_HEAD(tpp_link_call_args), .payload = NULL, .user = s, .on_result = @P@_done_@n@, .channel = @CH@u, .id = @ID@, .deadline_ms = @DL@, .payload_len = 0u};
        rc = tpp_link_call(svc->link, &a, &s->call_id, now_ms);
    }
";

const CALL_TAIL_UNARY: &str = "    if (rc != TPP_LINK_OK) s->used = 0u;
    return rc;
}
";

const CALL_TAIL_STREAM: &str = "    if (rc != TPP_LINK_OK) {
        s->used = 0u;
        return rc;
    }
    if (call_id != NULL) *call_id = s->call_id;
    return TPP_LINK_OK;
}
";

const PUT: &str = "{
@SRQ@
    uint32_t len = 0u;
    int32_t rc;
    if (svc == NULL || item == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
    if (svc->link == NULL || svc->codecs == NULL) return TPP_LINK_E_NOT_OPEN;
    if (@P@_find(svc, TPP_LINK_SIDE_CALLER, call_id, @ID@) == NULL) return TPP_LINK_E_NOT_FOUND;
    rc = @P@_encode(&svc->codecs->@rq@, item, scratch, sizeof scratch, &len);
    if (rc != TPP_LINK_OK) return rc;
    return tpp_link_send_item(svc->link, call_id, scratch, len, now_ms);
}
";

const END: &str = "{
    if (svc == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
    if (svc->link == NULL) return TPP_LINK_E_NOT_OPEN;
    if (@P@_find(svc, TPP_LINK_SIDE_CALLER, call_id, @ID@) == NULL) return TPP_LINK_E_NOT_FOUND;
    return tpp_link_end(svc->link, call_id, now_ms);
}
";

fn call(m: &M, f: &Func) -> String {
    let unary = m.m.shape == Shape::Unary;
    let args = match m.m.shape {
        Shape::Unary => "req == NULL || done == NULL",
        Shape::ServerStream => "req == NULL || on_item == NULL || done == NULL",
        Shape::ClientStream => "done == NULL",
        Shape::BidiStream => "on_item == NULL || done == NULL",
    };
    let sets = match m.m.shape {
        Shape::Unary | Shape::ClientStream => "    s->fn.@n@.done = done;\n",
        _ => "    s->fn.@n@.item = on_item;\n    s->fn.@n@.done = done;\n",
    };
    let ready = if unary { "" } else { "    rc = @P@_stream_ready(svc);\n    if (rc != TPP_LINK_OK) return rc;\n" };
    let scratch = if m.req_items() { "" } else { "@SRQ@\n" };
    let head = CALL_HEAD.replace("@SRQ@\n", scratch).replace("ARGS", args).replace("STREAM", ready).replace("SET", sets);
    let send = if m.req_items() { CALL_RAW } else { CALL_MSG };
    let done = if matches!(m.m.shape, Shape::Unary | Shape::ClientStream) { DONE_REPLY } else { DONE_STATUS };
    let tail = if unary { CALL_TAIL_UNARY } else { CALL_TAIL_STREAM };
    format!("{}{}{} {}", m.t(done), m.doc(&f.what), f.sig, m.t(&format!("{head}{send}{tail}")))
}

/// The functions of the members that publish, subscribe and call.
pub fn emit(pl: &Plan) -> String {
    let mut o = String::new();
    for m in pl.ms.iter().filter(|m| matches!(m.m.op, Op::Publish | Op::Subscribe | Op::Call)) {
        for f in funcs(m) {
            let body = match f.key {
                "publish" => m.t(PUBLISH),
                "on" => m.t(ON),
                "put" => m.t(PUT),
                "end" => m.t(END),
                _ => {
                    o += &call(m, &f);
                    o.push('\n');
                    continue;
                }
            };
            o += &format!("{}{} {body}\n", m.doc(&f.what), f.sig);
        }
    }
    o
}
