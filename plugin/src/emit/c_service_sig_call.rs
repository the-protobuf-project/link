//! The functions of a member that calls (generator.md 12.7): the call itself, the request items of a stream, and the cancel. The arguments of a
//! call function are in one order for every shape: the service, the request, the callbacks (on_item, done, ready), user, deadline_ms, call_id, now_ms.

use super::c_service::M;
use super::c_service_sig::{Func, LOCAL, f};
use crate::model::Shape;

const STARTED: &str = "starts the call: deadline_ms is the deadline of the whole call in milliseconds, 0 for the default of the method (the macro of its deadline); call_id (may be NULL) gets the id of the call, for the cancel function and the put and end functions. A deadline above 2097151 ms is INVALID_ARGUMENT.";
const STREAM_REFUSALS: &str = "UNSUPPORTED before the REQUEST when the peer has no stream window, WOULD_BLOCK when no slot is free.";
const READY: &str = "ready (may be NULL) runs from the poll, once for each put or end that answered WOULD_BLOCK, after the TPP_LINK_EV_CAN_SEND that says to try again: it is the signal to put or end again, and it has no call to make of its own.";

/// The functions of a member that calls, in the order they are written.
pub fn funcs(m: &M) -> Vec<Func> {
    let item = "int32_t (*on_item)(void *user, uint32_t call_id, const @REP@ *item, uint64_t now_ms)";
    let done_s = "void (*done)(void *user, int32_t status, uint64_t now_ms)";
    let done_r = "void (*done)(void *user, int32_t status, const @REP@ *rep, uint64_t now_ms)";
    let ready = "void (*ready)(void *user, uint32_t call_id, uint64_t now_ms)";
    let tail = "void *user, uint32_t deadline_ms, uint32_t *call_id, uint64_t now_ms";
    let call = |args: String, what: String| f(m, "call", &format!("int32_t @P@_@n@(@P@ *svc, {args}, {tail})"), &what);
    let mut v = match m.m.shape {
        Shape::Unary => vec![call(
            format!("const @REQ@ *req, {done_r}"),
            format!(
                "{STARTED} done runs once with the status (TPP_LINK_STATUS_*, 0 is OK) and the decoded reply, valid until it returns and NULL unless the status is 0; INTERNAL when the reply cannot be decoded. WOULD_BLOCK when no slot is free. {LOCAL}"
            ),
        )],
        Shape::ServerStream => vec![call(
            format!("const @REQ@ *req, {item}, {done_s}"),
            format!(
                "{STARTED} on_item gets each reply item (TPP_LINK_OK takes it, TPP_LINK_E_BUSY has it sent again); done runs once with the final status. {STREAM_REFUSALS} {LOCAL}"
            ),
        )],
        Shape::ClientStream => vec![call(
            format!("{done_r}, {ready}"),
            format!(
                "{STARTED} The request is the items of put, then end; done runs once with the status and the decoded reply. {READY} {STREAM_REFUSALS} {LOCAL}"
            ),
        )],
        Shape::BidiStream => vec![call(
            format!("{item}, {done_s}, {ready}"),
            format!(
                "{STARTED} The request is the items of put, then end; on_item gets each reply item; done runs once. {READY} {STREAM_REFUSALS} {LOCAL}"
            ),
        )],
    };
    if m.req_items() {
        let put = "sends one request item of the call call_id (copied); WOULD_BLOCK without credit (the ready callback of the call says when to try again), NOT_FOUND when the call is not an open call of this method.";
        let end =
            "closes the request stream of the call call_id; OK means accepted: it goes behind the last item. WOULD_BLOCK as put does.";
        v.push(f(m, "put", "int32_t @P@_put_@n@(@P@ *svc, uint32_t call_id, const @REQ@ *item, uint64_t now_ms)", put));
        v.push(f(m, "end", "int32_t @P@_end_@n@(@P@ *svc, uint32_t call_id, uint64_t now_ms)", end));
    }
    let cancel = "cancels the open call call_id of this method that this side issued: done runs inside with TPP_LINK_STATUS_CANCELLED, and the callee's ended step follows. NOT_FOUND when call_id is not an open call of this method (it ended, it was never issued, or it is a call of another method), NOT_OPEN before use.";
    v.push(f(m, "cancel", "int32_t @P@_cancel_@n@(@P@ *svc, uint32_t call_id, uint64_t now_ms)", cancel));
    v
}
