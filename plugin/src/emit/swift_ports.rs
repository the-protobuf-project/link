//! Target swift, the port type of each method (generator.md 12.17) and the service type that holds them: one member for every
//! method, named after it, as in the other targets. A port is called (callAsFunction) and served (serve), or published
//! (callAsFunction) and subscribed (subscribe), as far as the role of the run has the side.

use super::Ctx;
use super::kotlin_service_codecs::{descriptor, property_types};
use super::swift::{about, clause, decl, doc, member, own, params, ty};
use crate::model::members::{Member, Op, members};
use crate::model::swift::{codecs_name, link_name, member as name, port_name, service_name};
use crate::model::{Item, Shape};

/// The arguments and the result of the handler of a served method.
fn handler(i: &Item) -> (String, String) {
    let t = property_types(i);
    let (input, output) = (t[0].clone(), t.last().cloned().unwrap_or_default());
    match i.shape {
        Shape::Unary => (format!("{input}, Link::CallContext"), output),
        Shape::ServerStream => (format!("{input}, Link::ReplySender<{output}>, Link::CallContext"), "Void".into()),
        Shape::ClientStream => (format!("Link::RequestItems<{input}>, Link::CallContext"), output),
        Shape::BidiStream => (format!("Link::RequestItems<{input}>, Link::ReplySender<{output}>, Link::CallContext"), "Void".into()),
    }
}

/// One operation of a port for the side of the run: what the side does with the method.
fn side(s: &crate::model::Service, i: &Item, m: &Member) -> String {
    let t = property_types(i);
    let (ty_in, ty_out) = (t[0].clone(), t.last().cloned().unwrap_or_default());
    let timeout = "timeout: Swift::Duration? = nil".to_string();
    let (name, params, tail, body, text): (&str, Vec<String>, String, String, String) = match (m.op, i.shape) {
        (Op::Publish, _) => {
            let default = if i.delivery == "acknowledged" { format!("{}.{}Acknowledged", link_name(s), name(i)) } else { "false".into() };
            (
                "callAsFunction",
                vec![format!("_ value: {ty_in}"), format!("acknowledged: Bool = {default}")],
                " async throws".into(),
                "link.publish(descriptor, value, acknowledged: acknowledged)".into(),
                format!("Publishes {} on the link; an acknowledged message returns at the final ACK.", i.proto_name),
            )
        }
        (Op::Subscribe, _) => (
            "subscribe",
            vec!["buffer: Int? = nil".into()],
            format!(" async throws -> Link::Subscription<{ty_in}>"),
            "link.subscribe(descriptor, buffer: buffer)".into(),
            format!("Subscribes to {}; every subscriber gets every message.", i.proto_name),
        ),
        (Op::Call, shape) => {
            let (params, tail, call, what) = match shape {
                Shape::Unary => (
                    vec![format!("_ request: {ty_in}"), timeout],
                    format!(" async throws -> {ty_out}"),
                    "link.call(descriptor, request, timeout: timeout)",
                    "returns its reply",
                ),
                Shape::ServerStream => (
                    vec![format!("_ request: {ty_in}"), timeout],
                    format!(" async throws -> Link::ServerStream<{ty_out}>"),
                    "link.stream(descriptor, request, timeout: timeout)",
                    "returns the stream of its replies",
                ),
                Shape::ClientStream => (
                    vec![timeout, format!("sending body: (Link::ClientSender<{ty_in}>) async throws -> Void")],
                    format!(" async throws -> {ty_out}"),
                    "link.call(descriptor, timeout: timeout, sending: body)",
                    "sends the items the closure sends, then returns the reply",
                ),
                Shape::BidiStream => (
                    vec![timeout, format!("_ body: (Link::BidiCall<{ty_in}, {ty_out}>) async throws -> Void")],
                    " async throws".into(),
                    "link.call(descriptor, timeout: timeout, body)",
                    "runs the closure with both ends of the call",
                ),
            };
            let text = format!(
                "Calls {} on the peer. It {what}. A cancelled task cancels the call; timeout replaces the default deadline.",
                i.proto_name
            );
            ("callAsFunction", params, tail, call.into(), text)
        }
        (Op::Serve, _) => {
            let (args, result) = handler(i);
            let text = format!(
                "Serves {} with the handler; a thrown LinkError.status becomes the status of the reply. Cancel the registration to stop.",
                i.proto_name
            );
            (
                "serve",
                vec![format!("_ handler: @escaping @Sendable ({args}) async throws -> {result}")],
                " async throws -> Link::ServeRegistration".into(),
                "link.serve(descriptor, handler: handler)".into(),
                text,
            )
        }
    };
    format!("{}\n{}\n        try await {body}\n    }}", doc("    ", &text, &[]), decl(&format!("    public func {name}"), &params, &tail))
}

/// The port types of the file, one for each method, with the operations of the role of the run.
pub fn ports(ctx: &Ctx) -> String {
    let (s, ms) = (ctx.svc, members(ctx.svc, ctx.opts.role).members);
    let mut o = String::new();
    for i in &s.items {
        let (own_t, class) = (own(i), descriptor(i));
        let ops: Vec<String> = ms.iter().filter(|m| m.id == i.id).map(|m| side(s, i, m)).collect();
        let text = format!("The port of {}. {}", i.proto_name, about(i));
        o.push_str(&format!("{}\n{}: Sendable {{\n", doc("", &text, &[]), clause(&format!("public struct {}", port_name(s, i)), &own_t)));
        let field = format!(
            "    private let link: any Link::Link\n    private let descriptor: {}",
            ty(&format!("Link::{class}"), &property_types(i))
        );
        let init = format!(
            "    init(link: any Link::Link, descriptor: {}) {{\n        self.link = link\n        self.descriptor = descriptor\n    }}",
            ty(&format!("Link::{class}"), &property_types(i))
        );
        o.push_str(&format!("{field}\n\n{init}\n\n{}\n}}\n\n", ops.join("\n\n")));
    }
    o
}

/// The service type: a port for every method.
pub fn service(ctx: &Ctx) -> String {
    let (s, tp) = (ctx.svc, params(ctx));
    let text = format!("The members of {}, each named after its proto method. Made by `{}.use`.", s.full_name, link_name(s));
    let mut o = format!("{}\n{}: Sendable {{\n", doc("", &text, &[]), clause(&format!("public struct {}", service_name(s)), &tp));
    let (mut props, mut inits) = (vec![], vec![]);
    for i in &s.items {
        let m = name(i);
        props.push(member(&about(i), &format!("public let {m}: {}", ty(&port_name(s, i), &own(i)))));
        inits.push(format!("        {m} = {}(link: link, descriptor: codecs.{m})", port_name(s, i)));
    }
    o.push_str(&props.join("\n\n"));
    let head = decl("    init", &["link: any Link::Link".to_string(), format!("codecs: {}", ty(&codecs_name(s), &tp))], "");
    let init = format!("{head}\n{}\n    }}", inits.join("\n"));
    o.push_str(&format!("\n\n{init}\n}}\n"));
    o
}
