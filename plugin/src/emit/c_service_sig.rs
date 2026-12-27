//! The functions of a service member (generator.md 12.7): the key, the signature and the doc sentence of each. The header prints
//! them with a semicolon and the source with a body, so the two never differ. The members that call are in c_service_sig_call.rs.

use super::c_service::M;
use crate::model::Shape;
use crate::model::members::Op;

/// One public function of the service.
pub struct Func {
    /// publish, on, call, put, end, cancel, serve, reply, send, finish or fail.
    pub key: &'static str,
    /// The C signature, without the semicolon.
    pub sig: String,
    /// What the function does, for its doc comment.
    pub what: String,
}

/// The local refusals that every sending function can give.
pub const LOCAL: &str = "Local refusals are negative codes of the core: NOT_OPEN before use, UNKNOWN_ID, TOO_LARGE, NO_CODEC, WOULD_BLOCK (retry after TPP_LINK_EV_CAN_SEND), or the code of the codec.";

/// A function of the member m with the placeholders of the signature filled.
pub fn f(m: &M, key: &'static str, sig: &str, what: &str) -> Func {
    Func { key, sig: m.t(sig), what: what.to_string() }
}

/// The functions of a served reply stream: send, finish and fail.
fn reply_stream(m: &M) -> Vec<Func> {
    vec![
        f(
            m,
            "send",
            "int32_t @P@_send_@n@(const @P@_call_ctx *cx, const @REP@ *item, uint64_t now_ms)",
            "sends one reply item (copied); WOULD_BLOCK when the caller has no room: the ready step of the call says when to try again. NOT_FOUND when the call is over or its finish or fail is kept (the handler treats it as the end of the call).",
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
            "ends the call with a status other than OK. Status OK (0) sends nothing and returns INVALID_ARGUMENT, as does a status above 16: a fail with OK would be a finish, which is the function for it. Kept and sent later when the core refuses it for now, as the reply function does (the ended step never runs for it). WOULD_BLOCK when no slot is free to keep it, NOT_FOUND when the call is over or its end is kept.",
        ),
    ]
}

/// The reply function of a unary or request-stream member.
fn reply(m: &M) -> Vec<Func> {
    vec![f(
        m,
        "reply",
        "int32_t @P@_reply_@n@(const @P@_call_ctx *cx, int32_t status, const @REP@ *rep, uint64_t now_ms)",
        "answers the call: status 0 sends rep (NULL sends the empty payload, the message with every field at its default), another status sends no payload and ignores rep; a status below 0 or above 16 sends nothing and returns INVALID_ARGUMENT. OK means the reply went out, or the core refused it for now (WOULD_BLOCK: the channel holds this side's own message) and the service kept it: it is sent when the core can, oldest first, unless the call ends first (then it is dropped). WOULD_BLOCK when no slot is free to keep it, NOT_FOUND when the call is over or its reply is kept already, else the code of the core.",
    )]
}

/// The serve function of a member and the functions that answer.
fn serve(m: &M) -> Vec<Func> {
    let (arg, what, rest) = match m.m.shape {
        Shape::Unary => (
            "int32_t (*fn)(void *user, const @P@_call_ctx *cx, const @REQ@ *req, uint64_t now_ms)",
            "sets the handler of the call; a second serve is refused (INVALID_ARGUMENT) and keeps the first. The handler answers with the reply function, now or later (now_ms is the time of the receive that delivered the request), and returns TPP_LINK_OK, or TPP_LINK_E_BUSY when it did nothing (the caller sends the request again).",
            reply(m),
        ),
        Shape::ClientStream => (
            "const @P@_@n@_steps *steps",
            "sets the steps of the call (start, item, end, failed, ended); item and end are required. A second serve is refused (INVALID_ARGUMENT) and keeps the first. Every step gets now_ms, the time of the call into the runtime that led to it. The handler answers the call with the reply function, usually from end.",
            reply(m),
        ),
        Shape::ServerStream => (
            "const @P@_@n@_steps *steps",
            "sets the steps of the call (start, failed, ended, ready); start is required. A second serve is refused (INVALID_ARGUMENT) and keeps the first. Every step gets now_ms, the time of the call into the runtime that led to it; ready runs once after a send that answered WOULD_BLOCK, when the core says that sending can go on.",
            reply_stream(m),
        ),
        Shape::BidiStream => (
            "const @P@_@n@_steps *steps",
            "sets the steps of the call (start, item, end, failed, ended, ready); item is required. A second serve is refused (INVALID_ARGUMENT) and keeps the first. Every step gets now_ms, the time of the call into the runtime that led to it; ready runs once after a send that answered WOULD_BLOCK, when the core says that sending can go on.",
            reply_stream(m),
        ),
    };
    let mut v = vec![f(m, "serve", &format!("int32_t @P@_serve_@n@(@P@ *svc, {arg}, void *user)"), what)];
    v.extend(rest);
    v
}

/// The functions of a member, in the order they are written.
pub fn funcs(m: &M) -> Vec<Func> {
    match m.m.op {
        Op::Publish => vec![f(
            m,
            "publish",
            "int32_t @P@_@n@(@P@ *svc, const @REQ@ *m, uint64_t now_ms)",
            &format!("publishes one message (the payload is copied). {LOCAL}"),
        )],
        Op::Subscribe => vec![f(
            m,
            "on",
            "int32_t @P@_on_@n@(@P@ *svc, int32_t (*fn)(void *user, const @REQ@ *m, uint64_t now_ms), void *user)",
            "sets the handler of the messages (now_ms is the time of the receive that delivered the message): it returns TPP_LINK_OK for a message it has taken, TPP_LINK_E_BUSY to have it sent again. A second call replaces the handler.",
        )],
        Op::Call => super::c_service_sig_call::funcs(m),
        Op::Serve => serve(m),
    }
}
