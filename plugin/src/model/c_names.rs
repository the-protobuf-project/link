//! The C names of a service, for role=both: the flat header NAME.link.h (generator.md 7.2) and the service files NAME.service.h and
//! NAME.service.c (12.7), each a list of its own because one program includes one layer. The list follows the emitters in emit/c_header*.rs
//! and emit/c_service*.rs, and the private functions of the .c file count: they share the file with the public ones.

use super::clash::Written as W;
use super::members::{Op, members};
use super::{Item, Service, Shape};
use crate::emit::c_header::msg_name;
use crate::emit::size_msgs;
use crate::names::upper;
use crate::opts::Role;

/// The macros of the ids, the deadlines and the payload sizes that both layers write; calls says which items have a deadline.
fn macros<'a>(s: &'a Service, calls: fn(&Item) -> bool) -> Vec<W<'a>> {
    let pre = upper(&s.c_prefix);
    let mut v = vec![];
    for i in &s.items {
        v.push(W::method("", i, format!("{pre}_ID_{}", upper(&i.name)), "macro", "the id macro"));
    }
    for i in s.items.iter().filter(|i| calls(i)) {
        v.push(W::method("", i, format!("{pre}_{}_DEFAULT_DEADLINE_MS", upper(&i.name)), "macro", "the deadline macro"));
    }
    for m in size_msgs(s) {
        let n = upper(&msg_name(m));
        v.push(W::plugin("", format!("{pre}_{n}_MAX_SIZE"), "macro", format!("the size macro of {}", m.full_name)));
        v.push(W::plugin("", format!("{pre}_{n}_CODEC"), "macro", format!("the codec macro of {}", m.full_name)));
    }
    v
}

/// The names of NAME.link.h: wrappers for the unary items, the handlers struct, the codecs struct and the macros of the table.
pub fn flat(s: &Service) -> Vec<W<'_>> {
    let (cp, pre) = (&s.c_prefix, upper(&s.c_prefix));
    let mut v = vec![];
    for n in ["N", "CHANNELS_NEEDED", "NAMES_DIGEST", "SCHEMA_DIGEST"] {
        v.push(W::plugin("", format!("{pre}_{n}"), "macro", format!("the macro {pre}_{n} of the table")));
    }
    for (n, kind, what) in [
        ("prefix_digests", "variable", "the array of the prefix digests"),
        ("fill_config", "function", "the config function of the flat header"),
        ("codecs", "type", "the codecs type of the service"),
        ("handlers", "type", "the handlers type of the service"),
        ("on_message", "function", "the message dispatch function of the service"),
        ("on_request", "function", "the request dispatch function of the service"),
    ] {
        v.push(W::plugin("", format!("{cp}_{n}"), kind, what));
    }
    if s.items.iter().any(|i| i.kind == "call") {
        v.push(W::plugin("", format!("{cp}_call_ctx"), "type", "the call context type"));
    }
    let scope = format!("{cp}_handlers");
    for n in ["struct_size", "codecs", "user"] {
        v.push(W::plugin(&scope, n, "member", format!("the member {n} of the struct {scope}")));
    }
    v.extend(macros(s, |i| i.kind == "call"));
    for i in s.items.iter().filter(|i| !i.streams()) {
        let n = &i.name;
        if i.kind == "topic" {
            v.push(W::method("", i, format!("{cp}_publish_{n}"), "function", "the publisher"));
        } else {
            v.push(W::method("", i, format!("{cp}_call_{n}"), "function", "the caller"));
            v.push(W::method("", i, format!("{cp}_reply_{n}"), "function", "the answer function"));
        }
        v.push(W::method(&scope, i, n.clone(), "member", "the handler"));
    }
    v
}

