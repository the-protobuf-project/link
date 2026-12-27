//! The service class of NAME.service.hpp (generator.md 12.6): Use, status, Fits, kHandlersNeeded and one accessor for every method,
//! of the port class that the role gives it (TopicPublisher, UnaryCaller, ..., or TopicPort, UnaryPort, ... for role=both).

use super::cpp_service::{doc, largest, largest_reply, streaming};
use super::{Ctx, line as p};
use crate::model::Item;
use crate::model::members::{Member, Op, members};
use crate::names::cpp_type;
use crate::opts::Role;

/// The longest line that the generated header has, as in the hand-written headers of the runtime.
const COLUMNS: usize = 160;

/// The port class of an item: the class of its side, or the class of both sides (TopicPort, UnaryPort, ...).
fn port(sides: &[&Member]) -> String {
    let name = sides[0].port();
    if sides.len() == 1 {
        return name;
    }
    let stem = ["Publisher", "Subscriber", "Caller", "Callee"].iter().find_map(|e| name.strip_suffix(e));
    format!("{}Port", stem.unwrap_or(&name))
}

/// The operation of a member as the port spells it.
fn op(m: &Member) -> &'static str {
    match m.op {
        Op::Publish => "Send",
        Op::Subscribe => "Subscribe",
        Op::Call => "Call",
        Op::Serve => "Serve",
    }
}

/// The side that sends the item: the device when it goes from device to host.
fn sender(i: &Item) -> &'static str {
    if i.direction == "device_to_host" { "device" } else { "host" }
}

/// What the accessor of an item does, for its comment: "Send on the device, Subscribe on the host" for both sides.
fn does(i: &Item, sides: &[&Member], role: Role) -> String {
    let noun = i.label().to_lowercase();
    let what = if sides.len() == 2 {
        let other = if sender(i) == "device" { "host" } else { "device" };
        format!("{} on the {}, {} on the {other}", op(sides[0]), sender(i), op(sides[1]))
    } else {
        format!("{} ({} side)", op(sides[0]), format!("{role:?}").to_lowercase())
    };
    format!("The {noun} {}: {what}.", i.proto_name)
}

/// The text of one accessor.
fn accessor(i: &Item, sides: &[&Member], role: Role) -> String {
    let (n, port) = (&i.proto_name, port(sides));
    let args = if i.kind == "topic" {
        cpp_type(&i.input.full_name, &i.input.package)
    } else {
        format!("{}, {}", cpp_type(&i.input.full_name, &i.input.package), cpp_type(&i.output.full_name, &i.output.package))
    };
    let deadline = !(i.kind == "topic" || port.ends_with("Callee"));
    let give = if deadline { format!("{{bound_, k{n}, k{n}Deadline}}") } else { format!("{{bound_, k{n}}}") };
    let head = format!("  tpp::link::{port}<{args}> {n}() const");
    let one = format!("{head} {{ return {give}; }}");
    let body = if one.len() <= COLUMNS { one } else { format!("{head} {{\n    return {give};\n  }}") };
    format!("{}{body}\n", doc("  ", &does(i, sides, role), &i.doc))
}

/// The members that take a handler entry, as "1 subscribe + 2 serve", and the ids they take, sorted.
fn handlers(ms: &[Member]) -> (String, Vec<&Member>) {
    let mut h: Vec<&Member> = ms.iter().filter(|m| m.handlers > 0).collect();
    h.sort_by_key(|m| m.id);
    let count = |o: Op| h.iter().filter(|m| m.op == o).count();
    let parts: Vec<String> = [(count(Op::Subscribe), "subscribe"), (count(Op::Serve), "serve")]
        .iter()
        .filter(|(n, _)| *n > 0)
        .map(|(n, w)| format!("{n} {w}"))
        .collect();
    (if parts.is_empty() { "no handler".into() } else { parts.join(" + ") }, h)
}

/// The sentence of kHandled: what Use takes handler entries for.
fn handled_what(h: &[&Member]) -> String {
    let (t, c) = (h.iter().filter(|m| m.op == Op::Subscribe).count(), h.iter().filter(|m| m.op == Op::Serve).count());
    let topics = if t == 1 { "the topic it subscribes" } else { "the topics it subscribes" };
    let calls = if c == 1 { "the method it serves" } else { "the methods it serves" };
    match (t, c) {
        (0, 0) => "none, this side has no handler".into(),
        (_, 0) => topics.into(),
        (0, _) => calls.into(),
        _ => format!("{topics} and {calls}"),
    }
}

