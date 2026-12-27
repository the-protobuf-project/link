//! NAME.service.c: the functions of the side that serves: serve, reply, send, finish and fail.

use super::c_service::{M, Plan};
use super::c_service_sig::funcs;
use crate::model::Shape;
use crate::model::members::Op;

const SERVE: &str = "{
    if (svc == NULL || CHECK) return TPP_LINK_E_INVALID_ARGUMENT;
    if (svc->h_@n@ != NULL) return TPP_LINK_E_INVALID_ARGUMENT;   /* a second serve keeps the first handler */
    svc->h_@n@ = HANDLER;
    svc->u_@n@ = user;
    return TPP_LINK_OK;
}
";

const REPLY: &str = "{
@SRP@
    uint32_t len = 0u;
    int32_t rc;
    if (cx == NULL || cx->svc == NULL || cx->codecs == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
    if (status == 0 && rep != NULL) {
        rc = @P@_encode(&cx->codecs->@rp@, rep, scratch, sizeof scratch, &len);
        if (rc != TPP_LINK_OK) return rc;
    }
    return @P@_answer(cx, @ID@, @CH@u, STREAM, 1u, status, len != 0u ? scratch : NULL, len, now_ms);
}
";

const SEND: &str = "{
@SRP@
    uint32_t len = 0u;
    int32_t rc;
    @P@_slot *s;
    if (cx == NULL || cx->svc == NULL || cx->codecs == NULL || item == NULL) return TPP_LINK_E_INVALID_ARGUMENT;
    s = @P@_find(cx->svc, TPP_LINK_SIDE_CALLEE, cx->call_id, @ID@);
    if (s == NULL || s->kept != 0u) return TPP_LINK_E_NOT_FOUND;   /* over, or its finish or fail is kept */
    rc = @P@_encode(&cx->codecs->@rp@, item, scratch, sizeof scratch, &len);
    if (rc != TPP_LINK_OK) return rc;
    rc = tpp_link_send_ritem(cx->link, cx->call_id, scratch, len, now_ms);
    if (rc == TPP_LINK_E_WOULD_BLOCK || rc == TPP_LINK_OK) s->blocked = (uint8_t)(rc == TPP_LINK_OK ? 0u : 1u);   /* 1: the ready step runs after CAN_SEND */
    return rc;
}
";

const END_CALL: &str = "{
    if (cx == NULL || cx->svc == NULL CHECK) return TPP_LINK_E_INVALID_ARGUMENT;
    return @P@_answer(cx, @ID@, @CH@u, 1u, 2u, STATUS, NULL, 0u, now_ms);
}
";

fn serve(m: &M) -> &'static str {
    match (m.m.shape, m.stream()) {
        (_, false) => "fn",
        _ => "steps",
    }
}

/// The functions of the members that serve.
pub fn emit(pl: &Plan) -> String {
    let mut o = String::new();
    for m in pl.of(Op::Serve) {
        for f in funcs(m) {
            let body = match f.key {
                "serve" => {
                    let check = match m.m.shape {
                        Shape::Unary => "fn == NULL",
                        Shape::ClientStream => "steps == NULL || steps->item == NULL || steps->end == NULL",
                        Shape::ServerStream => "steps == NULL || steps->start == NULL",
                        Shape::BidiStream => "steps == NULL || steps->item == NULL",
                    };
                    m.t(&SERVE.replace("CHECK", check).replace("HANDLER", serve(m)))
                }
                "reply" => m.t(&REPLY.replace("STREAM", if m.stream() { "1u" } else { "0u" })),
                "send" => m.t(SEND),
                "finish" => m.t(&END_CALL.replace(" CHECK", "").replace("STATUS", "0")),
                _ => m.t(&END_CALL.replace("CHECK", "|| status == 0").replace("STATUS", "status")),
            };
            o += &format!("{}{} {body}\n", m.doc(&f.what), f.sig);
        }
    }
    o
}
