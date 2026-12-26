//! Target kotlin: one file per service, NAME.kt: an object with the table (ids, channels, digests, sizes, the
//! LinkConfig function) and a generic class that holds the Topic and Method values over codecs the user gives.

use super::kotlin_table::{config, constants};
use super::{Ctx, codec_msgs, line as p, words};
use crate::model::Item;
use crate::model::kotlin::{codec_param, member as member_name, type_param};
use crate::names::upper;

/// Text for a KDoc: a comment end or start inside it would break the comment.
fn doc(s: &str) -> String {
    s.replace("*/", "* /").replace("/*", "/ *")
}

/// The KDoc text of an item: kind, direction, channel, delivery, the first sentence of its comment.
pub fn describe(i: &Item) -> String {
    let kind = if i.kind == "topic" { "Topic" } else { "Call" };
    let d = if i.delivery == "acknowledged" { "acknowledged" } else { "best effort" };
    let mut t = format!("{kind} {}: {}, channel {}, {d}.", i.proto_name, words(&i.direction), i.channel);
    if !i.doc.is_empty() {
        t = format!("{t} {}", doc(&i.doc));
    }
    if i.kind == "call" && !i.idempotent {
        t.push_str(" Not idempotent: do not retry above Link.");
    }
    t
}

/// The text wrapped into lines of at most 100 characters.
fn wrap(text: &str) -> Vec<String> {
    let mut lines: Vec<String> = vec![];
    for w in text.split_whitespace() {
        match lines.last_mut() {
            Some(l) if l.len() + 1 + w.len() <= 100 => *l = format!("{l} {w}"),
            _ => lines.push(w.to_string()),
        }
    }
    lines
}

/// A KDoc comment: on one line when it fits, else a block. The extra lines (tags) follow a blank line.
pub fn kdoc(indent: &str, text: &str, tags: &[String]) -> String {
    let lines = wrap(text);
    if lines.len() == 1 && tags.is_empty() {
        return format!("{indent}/** {} */", lines[0]);
    }
    let blank = if tags.is_empty() { vec![] } else { vec![String::new()] };
    let body: Vec<String> =
        lines.into_iter().chain(blank).chain(tags.iter().cloned()).map(|l| format!("{indent} * {l}").trim_end().to_string()).collect();
    format!("{indent}/**\n{}\n{indent} */", body.join("\n"))
}

/// A member with its KDoc, indented by one level.
pub fn member(docs: &str, decl: &str) -> String {
    format!("{}\n    {decl}", kdoc("    ", docs, &[]))
}

/// A declaration `lead callee(args)`: on one line when it fits, else the call on the next line, else one argument per line.
fn assign(lead: &str, callee: &str, args: &[String]) -> String {
    let one = format!("    {lead} {callee}({})", args.join(", "));
    let two = format!("        {callee}({})", args.join(", "));
    if one.len() <= 110 {
        one
    } else if two.len() <= 110 {
        format!("    {lead}\n{two}")
    } else {
        let a: Vec<String> = args.iter().map(|a| format!("            {a},")).collect();
        format!("    {lead}\n        {callee}(\n{}\n        )", a.join("\n"))
    }
}

/// The codecs class: type parameters and constructor parameters per payload type, a Topic or Method per item.
fn codecs(ctx: &Ctx, obj: &str) -> String {
    let (s, msgs) = (ctx.svc, codec_msgs(ctx.svc));
    let name = format!("{}Codecs", s.kotlin_name);
    let tp: Vec<String> = msgs.iter().map(|m| type_param(&m.full_name, &m.package)).collect();
    let text = format!(
        "The Topic and Method values of [{obj}] over the codecs of its payload types, which the caller gives: one [Codec] for each type (an adapter over protobuf-kotlin, or any other codec)."
    );
    let mut tags: Vec<String> = msgs.iter().zip(&tp).map(|(m, t)| format!("@param {t} the payload type {}", m.full_name)).collect();
    tags.extend(msgs.iter().map(|m| format!("@param {} the codec of {}", codec_param(&m.full_name, &m.package), m.full_name)));
    let mut o = format!("{}\n", kdoc("", &text, &tags));
    let bounds: Vec<String> = tp.iter().map(|t| format!("{t} : Any")).collect();
    o.push_str(&format!("public class {name}<{}>(\n", bounds.join(", ")));
    for (m, t) in msgs.iter().zip(&tp) {
        o.push_str(&format!("    {}: Codec<{t}>,\n", codec_param(&m.full_name, &m.package)));
    }
    o.push_str(") {\n");
    let ty = |m: &crate::model::MessageRef| type_param(&m.full_name, &m.package);
    let mut members = vec![];
    for i in &s.items {
        let (u, val) = (upper(&i.name), member_name(i));
        let mut args = vec![format!("{obj}.{u}_ID"), format!("{obj}.{u}_CHANNEL"), codec_param(&i.input.full_name, &i.input.package)];
        if i.kind == "topic" {
            members.push(member(
                &format!("Topic {}: id {}, channel {}.", i.proto_name, i.id, i.channel),
                &assign(&format!("public val {val}: Topic<{}> =", ty(&i.input)), "Topic", &args)[4..],
            ));
        } else {
            args.push(codec_param(&i.output.full_name, &i.output.package));
            let lead = format!("public val {val}: Method<{}, {}> =", ty(&i.input), ty(&i.output));
            members.push(member(
                &format!("Method {}: id {}, channel {}.", i.proto_name, i.id, i.channel),
                &assign(&lead, "Method", &args)[4..],
            ));
        }
    }
    o.push_str(&members.join("\n\n"));
    o + "\n}\n"
}

/// The text of NAME.kt.
pub fn file(ctx: &Ctx) -> String {
    let s = ctx.svc;
    let obj = &s.kotlin_name;
    let mut o = String::new();
    p(&mut o, format!("// GENERATED by protoc-gen-link. DO NOT EDIT. Source: {}", s.file));
    p(&mut o, format!("package {}\n", s.kotlin_package));
    if !s.items.is_empty() {
        p(&mut o, "import dev.tpp.link.Codec");
    }
    for (kind, class) in [("call", "Method"), ("topic", "Topic")] {
        if s.items.iter().any(|i| i.kind == kind) {
            p(&mut o, format!("import dev.tpp.link.{class}"));
        }
    }
    p(&mut o, "import dev.tpp.link.core.LinkConfig\n");
    let about = if s.doc.is_empty() { String::new() } else { format!(" {}", doc(&s.doc)) };
    let text = format!("The Link table of {}: ids, channels, digests and sizes.{about}", s.full_name);
    p(&mut o, format!("{}\npublic object {obj} {{", kdoc("", &text, &[])));
    let mut members = constants(ctx);
    members.push(config());
    p(&mut o, members.join("\n\n"));
    p(&mut o, "}");
    if !s.items.is_empty() {
        o.push('\n');
        o.push_str(&codecs(ctx, obj));
    }
    o
}
