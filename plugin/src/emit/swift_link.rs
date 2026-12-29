//! Target swift, the namespace of a service (the constants and the factory) and its codecs type.

use super::kotlin_service::largest;
use super::kotlin_service_codecs::{descriptor, property_types};
use super::swift::{about, clause, decl, doc, member, params, ty};
use super::{Ctx, size_msgs};
use crate::model::Item;
use crate::model::kotlin::codec_param;
use crate::model::swift::{codecs_name, link_name, member as name, service_name};

/// The Swift constants of an item: id, channel, and the deadline of a call or a stream, or the flag of an acknowledged topic.
fn constants(i: &Item) -> Vec<String> {
    let m = name(i);
    let mut v = vec![
        member(&about(i), &format!("public static let {m}ID: UInt16 = {}", i.id)),
        member(&format!("The channel of {}.", i.proto_name), &format!("public static let {m}Channel: UInt8 = {}", i.channel)),
    ];
    if i.kind != "topic" {
        let whole = if i.streams() { ": the whole call, the stream included" } else { "" };
        v.push(member(
            &format!("The default deadline of {}{whole}.", i.proto_name),
            &format!("public static let {m}Deadline: Swift::Duration = .milliseconds({})", i.deadline_ms),
        ));
    } else if i.delivery == "acknowledged" {
        v.push(member(
            &format!("{} is acknowledged: its port publishes with this by default.", i.proto_name),
            &format!("public static let {m}Acknowledged: Bool = true"),
        ));
    }
    v
}

/// The namespace: the largest payloads, the stream window, the constants of every item, and the factory.
pub fn namespace(ctx: &Ctx) -> String {
    let (s, ns) = (ctx.svc, link_name(ctx.svc));
    let window = u32::from(s.items.iter().any(Item::streams));
    let about_s = if s.doc.is_empty() { String::new() } else { format!(" {}", s.doc) };
    let mut v = vec![
        member(
            "The largest payload the host sends, in bytes.",
            &format!("public static let hostToDeviceMaxSize = {}", largest(&s.items, "host_to_device")),
        ),
        member(
            "The largest payload the device sends, in bytes.",
            &format!("public static let deviceToHostMaxSize = {}", largest(&s.items, "device_to_host")),
        ),
        member(
            "1 when a live method of this service streams, else 0; the table unit takes the largest.",
            &format!("public static let streamWindowNeeded = {window}"),
        ),
    ];
    s.items.iter().for_each(|i| v.extend(constants(i)));
    v.push(factory(ctx));
    let text = format!("The Link table of {}: ids, channels, deadlines and sizes.{about_s}", s.full_name);
    format!("{}\npublic enum {ns} {{\n{}\n}}\n\n", doc("", &text, &[]), v.join("\n\n"))
}

/// The factory: checks the table of the link and makes the service type.
fn factory(ctx: &Ctx) -> String {
    let (s, tp) = (ctx.svc, params(ctx));
    let table = crate::model::swift::table_name(ctx.model);
    let text =
        format!("The service object of {} over `link`, which it borrows: it never closes it and sends nothing by itself.", s.full_name);
    let tags = [
        format!("- Parameter link: a link made with `{table}.config`"),
        "- Parameter codecs: the descriptors over the codecs of the caller".to_string(),
        "- Throws: `LinkError.configuration` when `link` was not made with the table of this run".to_string(),
    ];
    let head = clause("    public static func use", &tp);
    let params = ["_ link: any Link::Link".to_string(), format!("codecs: {}", ty(&codecs_name(s), &tp))];
    let tail = format!(" throws(Link::LinkError) -> {}", ty(&service_name(s), &tp));
    let body = format!("        try {table}.check(link)\n        return {}(link: link, codecs: codecs)\n    }}", service_name(s));
    format!("{}\n{}\n{body}", doc("    ", &text, &tags), decl(&head, &params, &tail))
}

/// The codecs type: a descriptor for every method, made over one codec for each payload type.
pub fn codecs(ctx: &Ctx) -> String {
    let (s, ns, tp) = (ctx.svc, link_name(ctx.svc), params(ctx));
    let msgs = size_msgs(s);
    let text = format!(
        "The descriptors of {ns} over the codecs of its payload types, which the caller gives: one `PayloadCodec` for each type. A new payload type adds a type parameter."
    );
    let mut o = format!("{}\n{}: Sendable {{\n", doc("", &text, &[]), clause(&format!("public struct {}", codecs_name(s)), &tp));
    let mut props = vec![];
    let mut inits = vec![];
    for i in &s.items {
        let (m, class) = (name(i), descriptor(i));
        let label = if i.kind == "call" { "Method" } else { i.label() };
        let kind = format!("{label} {}: id {}, channel {}.", i.proto_name, i.id, i.channel);
        props.push(member(&kind, &format!("public let {m}: {}", ty(&format!("Link::{class}"), &property_types(i)))));
        let cp = |x: &crate::model::MessageRef| codec_param(&x.full_name, &x.package);
        let ids = [format!("id: {ns}.{m}ID"), format!("channel: {ns}.{m}Channel")];
        let deadline = (i.kind != "topic").then(|| format!("deadline: {ns}.{m}Deadline"));
        let labels: [&str; 2] = match descriptor(i) {
            "Topic" => ["codec", ""],
            "Method" => ["request", "reply"],
            "ClientStreamMethod" => ["item", "reply"],
            "ServerStreamMethod" => ["request", "item"],
            _ => ["input", "output"],
        };
        let mut args: Vec<String> = ids.into_iter().chain(deadline).collect();
        args.push(format!("{}: {}", labels[0], cp(&i.input)));
        if i.kind != "topic" {
            args.push(format!("{}: {}", labels[1], cp(&i.output)));
        }
        let one = format!("        {m} = Link::{class}({})", args.join(", "));
        inits.push(if one.len() <= 110 {
            one
        } else {
            format!("        {m} = Link::{class}(\n            {}\n        )", args.join(",\n            "))
        });
    }
    o.push_str(&props.join("\n\n"));
    let params: Vec<String> =
        msgs.iter().zip(&tp).map(|(m, t)| format!("{}: any Link::PayloadCodec<{t}>", codec_param(&m.full_name, &m.package))).collect();
    let tags: Vec<String> =
        msgs.iter().map(|m| format!("- Parameter {}: the codec of {}", codec_param(&m.full_name, &m.package), m.full_name)).collect();
    let init_doc = doc("    ", "Makes the descriptors over the codecs of the caller.", &tags);
    let sig = if params.is_empty() {
        "    public init() {".to_string()
    } else {
        format!("    public init(\n        {}\n    ) {{", params.join(",\n        "))
    };
    o.push_str(&format!("\n\n{init_doc}\n{sig}\n{}\n    }}\n}}\n\n", inits.join("\n")));
    o
}
