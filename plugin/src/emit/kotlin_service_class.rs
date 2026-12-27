//! The service class of a service under api=service: one port for every method, of the type that the role gives it
//! (generator.md 12.4 and 12.5).

use super::kotlin::{kdoc, member as with_doc};
use super::kotlin_service_codecs::{payloads, property_types, type_params};
use super::kotlin_service_fmt::{assign, bounded, codecs_name, generic, service_name};
use super::{Ctx, line as p};
use crate::model::kotlin::member;
use crate::model::members::{Member, Op, members};
use crate::model::{Item, Shape};
use crate::names::upper;
use crate::opts::Role;

/// The members of the role for one item: one, or two with role both.
fn sides<'a>(ms: &'a [Member], i: &Item) -> Vec<&'a Member> {
    ms.iter().filter(|m| m.id == i.id).collect()
}

/// The port class of an item: the class of its side, or the class of both sides (UnaryPort, TopicPort, ...).
pub fn port(sides: &[&Member]) -> String {
    let name = sides[0].port();
    if sides.len() == 1 {
        return name;
    }
    for end in ["Publisher", "Subscriber", "Caller", "Callee"] {
        if let Some(stem) = name.strip_suffix(end) {
            return format!("{stem}Port");
        }
    }
    name
}

/// What the port does, for its KDoc.
fn does(sides: &[&Member]) -> String {
    let shape = sides[0].shape;
    let (first, second) = match sides[0].op {
        Op::Publish | Op::Subscribe => ("publishes (invoke)", "subscribes (a Flow)"),
        _ => match shape {
            Shape::Unary => ("calls (invoke)", "serves"),
            Shape::ClientStream => ("calls (invoke, a Flow of requests)", "serves"),
            Shape::ServerStream => ("calls (invoke, a Flow)", "serves"),
            Shape::BidiStream => ("calls (invoke, Flows both ways)", "serves"),
        },
    };
    let sender = matches!(sides[0].op, Op::Publish | Op::Call);
    match (sides.len(), sender) {
        (2, _) => format!("{first} and {}.", second.replace(" (a Flow)", "")),
        (_, true) => format!("{first}."),
        (_, false) => format!("{second}."),
    }
}

/// The arguments of the constructor of a port.
fn args(ctx: &Ctx, i: &Item, port: &str) -> Vec<String> {
    let (obj, u) = (&ctx.svc.kotlin_name, upper(&i.name));
    let mut a = vec!["link".to_string(), format!("codecs.{}", member(i))];
    if i.kind == "topic" {
        if i.delivery == "acknowledged" && port != "TopicSubscriber" {
            a.push(format!("{obj}.{u}_ACKNOWLEDGED"));
        }
    } else if !port.ends_with("Callee") {
        a.push(format!("{obj}.{u}_DEADLINE_MS.milliseconds"));
    }
    a
}

/// The port classes the file uses, once each, in the order of the items.
pub fn ports(ctx: &Ctx) -> Vec<String> {
    let ms = members(ctx.svc, ctx.opts.role).members;
    ctx.svc.items.iter().map(|i| port(&sides(&ms, i))).collect()
}

/// The text after "for": the roles the class has members for.
fn roles(role: Role) -> &'static str {
    match role {
        Role::Both => "both roles: the host and the device sides of one link",
        Role::Device => "the device side of one link",
        Role::Host => "the host side of one link",
    }
}

/// The service class.
pub fn class(ctx: &Ctx) -> String {
    let (s, obj) = (ctx.svc, &ctx.svc.kotlin_name);
    let (name, tp) = (service_name(s), type_params(ctx));
    let text =
        format!("The members of {}, each named after its proto method, for {}. Made by [{obj}.use].", s.full_name, roles(ctx.opts.role));
    let mut tags: Vec<String> =
        payloads(ctx).iter().zip(&tp).map(|(m, t)| format!("@param {t} the payload type {}", m.full_name)).collect();
    tags.push("@param link the link, borrowed".into());
    tags.push("@param codecs the Topic and Method values".into());
    let mut o = format!("{}\n", kdoc("", &text, &tags));
    o.push_str(&generic("public class ", &name, &bounded(&tp), "("));
    o.push_str("\n    link: Link,\n");
    o.push_str(&generic("    codecs: ", &codecs_name(s), &tp, ","));
    o.push_str("\n) {\n");
    let ms = members(s, ctx.opts.role).members;
    let mut props = vec![];
    for (i, port) in s.items.iter().zip(ports(ctx)) {
        let ty = &sides(&ms, i);
        let types = property_types(i);
        let lead = generic(&format!("    public val {}: ", member(i)), &port, &types, " =");
        props.push(with_doc(&format!("{}: {}", i.proto_name, does(ty)), &assign(&lead, &port, &args(ctx, i, &port), false)[4..]));
    }
    o.push_str(&props.join("\n\n"));
    p(&mut o, "\n}");
    o
}
