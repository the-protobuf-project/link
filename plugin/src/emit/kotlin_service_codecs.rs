//! The codecs class of a service under api=service: one Topic or descriptor value for every method, streams included.

use super::kotlin::{kdoc, member as with_doc};
use super::kotlin_service_fmt::{assign, bounded, codecs_name, generic};
use super::{Ctx, size_msgs};
use crate::model::kotlin::{codec_param, member, type_param};
use crate::model::{Item, MessageRef, Shape};
use crate::names::upper;

/// The payload types of a service, once each: every request and every reply that is sent.
pub fn payloads<'a>(ctx: &Ctx<'a>) -> Vec<&'a MessageRef> {
    size_msgs(ctx.svc)
}

/// The type parameters of the classes of a service: one for each payload type.
pub fn type_params(ctx: &Ctx) -> Vec<String> {
    payloads(ctx).iter().map(|m| type_param(&m.full_name, &m.package)).collect()
}

/// The descriptor class of the runtime for an item.
pub fn descriptor(i: &Item) -> &'static str {
    match (i.kind.as_str(), i.shape) {
        ("topic", _) => "Topic",
        (_, Shape::Unary) => "Method",
        (_, Shape::ClientStream) => "ClientStreamMethod",
        (_, Shape::ServerStream) => "ServerStreamMethod",
        (_, Shape::BidiStream) => "BidiStreamMethod",
    }
}

/// The payload types of the port of an item: the request, and the reply of everything but a topic.
pub fn property_types(i: &Item) -> Vec<String> {
    let ty = |m: &MessageRef| type_param(&m.full_name, &m.package);
    if i.kind == "topic" { vec![ty(&i.input)] } else { vec![ty(&i.input), ty(&i.output)] }
}

fn kind_word(i: &Item) -> &'static str {
    if i.kind == "call" { "Method" } else { i.label() }
}

/// The codecs class: a constructor parameter for the codec of every payload type, a Topic or descriptor for every method.
pub fn class(ctx: &Ctx) -> String {
    let (s, obj) = (ctx.svc, &ctx.svc.kotlin_name);
    let (msgs, tp) = (payloads(ctx), type_params(ctx));
    let ty = |m: &MessageRef| type_param(&m.full_name, &m.package);
    let text = format!(
        "The Topic and Method values of [{obj}] over the codecs of its payload types, which the caller gives: one [Codec] for each type (an adapter over protobuf-kotlin, or any other codec)."
    );
    let mut tags: Vec<String> = msgs.iter().zip(&tp).map(|(m, t)| format!("@param {t} the payload type {}", m.full_name)).collect();
    tags.extend(msgs.iter().map(|m| format!("@param {} the codec of {}", codec_param(&m.full_name, &m.package), m.full_name)));
    let mut o = format!("{}\n", kdoc("", &text, &tags));
    o.push_str(&generic("public class ", &codecs_name(s), &bounded(&tp), "("));
    o.push('\n');
    for m in &msgs {
        o.push_str(&format!("    {}: Codec<{}>,\n", codec_param(&m.full_name, &m.package), ty(m)));
    }
    o.push_str(") {\n");
    let mut members = vec![];
    for i in &s.items {
        let (u, val) = (upper(&i.name), member(i));
        let mut args = vec![format!("{obj}.{u}_ID"), format!("{obj}.{u}_CHANNEL"), codec_param(&i.input.full_name, &i.input.package)];
        if i.kind != "topic" {
            args.push(codec_param(&i.output.full_name, &i.output.package));
        }
        let class = descriptor(i);
        let lead = generic(&format!("    public val {val}: "), class, &property_types(i), " =");
        let docs = format!("{} {}: id {}, channel {}.", kind_word(i), i.proto_name, i.id, i.channel);
        members.push(with_doc(&docs, &assign(&lead, class, &args, true)[4..]));
    }
    o.push_str(&members.join("\n\n"));
    o + "\n}\n"
}
