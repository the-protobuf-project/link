//! The functions of a service member (generator.md 12.7): the key, the signature and the doc sentence of each. The header prints
//! them with a semicolon and the source with a body, so the two never differ.

use super::c_service::M;
use crate::model::Shape;
use crate::model::members::Op;

/// One public function of the service.
pub struct Func {
    /// publish, on, call, put, end, serve, reply, send, finish or fail.
    pub key: &'static str,
    /// The C signature, without the semicolon.
    pub sig: String,
    /// What the function does, for its doc comment.
    pub what: String,
}

const LOCAL: &str = "Local refusals are negative codes of the core: NOT_OPEN before use, UNKNOWN_ID, TOO_LARGE, NO_CODEC, WOULD_BLOCK (retry after TPP_LINK_EV_CAN_SEND), or the code of the codec.";

fn f(m: &M, key: &'static str, sig: &str, what: &str) -> Func {
    Func { key, sig: m.t(sig), what: what.to_string() }
}

/// The functions of a member, in the order they are written.
pub fn funcs(m: &M) -> Vec<Func> {
    let item = "int32_t (*on_item)(void *user, uint32_t call_id, const @REP@ *item)";
    let done_s = "void (*done)(void *user, int32_t status)";
    let done_r = "void (*done)(void *user, int32_t status, const @REP@ *rep)";
    let put = |m: &M| {
        let what = "sends one request item of the call call_id (copied); WOULD_BLOCK without credit, NOT_FOUND when the call is not an open call of this method.";
        let end = "closes the request stream of the call call_id; OK means accepted: it goes behind the last item.";
        vec![
            f(m, "put", "int32_t @P@_put_@n@(@P@ *svc, uint32_t call_id, const @REQ@ *item, uint64_t now_ms)", what),
            f(m, "end", "int32_t @P@_end_@n@(@P@ *svc, uint32_t call_id, uint64_t now_ms)", end),
        ]
    };
    let started = "starts the call; call_id (may be NULL) gets its id. UNSUPPORTED before the REQUEST when the peer has no stream window, WOULD_BLOCK when no slot is free.";
    let reply_stream = |m: &M| {
        vec![
            f(
                m,
                "send",
                "int32_t @P@_send_@n@(const @P@_call_ctx *cx, const @REP@ *item, uint64_t now_ms)",
                "sends one reply item (copied); WOULD_BLOCK when the caller has no room, NOT_FOUND when the call is over or its finish or fail is kept (the handler treats it as the end of the call).",
            ),
            f(
                m,
                "finish",
                "int32_t @P@_finish_@n@(const @P@_call_ctx *cx, uint64_t now_ms)",
                "ends the call with status OK and no payload; kept and sent later when the core refuses it for now, as the reply function does (the ended step never runs for it). WOULD_BLOCK when no slot is free to keep it, NOT_FOUND when the call is over or its end is kept.",
            ),
            f(
                m,
                "fail",
                "int32_t @P@_fail_@n@(const @P@_call_ctx *cx, int32_t status, uint64_t now_ms)",
                "ends the call with a status other than OK (status 0 is INVALID_ARGUMENT); kept and sent later when the core refuses it for now, as the reply function does (the ended step never runs for it). WOULD_BLOCK when no slot is free to keep it, NOT_FOUND when the call is over or its end is kept.",
            ),
        ]
    };
    let reply = |m: &M| {
        vec![f(
            m,
            "reply",
            "int32_t @P@_reply_@n@(const @P@_call_ctx *cx, int32_t status, const @REP@ *rep, uint64_t now_ms)",
            "answers the call: status 0 sends rep, another status sends no payload. OK means the reply went out, or the core refused it for now (WOULD_BLOCK: the channel holds this side's own message) and the service kept it: it is sent when the core can, oldest first, unless the call ends first (then it is dropped). WOULD_BLOCK when no slot is free to keep it, NOT_FOUND when the call is over or its reply is kept already, else the code of the core.",
        )]
    };
    let serve = |m: &M, what: &str| {
        f(
            m,
            "serve",
            &format!(
                "int32_t @P@_serve_@n@(@P@ *svc, {}, void *user)",
                if m.stream() {
                    "const @P@_@n@_steps *steps"
                } else {
                    "int32_t (*fn)(void *user, const @P@_call_ctx *cx, const @REQ@ *req)"
                }
            ),
            what,
        )
    };
    match (m.m.op, m.m.shape) {
        (Op::Publish, _) => vec![f(
            m,
            "publish",
            "int32_t @P@_@n@(@P@ *svc, const @REQ@ *m, uint64_t now_ms)",
            &format!("publishes one message (the payload is copied). {LOCAL}"),
        )],
        (Op::Subscribe, _) => vec![f(
            m,
            "on",
            "int32_t @P@_on_@n@(@P@ *svc, int32_t (*fn)(void *user, const @REQ@ *m), void *user)",
            "sets the handler of the messages: it returns TPP_LINK_OK for a message it has taken, TPP_LINK_E_BUSY to have it sent again. A second call replaces the handler.",
        )],
        (Op::Call, Shape::Unary) => vec![f(
            m,
            "call",
            &format!("int32_t @P@_@n@(@P@ *svc, const @REQ@ *req, {done_r}, void *user, uint64_t now_ms)"),
            &format!(
                "starts the call with the default deadline. done runs once with the status (TPP_LINK_STATUS_*, 0 is OK) and the decoded reply, valid until it returns and NULL unless the status is 0; INTERNAL when the reply cannot be decoded. WOULD_BLOCK when no slot is free. {LOCAL}"
            ),
        )],
        (Op::Call, Shape::ServerStream) => vec![f(
            m,
            "call",
            &format!("int32_t @P@_@n@(@P@ *svc, const @REQ@ *req, {item}, {done_s}, void *user, uint32_t *call_id, uint64_t now_ms)"),
            &format!(
                "{started} on_item gets each reply item (TPP_LINK_OK takes it, TPP_LINK_E_BUSY has it sent again); done runs once with the final status. {LOCAL}"
            ),
        )],
        (Op::Call, Shape::ClientStream) => {
            let mut v = vec![f(
                m,
                "call",
                &format!("int32_t @P@_@n@(@P@ *svc, {done_r}, void *user, uint32_t *call_id, uint64_t now_ms)"),
                &format!(
                    "{started} The request is the items of put, then end; done runs once with the status and the decoded reply. {LOCAL}"
                ),
            )];
            v.extend(put(m));
            v
        }
        (Op::Call, Shape::BidiStream) => {
            let mut v = vec![f(
                m,
                "call",
                &format!("int32_t @P@_@n@(@P@ *svc, {item}, {done_s}, void *user, uint32_t *call_id, uint64_t now_ms)"),
                &format!("{started} The request is the items of put, then end; on_item gets each reply item; done runs once. {LOCAL}"),
            )];
            v.extend(put(m));
            v
        }
        (Op::Serve, Shape::Unary) => {
            let mut v = vec![serve(
                m,
                "sets the handler of the call; a second serve is refused (INVALID_ARGUMENT) and keeps the first. The handler answers with the reply function, now or later, and returns TPP_LINK_OK, or TPP_LINK_E_BUSY when it did nothing (the caller sends the request again).",
            )];
            v.extend(reply(m));
            v
        }
        (Op::Serve, Shape::ClientStream) => {
            let mut v = vec![serve(
                m,
                "sets the steps of the call (start, item, end, failed, ended); item and end are required. A second serve is refused (INVALID_ARGUMENT) and keeps the first. The handler answers the call with the reply function, usually from end.",
            )];
            v.extend(reply(m));
            v
        }
        (Op::Serve, Shape::ServerStream) => {
            let mut v = vec![serve(
                m,
                "sets the steps of the call (start, failed, ended); start is required. A second serve is refused (INVALID_ARGUMENT) and keeps the first.",
            )];
            v.extend(reply_stream(m));
            v
        }
        (Op::Serve, Shape::BidiStream) => {
            let mut v = vec![serve(
                m,
                "sets the steps of the call (start, item, end, failed, ended); item is required. A second serve is refused (INVALID_ARGUMENT) and keeps the first.",
            )];
            v.extend(reply_stream(m));
            v
        }
    }
}
