//! The port types of a Go service (generator.md 12.15): one type for each method, with the operations of the roles of the run.

use super::go_service_fmt::{Imports, comment};
use super::kotlin::describe;
use super::{Ctx, line as p};
use crate::model::go::{member, port};
use crate::model::members::{Member, Op, members};
use crate::model::{Item, Shape};

/// The operations of a side on an item, as methods of the port type.
fn ops(ctx: &Ctx, im: &Imports, i: &Item, side: &Member, ty: &str) -> String {
    let q = im.ty(ctx, &i.input);
    let r = if i.kind == "topic" { String::new() } else { im.ty(ctx, &i.output) };
    let (name, call) = (&i.proto_name, side.op == Op::Call);
    let mut o = String::new();
    let mut f = |doc: &str, sig: &str, ret: &str, body: String| {
        o.push_str(&comment("", doc));
        o.push_str(&format!("func (p {ty}) {sig}{ret} {{\n\t{body}\n}}\n\n"));
    };
    match (side.op, side.shape) {
        (Op::Publish, _) => f(
            &format!(
                "Publish sends v on the topic {name}. It waits as link.Publish does, and for the acknowledgement when the table says so."
            ),
            &format!("Publish(ctx context.Context, v {q})"),
            " error",
            "return link.Publish(ctx, p.l, p.topic(), v)".into(),
        ),
        (Op::Subscribe, _) => f(
            &format!("Subscribe returns the publishes of the topic {name}, decoded; the channel is closed when ctx ends (link.Subscribe)."),
            "Subscribe(ctx context.Context)",
            &format!(" (<-chan {q}, error)"),
            format!("return link.Subscribe[{q}](ctx, p.l, p.topic())"),
        ),
        (_, Shape::Unary) if call => f(
            &format!(
                "Call sends q and returns the reply of {name}; the deadline is that of ctx, else the default of the table (link.Call)."
            ),
            &format!("Call(ctx context.Context, q {q})"),
            &format!(" ({r}, error)"),
            format!("return link.Call[{q}, {r}](ctx, p.l, p.method(), q)"),
        ),
        (_, Shape::Unary) => f(
            &format!("Serve installs h as the handler of {name}; stop removes it (link.Serve)."),
            &format!("Serve(h func(ctx context.Context, q {q}) ({r}, error))"),
            " (stop func(), err error)",
            format!("return link.Serve[{q}, {r}](p.l, p.method(), h)"),
        ),
        (_, Shape::ServerStream) if call => f(
            &format!("Call sends q and returns the stream of replies of {name}."),
            &format!("Call(ctx context.Context, q {q})"),
            &format!(" (*link.ServerStream[{r}], error)"),
            format!("return link.CallServerStream[{q}, {r}](ctx, p.l, p.method(), q)"),
        ),
        (_, Shape::ServerStream) => f(
            &format!(
                "Serve installs h as the handler of {name}: it sends the replies to out; returning nil ends the stream with status OK."
            ),
            &format!("Serve(h func(ctx context.Context, q {q}, out *link.Sender[{r}]) error)"),
            " (stop func(), err error)",
            format!("return link.ServeServerStream[{q}, {r}](p.l, p.method(), h)"),
        ),
        (_, Shape::ClientStream) if call => f(
            &format!("Call starts {name}; the caller sends the requests with Send and ends with CloseAndRecv."),
            "Call(ctx context.Context)",
            &format!(" (*link.ClientStream[{q}, {r}], error)"),
            format!("return link.OpenClientStream[{q}, {r}](ctx, p.l, p.method())"),
        ),
        (_, Shape::ClientStream) => f(
            &format!("Serve installs h as the handler of {name}: it reads the requests from in and returns the one reply."),
            &format!("Serve(h func(ctx context.Context, in *link.Receiver[{q}]) ({r}, error))"),
            " (stop func(), err error)",
            format!("return link.ServeClientStream[{q}, {r}](p.l, p.method(), h)"),
        ),
        (_, Shape::BidiStream) if call => f(
            &format!("Call starts {name}; the caller sends the requests with Send and reads the replies with Recv."),
            "Call(ctx context.Context)",
            &format!(" (*link.BidiStream[{q}, {r}], error)"),
            format!("return link.OpenBidiStream[{q}, {r}](ctx, p.l, p.method())"),
        ),
        (_, Shape::BidiStream) => f(
            &format!("Serve installs h as the handler of {name}: it reads the requests from in and sends the replies to out."),
            &format!("Serve(h func(ctx context.Context, in *link.Receiver[{q}], out *link.Sender[{r}]) error)"),
            " (stop func(), err error)",
            format!("return link.ServeBidiStream[{q}, {r}](p.l, p.method(), h)"),
        ),
    }
    o
}

/// The descriptor method of the port: the Topic or the Method of the runtime, made of the constants of the table.
fn descriptor(i: &Item, ty: &str) -> String {
    let (id, ch) = (format!("{ty}ID"), format!("{ty}Channel"));
    if i.kind == "topic" {
        let ack = if i.delivery == "acknowledged" { format!(", Acknowledged: {ty}Acknowledged") } else { String::new() };
        let body = format!("return link.Topic{{ID: {id}, Channel: {ch}{ack}}}");
        return format!("// topic is the descriptor of the topic for the runtime.\nfunc (p {ty}) topic() link.Topic {{\n\t{body}\n}}\n");
    }
    let body = format!("return link.Method{{ID: {id}, Channel: {ch}, Deadline: {ty}Deadline}}");
    format!("// method is the descriptor of the method for the runtime.\nfunc (p {ty}) method() link.Method {{\n\t{body}\n}}\n")
}

/// The port types of the service of ctx for the role of the run, in the order of the proto.
pub fn ports(ctx: &Ctx, im: &Imports) -> String {
    let ms = members(ctx.svc, ctx.opts.role);
    let mut o = String::new();
    for i in &ctx.svc.items {
        let ty = port(ctx.svc, i);
        p(&mut o, comment("", &format!("{ty} is the member {} of {}: {}", member(i), ctx.svc.proto_name, describe(i))).trim_end());
        p(&mut o, format!("type {ty} struct{{ l link.Link }}\n"));
        for side in ms.members.iter().filter(|m| m.id == i.id) {
            o.push_str(&ops(ctx, im, i, side, &ty));
        }
        p(&mut o, descriptor(i, &ty));
    }
    o
}