/// The names of NAME.service.h and NAME.service.c.
pub fn service(s: &Service) -> Vec<W<'_>> {
    let (cp, pre) = (&s.c_prefix, upper(&s.c_prefix));
    let ms = members(s, Role::Both).members;
    let any = |f: &dyn Fn(&crate::model::members::Member) -> bool| ms.iter().any(f);
    let (serves, streams) = (any(&|m| m.op == Op::Serve), any(&|m| m.shape.streams()));
    let serve_stream = any(&|m| m.op == Op::Serve && m.shape.streams());
    let call_stream = any(&|m| m.op == Op::Call && m.shape.streams());
    let slots = any(&|m| m.op == Op::Call) || serve_stream;
    let req_items = |m: &crate::model::members::Member| matches!(m.shape, Shape::ClientStream | Shape::BidiStream);
    let rep_items = |m: &crate::model::members::Member| matches!(m.shape, Shape::ServerStream | Shape::BidiStream);
    let mut keep: Vec<(String, &'static str, &'static str)> = vec![
        (cp.clone(), "type", "the service type"),
        (format!("{cp}_codecs"), "type", "the codecs type of the service"),
        (format!("{cp}_attach"), "function", "the attach function of the service"),
        (format!("{cp}_use"), "function", "the use function of the service"),
        (format!("{cp}_on_message"), "function", "the message dispatch function of the service file"),
        (format!("{cp}_on_request"), "function", "the request dispatch function of the service file"),
        (format!("{cp}_ops"), "variable", "the hub operations of the service file"),
        (format!("{pre}_STREAM_WINDOW_NEEDED"), "macro", "the stream window macro of the service"),
    ];
    let mut when = |on: bool, names: &[(&str, &'static str, &'static str)]| {
        for (n, kind, what) in names.iter().filter(|_| on) {
            keep.push((n.replace('@', cp), kind, what));
        }
    };
    when(serves, &[("@_call_ctx", "type", "the call context type of the service")]);
    when(slots, &[("@_slot", "type", "the slot type of the service"), ("@_take", "function", "the slot function of the service file")]);
    when(any(&|m| m.op == Op::Call) || serves, &[("@_find", "function", "the slot search function of the service file")]);
    when(serve_stream, &[("@_ctx", "function", "the context function of the service file")]);
    // A service that serves a call keeps a reply that the core refuses: these follow PREFIX_keep of c_service_keep.rs and c_service_event.rs.
    when(
        serves,
        &[
            ("@_over", "function", "the over function of the kept replies"),
            ("@_waiting", "function", "the waiting function of the kept replies"),
            ("@_keep", "function", "the keep function of the kept replies"),
            ("@_offer", "function", "the offer function of the kept replies"),
            ("@_answer", "function", "the answer function of the kept replies"),
            ("@_step", "function", "the step function of the service file"),
            ("@_on_event", "function", "the event function of the service file"),
            ("@_owns", "function", "the owner function of the service file"),
        ],
    );
    when(call_stream, &[("@_stream_ready", "function", "the readiness function of the service file")]);
    when(
        any(&|m| (m.op == Op::Call && req_items(m)) || (m.op == Op::Serve && rep_items(m))),
        &[("@_encode", "function", "the encode function of the service file")],
    );
    when(any(&|m| m.op == Op::Serve && req_items(m)), &[("@_on_item", "function", "the item function of the service file")]);
    when(any(&|m| m.op == Op::Call && rep_items(m)), &[("@_on_ritem", "function", "the reply item function of the service file")]);
    when(streams || serves, &[("@_poll", "function", "the poll function of the service file")]);
    let readies = any(&|m| (m.op == Op::Serve && rep_items(m)) || (m.op == Op::Call && req_items(m)));
    when(readies, &[("@_ready", "function", "the ready function of the service file (the step of a sender that was refused)")]);
    when(readies && !serves, &[("@_on_event", "function", "the event function of the service file")]);
    let mut v: Vec<W> = keep.into_iter().map(|(n, k, w)| W::plugin("", n, k, w)).collect();
    if slots {
        v.push(W::plugin("", format!("{pre}_SLOTS"), "macro", "the slots macro of the service"));
    }
    if serves {
        v.push(W::plugin("", format!("{pre}_REPLY_MAX_SIZE"), "macro", "the reply size macro of the service"));
        for n in ["END", "FAILED", "ENDED"] {
            v.push(W::plugin("", format!("{pre}_STEP_{n}"), "macro", "a step macro of the service file"));
        }
    }
    v.extend(macros(s, |i| i.kind != "topic"));
    for m in &ms {
        let i = s.items.iter().find(|i| i.id == m.id).expect("a member has its item");
        v.extend(member(cp, i, m));
    }
    v
}

/// The names of NAME.service.h and NAME.service.c that sit at file level, as plain text: what the check of the clashes knows.
pub fn file_names(s: &Service) -> Vec<String> {
    service(s).into_iter().filter(|w| w.scope.is_empty()).map(|w| w.name).collect()
}

/// The functions and types of one member.
fn member<'a>(cp: &str, i: &'a Item, m: &crate::model::members::Member) -> Vec<W<'a>> {
    let n = &i.name;
    let f = |name: String, what: &str| W::method("", i, name, "function", what);
    let stream = m.shape.streams();
    match m.op {
        Op::Publish => vec![f(format!("{cp}_{n}"), "the publisher")],
        Op::Subscribe => vec![f(format!("{cp}_on_{n}"), "the subscriber")],
        Op::Call => {
            let mut v = vec![f(format!("{cp}_{n}"), "the caller"), f(format!("{cp}_done_{n}"), "the done callback of the caller")];
            if matches!(m.shape, Shape::ClientStream | Shape::BidiStream) {
                v.push(f(format!("{cp}_put_{n}"), "the put function"));
                v.push(f(format!("{cp}_end_{n}"), "the end function"));
            }
            v.push(f(format!("{cp}_cancel_{n}"), "the cancel function"));
            v
        }
        Op::Serve => {
            let mut v = vec![f(format!("{cp}_serve_{n}"), "the serve function")];
            if stream {
                v.push(W::method("", i, format!("{cp}_{n}_steps"), "type", "the steps type"));
                v.push(f(format!("{cp}_step_{n}"), "the step function of the service file"));
            }
            if matches!(m.shape, Shape::ServerStream | Shape::BidiStream) {
                for w in ["send", "finish", "fail"] {
                    v.push(f(format!("{cp}_{w}_{n}"), &format!("the {w} function")));
                }
            } else {
                v.push(f(format!("{cp}_reply_{n}"), "the answer function"));
            }
            v
        }
    }
}
