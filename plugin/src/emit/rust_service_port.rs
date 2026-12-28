//! The port types of a Rust service (generator.md 12.16): one type for each method, with the operations of the roles of the run.

use super::kotlin::describe;
use super::rust_service_fmt::{Imports, doc};
use super::rust_service_lines::{bound, call, sig};
use super::{Ctx, line as p};
use crate::model::members::{Member, Op, members};
use crate::model::rust::{member, port, prefix};
use crate::model::{Item, Shape};

/// One method of a port: its doc, signature, where clause and body.
fn method(o: &mut String, text: &str, head: &str, params: &[&str], ret: &str, wheres: &[String], body: String) {
    o.push_str(&doc("    ", text));
    o.push_str(&sig("    ", head, params, ret, wheres));
    o.push_str(&body);
    o.push_str("    }\n");
}

/// The bounds of a serve: the handler and the future it returns.
fn handler(args: &str, out: &str) -> Vec<String> {
    vec![format!("F: Fn({args}) -> Fut + Send + Sync + 'static"), format!("Fut: Future<Output = Result<{out}, Status>> + Send + 'static")]
}

/// The operations of a side on an item, as methods of the port type.
fn ops(ctx: &Ctx, im: &Imports, i: &Item, side: &Member) -> String {
    let (q, r) = (im.ty(ctx, &i.input), if i.kind == "topic" { String::new() } else { im.ty(ctx, &i.output) });
    let (name, c) = (&i.proto_name, prefix(i));
    let (topic, m) = (format!("{c}_TOPIC"), format!("{c}_METHOD"));
    let (link, codec, own) = ("&*self.link", "&self.codec", "self.codec.clone()");
    let (qr, mut o) = (format!("q: &{q}"), String::new());
    let res = |t: &str| format!("Result<{t}, LinkError>");
    let serve = "pub fn serve<F, Fut>";
    let (svc, fut) = (
        ["&self", "f: F"],
        "Serves the method with the handler f; the service lasts as long as the returned Stop is kept (the runtime ends it when the Stop is dropped).",
    );
    match (side.op, side.shape) {
        (Op::Publish, _) => {
            let text = format!(
                "Publishes v on the topic {name}. It returns when the core has queued it, and for an acknowledged topic when the peer has acknowledged it."
            );
            method(
                &mut o,
                &text,
                "pub async fn publish",
                &["&self", &format!("v: &{q}")],
                &res("()"),
                &[],
                call("        ", "publish_typed", &[link, &topic, codec, "v"], ".await"),
            );
        }
        (Op::Subscribe, _) => {
            let text = format!(
                "Listens to the topic {name}: the messages that decode, as typed values; one that does not decode is skipped and counted (dropped)."
            );
            method(
                &mut o,
                &text,
                "pub fn subscribe",
                &["&self"],
                &res(&format!("TypedSubscription<{q}, C>")),
                &[],
                call("        ", "subscribe_typed", &[link, &topic, own], ""),
            );
        }
        (Op::Call, Shape::Unary) => {
            let text = format!(
                "Sends q and returns the reply of {name}; the deadline is that of the method, and dropping the future cancels the call."
            );
            method(
                &mut o,
                &text,
                "pub async fn call",
                &["&self", &qr],
                &res(&r),
                &[],
                call("        ", "call_typed", &[link, &m, codec, "q"], ".await"),
            );
        }
        (Op::Serve, Shape::Unary) => {
            method(&mut o, fut, serve, &svc, &res("Stop"), &handler(&q, &r), call("        ", "serve_typed", &[link, &m, own, "f"], ""))
        }
        (Op::Call, Shape::ServerStream) => {
            let text = format!("Sends q and returns the stream of replies of {name}; closing or dropping the stream cancels the call.");
            method(
                &mut o,
                &text,
                "pub async fn call",
                &["&self", &qr],
                &res(&format!("ServerStream<{r}, C>")),
                &[],
                call("        ", "call_server_stream", &[link, &m, own, "q"], ".await"),
            );
        }
        (Op::Serve, Shape::ServerStream) => method(
            &mut o,
            fut,
            serve,
            &svc,
            &res("Stop"),
            &handler(&format!("{q}, Sender<{r}, C>"), "()"),
            call("        ", "serve_server_stream", &[link, &m, own, "f"], ""),
        ),
        (Op::Call, Shape::ClientStream) => {
            let text = format!("Starts {name}; the caller sends the requests with send and ends with close_and_recv.");
            method(
                &mut o,
                &text,
                "pub async fn call",
                &["&self"],
                &res(&format!("ClientStream<{q}, {r}, C>")),
                &[],
                call("        ", "open_client_stream", &[link, &m, own], ".await"),
            );
        }
        (Op::Serve, Shape::ClientStream) => method(
            &mut o,
            fut,
            serve,
            &svc,
            &res("Stop"),
            &handler(&format!("Receiver<{q}, C>"), &r),
            call("        ", "serve_client_stream", &[link, &m, own, "f"], ""),
        ),
        (Op::Call, Shape::BidiStream) => {
            let text = format!("Starts {name}; the caller sends the requests with send and reads the replies with recv.");
            method(
                &mut o,
                &text,
                "pub async fn call",
                &["&self"],
                &res(&format!("BidiStream<{q}, {r}, C>")),
                &[],
                call("        ", "open_bidi_stream", &[link, &m, own], ".await"),
            );
        }
        (Op::Serve, Shape::BidiStream) => method(
            &mut o,
            fut,
            serve,
            &svc,
            &res("Stop"),
            &handler(&format!("Receiver<{q}, C>, Sender<{r}, C>"), "()"),
            call("        ", "serve_bidi_stream", &[link, &m, own, "f"], ""),
        ),
    }
    o
}

/// The bounds of the impl of a port: the codec of the request, of the reply when there is one, and Clone.
fn bounds(ctx: &Ctx, im: &Imports, i: &Item) -> String {
    let q = im.ty(ctx, &i.input);
    if i.kind == "topic" {
        return format!("C: Codec<{q}> + Clone");
    }
    format!("C: Codec<{q}> + Codec<{}> + Clone", im.ty(ctx, &i.output))
}

/// The port types of the service of ctx for the role of the run, in the order of the proto.
pub fn ports(ctx: &Ctx, im: &Imports) -> String {
    let ms = members(ctx.svc, ctx.opts.role);
    let mut o = String::new();
    for i in &ctx.svc.items {
        let ty = port(ctx.svc, i);
        o.push_str(&doc("", &format!("The member {} of {}: {}", member(i), ctx.svc.proto_name, describe(i))));
        p(&mut o, format!("#[derive(Clone)]\npub struct {ty}<C> {{\n    link: Arc<dyn Link>,\n    codec: C,\n}}\n"));
        p(&mut o, format!("impl<C> {ty}<C>\nwhere\n{}{{", bound("    ", &bounds(ctx, im, i))));
        let sides: Vec<String> = ms.members.iter().filter(|m| m.id == i.id).map(|side| ops(ctx, im, i, side)).collect();
        o.push_str(&sides.join("\n"));
        p(&mut o, "}\n");
    }
    o
}