/// The body of Fits: one term for each channel, then the sizes, wrapped at COLUMNS.
fn fits(ctx: &Ctx) -> String {
    let mut terms: Vec<String> = ctx.svc.items.iter().map(|i| format!("limits.channels > k{}.channel", i.proto_name)).collect();
    terms.push("limits.max_message >= kMaxMessage".into());
    terms.push("limits.stream_window >= kStreamWindowNeeded".into());
    let (mut lines, mut cur) = (vec![], String::from("    return"));
    for (n, t) in terms.iter().enumerate() {
        let tail = if n + 1 == terms.len() { ";" } else { " &&" };
        if cur.len() + t.len() + tail.len() + 1 > COLUMNS && cur.trim() != "return" {
            lines.push(std::mem::replace(&mut cur, "          ".into()));
        }
        cur += &format!(" {t}{tail}");
    }
    lines.push(cur);
    lines.join("\n")
}

/// The text of the service class; codecs is the name of its codecs struct.
pub fn class(ctx: &Ctx, codecs: &str) -> String {
    let (s, role, t) = (ctx.svc, ctx.opts.role, &ctx.model.table.cpp_namespace);
    let (n, ms) = (&s.proto_name, members(ctx.svc, ctx.opts.role));
    let (sum, h) = handlers(&ms.members);
    let mut o = doc("", &format!("The service {n} on a link that the caller owns."), &s.doc);
    p(&mut o, format!("class {n} {{\n public:"));
    p(&mut o, format!("  using Codecs = {codecs};  ///< The payload codecs: the encoders are CodecFor<T>, chosen at compile time."));
    o.push_str(&doc(
        "  ",
        "The largest payload of this service, in bytes. A member, so that two services of one namespace do not collide.",
        "",
    ));
    p(&mut o, format!("  static constexpr std::uint32_t kMaxMessage = {};", largest(ctx)));
    o.push_str(&doc(
        "  ",
        "The largest encoded reply of the methods this role serves with one reply (unary and request stream), in bytes; 0 when it serves none.",
        "An application may size Limits::scratch by it: a reply is encoded into that buffer before the core takes it, or the layer keeps it.",
    ));
    p(&mut o, format!("  static constexpr std::uint32_t kMaxReplySize = {};", largest_reply(ctx)));
    let window = u32::from(s.items.iter().any(Item::streams));
    o.push_str(&doc("  ", &format!("The stream window that this service needs: {}.", streaming(ctx)), ""));
    p(&mut o, format!("  static constexpr std::uint32_t kStreamWindowNeeded = {window};"));
    let r = format!("{role:?}").to_lowercase();
    let need = format!(
        "Handler table entries this service takes on the link: role={r}, {sum}. The retired ids are counted once, in the table unit."
    );
    o.push_str(&doc("  ", &need, ""));
    p(&mut o, format!("  static constexpr std::uint32_t kHandlersNeeded = {};", ms.handlers_needed));
    o.push_str(&doc("  ", "True when limits are enough for this service: channels, max_message and stream_window (the handlers: kHandlersNeeded of the table unit).", ""));
    p(&mut o, format!("  static constexpr bool Fits(const tpp::link::Limits& limits) {{\n{}\n  }}", fits(ctx)));
    let bind = |l: &str| format!("{n}(tpp::link::Bind({l}, {t}::kNames, {t}::kSchemaDigest, kHandled, {t}::kRetired))");
    o.push_str(&doc("  ", "Borrows link (a Link<Limits>, or *connection). Refuses a link of another table, and takes the handler entries of the service and the retired ids: see status().", ""));
    p(&mut o, format!("  [[nodiscard]] static {n} Use(tpp::link::LinkBase& link, const Codecs&) {{\n    return {};\n  }}", bind("&link")));
    o.push_str(&doc("  ", "Borrows the link of a Connection, or of another handle with operator->; BadState when it is closed.", ""));
    p(&mut o, "  template <tpp::link::LinkHandle Handle>");
    p(
        &mut o,
        format!("  [[nodiscard]] static {n} Use(const Handle& link, const Codecs&) {{\n    return {};\n  }}", bind("link.operator->()")),
    );
    o.push_str(&doc(
        "  ",
        "Ok, or why Use failed (the table of the link, the handler table, a second Use); every member then answers it.",
        "",
    ));
    p(&mut o, "  tpp::link::Status status() const { return bound_.status; }");
    for i in &s.items {
        let sides: Vec<&Member> = ms.members.iter().filter(|m| m.id == i.id).collect();
        o.push_str(&accessor(i, &sides, role));
    }
    p(&mut o, "\n private:");
    o.push_str(&doc("  ", "The service of a binding.", ""));
    p(&mut o, format!("  explicit {n}(tpp::link::Binding bound) : bound_(bound) {{}}"));
    o.push_str(&doc("  ", &format!("The ids that Use takes handler entries for: {}.", handled_what(&h)), ""));
    let ids: Vec<String> = h.iter().map(|m| format!("k{}.id", m.proto_name)).collect();
    p(&mut o, format!("  static constexpr std::array<std::uint32_t, {}> kHandled{{{}}};", h.len(), ids.join(", ")));
    p(&mut o, "  tpp::link::Binding bound_;  ///< The link and the result of Use.\n};");
    o
}
