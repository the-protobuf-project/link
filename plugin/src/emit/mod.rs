//! The emitters, one per target: c, cpp, contract, kotlin, go and rust. They only spell names; the Model decided everything else.

pub mod c_header;
pub mod c_header_calls;
pub mod c_service;
pub mod c_service_calls;
pub mod c_service_event;
pub mod c_service_head;
mod c_service_keep;
mod c_service_ready;
pub mod c_service_route;
pub mod c_service_serve;
pub mod c_service_sig;
pub mod c_service_sig_call;
pub mod c_service_source;
mod c_service_step;
pub mod c_service_types;
pub mod c_source;
pub mod contract;
pub mod cpp;
pub mod cpp_service;
pub mod cpp_service_class;
pub mod go_service;
pub mod go_service_fmt;
pub mod go_service_port;
pub mod kotlin;
pub mod kotlin_service;
pub mod kotlin_service_class;
pub mod kotlin_service_codecs;
pub mod kotlin_service_fmt;
pub mod kotlin_table;
pub mod nanopb_options;
pub mod rust_service;
pub mod rust_service_fmt;
pub mod rust_service_lines;
pub mod rust_service_port;
pub mod swift;
pub mod swift_link;
pub mod swift_ports;
pub mod table_c;
pub mod table_cpp;
pub mod table_go;
pub mod table_kotlin;
pub mod table_rust;
pub mod table_swift;

use crate::model::{Item, MessageRef, Service};
use crate::opts::{Opts, Role};

/// What an emitter needs for one service.
pub struct Ctx<'a> {
    /// The whole model.
    pub model: &'a crate::model::Model,
    /// The service being written.
    pub svc: &'a Service,
    /// Output path stem, e.g. acme/thermo/v1/thermo.
    pub stem: &'a str,
    /// The parameters.
    pub opts: &'a Opts,
}

/// Appends a line.
pub fn line(s: &mut String, t: impl AsRef<str>) {
    s.push_str(t.as_ref());
    s.push('\n');
}

/// The u32 of a digest as a C literal.
pub fn lit(v: u32) -> String {
    format!("0x{v:08x}u")
}

/// True when the item is sent by the device.
pub fn from_device(i: &Item) -> bool {
    i.direction == "device_to_host"
}

/// True when this role sends the item (publishes it or makes the call).
pub fn sends(role: Role, i: &Item) -> bool {
    role == Role::Both || (role == Role::Device) == from_device(i)
}

/// True when this role receives the item (handles it).
pub fn receives(role: Role, i: &Item) -> bool {
    role == Role::Both || (role == Role::Device) != from_device(i)
}

/// The topics and calls of a service: what the flat output writes functions and handlers for. A stream item gets only its id and
/// the sizes of its payloads (generator.md 12.3: the flat layer has no stream wrapper; the service API has).
pub fn unary(svc: &Service) -> impl Iterator<Item = &Item> {
    svc.items.iter().filter(|i| !i.streams())
}

fn msgs<'a>(items: impl Iterator<Item = &'a Item>, replies: fn(&Item) -> bool) -> Vec<&'a MessageRef> {
    let mut v: Vec<&MessageRef> = vec![];
    for i in items {
        for m in [Some(&i.input), replies(i).then_some(&i.output)].into_iter().flatten() {
            if !v.iter().any(|x| x.full_name == m.full_name) {
                v.push(m);
            }
        }
    }
    v
}

/// The payload messages that need a codec, once each: the input of every topic and call and the output of every call.
pub fn codec_msgs(svc: &Service) -> Vec<&MessageRef> {
    msgs(unary(svc), |i| i.kind == "call")
}

/// The payload messages that have a size constant, once each: those of codec_msgs, and the request and reply of every stream.
pub fn size_msgs(svc: &Service) -> Vec<&MessageRef> {
    msgs(svc.items.iter(), |i| i.kind != "topic")
}

/// The header that declares the payload types of a file: c_include, else foo/bar.proto becomes foo/bar.pb.h.
pub fn payload_header(opts: &Opts, file: &str) -> String {
    match opts.c_include.iter().find(|(p, _)| p == file) {
        Some((_, h)) => h.clone(),
        None => format!("{}.pb.h", file.strip_suffix(".proto").unwrap_or(file)),
    }
}

/// The sorted, distinct payload headers of a service.
pub fn headers(ctx: &Ctx) -> Vec<String> {
    let mut h: Vec<String> = codec_msgs(ctx.svc).iter().map(|m| payload_header(ctx.opts, &m.file)).collect();
    h.sort();
    h.dedup();
    h
}

/// "device to host" style words of a direction.
pub fn words(direction: &str) -> String {
    direction.replace('_', " ")
}
