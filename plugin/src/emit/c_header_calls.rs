//! Target c: the wrappers, the call context and the handlers of NAME.link.h.

use super::c_header::{describe, macro_prefix, msg_name};
use super::{Ctx, line as p, receives, unary};
use crate::names::{c_type, upper};

/// A doc comment of several lines.
fn block(lines: &[String]) -> String {
    let body: Vec<String> = lines.iter().map(|l| format!(" * {l}")).collect();
    format!("/**\n{}\n */", body.join("\n"))
}

/// The scratch buffer of a wrapper. C11 has no zero-length array, so a payload of size 0 (google.protobuf.Empty, a message
/// with no fields) gets one byte: tpp_link_*_msg refuse a NULL scratch (INVALID_ARGUMENT), and the encoder still has room
/// for its 0 bytes. MAX_SIZE itself stays 0.
fn scratch(pre: &str, m: &crate::model::MessageRef) -> String {
    if m.max_size == 0 {
        return "    uint8_t scratch[1];                          /* the size is 0: C has no zero-length array */".into();
    }
    format!("    uint8_t scratch[{pre}_{}_MAX_SIZE];", upper(&msg_name(m)))
}

/// The publish or call function of one item that this role sends.
pub fn wrapper(ctx: &Ctx, i: &crate::model::Item) -> String {
    let (cp, pre) = (&ctx.svc.c_prefix, macro_prefix(ctx));
    let (name, id, ch) = (&i.name, format!("{pre}_ID_{}", upper(&i.name)), i.channel);
    let (inn, inm) = (c_type(&i.input.full_name), msg_name(&i.input));
    let mut o = String::new();
    let mut doc = vec![describe(i)];
    if !i.doc.is_empty() {
        doc.push(i.doc.clone());
    }
    if i.kind == "topic" {
        let flags = if i.delivery == "acknowledged" { "TPP_LINK_PUB_ACK" } else { "0u" };
        p(&mut o, format!("\n{}", block(&doc)));
        p(
            &mut o,
            format!(
                "static inline int32_t {cp}_publish_{name}(\n        tpp_link *l, const {cp}_codecs *c, const {inn} *m, uint64_t now_ms) {{"
            ),
        );
        p(&mut o, scratch(&pre, &i.input));
        p(
            &mut o,
            format!(
                "    return tpp_link_publish_msg(l, {ch}u, {id}, {flags}, &c->{inm}, m,\n                                scratch, sizeof scratch, now_ms);\n}}"
            ),
        );
        return o;
    }
    if !i.idempotent {
        doc.push("Not idempotent: do not retry above Link.".into());
    }
    doc.push(format!("The result payload is decoded by the caller with c->{}.decode.", msg_name(&i.output)));
    p(&mut o, format!("\n{}", block(&doc)));
    p(&mut o, format!("static inline int32_t {cp}_call_{name}(\n        tpp_link *l, const {cp}_codecs *c, const {inn} *req,"));
    p(
        &mut o,
        "        uint32_t deadline_ms, void (*on_result)(void *user, const tpp_link_result *r), void *user,\n        uint32_t *call_id, uint64_t now_ms) {",
    );
    p(&mut o, scratch(&pre, &i.input));
    p(
        &mut o,
        format!(
            "    return tpp_link_call_msg(l, {ch}u, {id}, deadline_ms, &c->{inm}, req,\n                             scratch, sizeof scratch, on_result, user, call_id, now_ms);\n}}"
        ),
    );
    o
}

/// The call context and the reply functions of the calls that this role serves.
pub fn call_ctx(ctx: &Ctx) -> String {
    let (cp, pre, role) = (&ctx.svc.c_prefix, macro_prefix(ctx), ctx.opts.role);
    let mut o = String::new();
    p(
        &mut o,
        "\n/** A call being served: what its handler needs to answer, now or later. The dispatch fills it; a handler may copy it. */",
    );
    p(&mut o, format!("typedef struct {cp}_call_ctx {{\n    tpp_link *link;\n    const {cp}_codecs *codecs;"));
    p(
        &mut o,
        format!("    uint32_t call_id, deadline_ms;               /**< deadline_ms: what was left at delivery */\n}} {cp}_call_ctx;"),
    );
    for i in ctx.svc.items.iter().filter(|i| i.kind == "call" && receives(role, i)) {
        let (out, om) = (c_type(&i.output.full_name), msg_name(&i.output));
        p(
            &mut o,
            format!("\n/** Answer {} through tpp_link_reply_msg: status 0 sends rep, another status sends no payload. */", i.proto_name),
        );
        p(
            &mut o,
            format!(
                "static inline int32_t {cp}_reply_{}(\n        const {cp}_call_ctx *cx, int32_t status, const {out} *rep, uint64_t now_ms) {{",
                i.name
            ),
        );
        p(&mut o, scratch(&pre, &i.output));
        p(
            &mut o,
            format!(
                "    return tpp_link_reply_msg(cx->link, cx->call_id, status, &cx->codecs->{om},\n                              status == 0 ? rep : 0, scratch, sizeof scratch, now_ms);\n}}"
            ),
        );
    }
    o
}

/// The handler table and the two dispatch functions.
pub fn handlers(ctx: &Ctx) -> String {
    let (cp, role) = (&ctx.svc.c_prefix, ctx.opts.role);
    let mut o = String::new();
    p(&mut o, "\n/** Handlers of the side that receives; a NULL member means no handler (TPP_LINK_E_NO_HANDLER). */");
    p(
        &mut o,
        format!(
            "typedef struct {cp}_handlers {{\n    uint32_t struct_size;\n    const {cp}_codecs *codecs;\n    void *user;                                  /**< passed to the handlers */"
        ),
    );
    for i in unary(ctx.svc).filter(|i| receives(role, i)) {
        let t = c_type(&i.input.full_name);
        if i.kind == "topic" {
            p(&mut o, format!("    int32_t (*{})(void *user, const {t} *m);", i.name));
        } else {
            p(&mut o, format!("    int32_t (*{})(void *user, const {cp}_call_ctx *cx, const {t} *req);", i.name));
        }
    }
    p(&mut o, format!("}} {cp}_handlers;\n"));
    p(&mut o, format!("/** Set cfg->user to a {cp}_handlers and cfg->on_message to this function. */"));
    p(&mut o, format!("int32_t {cp}_on_message(void *user, const tpp_link_message *m);"));
    p(&mut o, format!("/** Set cfg->on_request to this function; cfg->user must be a {cp}_handlers. */"));
    p(&mut o, format!("int32_t {cp}_on_request(void *user, const tpp_link_request *r);"));
    o
}
