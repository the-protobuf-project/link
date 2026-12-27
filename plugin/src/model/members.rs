//! The members of a service for one role (generator.md 12.4): what the side that this file is for can do with each method. The
//! emitters of the service API (C, C++ and Kotlin) read this list and nothing else of the model: the ids, sizes, deadlines and
//! handler counts are decided here once.

use super::{Item, Service, Shape};
use crate::opts::Role;

/// The operation of a side on a method: the side that sends a topic publishes it and the other subscribes; the side that
/// starts a call (or a stream) calls and the other serves it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Op {
    /// Sends a topic.
    Publish,
    /// Receives a topic: takes a handler table entry.
    Subscribe,
    /// Starts a call or a stream.
    Call,
    /// Answers a call or a stream: takes a handler table entry.
    Serve,
}

/// One operation on one method, with everything an emitter writes for it.
#[derive(Clone, Debug, PartialEq)]
pub struct Member {
    /// What the side does.
    pub op: Op,
    /// The shape of the method.
    pub shape: Shape,
    /// The kind word of the lock entry: topic, call, client_stream, server_stream or bidi_stream.
    pub kind: String,
    /// Message id.
    pub id: u32,
    /// Channel 1..15.
    pub channel: u64,
    /// Method full name.
    pub full_name: String,
    /// Method name as written in the proto.
    pub proto_name: String,
    /// snake_case method name.
    pub name: String,
    /// host_to_device or device_to_host: who publishes or calls.
    pub direction: String,
    /// best_effort or acknowledged.
    pub delivery: String,
    /// Default deadline in ms of a call or a stream, the whole call; None for a topic, which has none.
    pub deadline_ms: Option<u64>,
    /// Proto full name of the request (of each request item of a stream).
    pub request: String,
    /// Largest encoded size of the request or of one request item, in bytes.
    pub request_size: u64,
    /// Proto full name of the reply (of each reply item of a stream; the declared reply of a topic).
    pub reply: String,
    /// Largest encoded size of the reply or of one reply item; 0 for a topic, which has no reply on the wire.
    pub reply_size: u64,
    /// Entries of the handler table this member takes on the link: 1 for Subscribe and Serve, else 0 (kHandlersNeeded).
    pub handlers: u32,
}

impl Member {
    /// The name of the port type for this member: TopicPublisher, TopicSubscriber, UnaryCaller, UnaryCallee, ClientStreamCaller,
    /// ClientStreamCallee, ServerStreamCaller, ServerStreamCallee, BidiStreamCaller or BidiStreamCallee (generator.md 12.6).
    pub fn port(&self) -> String {
        let shape = match (self.shape, self.op) {
            (Shape::Unary, Op::Publish) => return "TopicPublisher".into(),
            (Shape::Unary, Op::Subscribe) => return "TopicSubscriber".into(),
            (Shape::Unary, _) => "Unary",
            (Shape::ClientStream, _) => "ClientStream",
            (Shape::ServerStream, _) => "ServerStream",
            (Shape::BidiStream, _) => "BidiStream",
        };
        format!("{shape}{}", if self.op == Op::Call { "Caller" } else { "Callee" })
    }
}

/// The members of one service for one role, and what the service needs on the link.
#[derive(Clone, Debug, PartialEq)]
pub struct ServiceMembers {
    /// Service full name.
    pub service: String,
    /// The role these members are for.
    pub role: Role,
    /// The members in the order of the items; with role both an item has two, the sending side first.
    pub members: Vec<Member>,
    /// Handler table entries the service takes (kHandlersNeeded): the sum of the handlers of its members. The retired ids are not
    /// in it: the table unit counts them once for the link.
    pub handlers_needed: u32,
    /// 1 when a live method of the service streams, else 0 (STREAM_WINDOW_NEEDED of the service).
    pub stream_window_needed: u32,
}

fn member(i: &Item, op: Op) -> Member {
    let topic = i.kind == "topic";
    Member {
        op,
        shape: i.shape,
        kind: i.kind.clone(),
        id: i.id,
        channel: i.channel,
        full_name: i.full_name.clone(),
        proto_name: i.proto_name.clone(),
        name: i.name.clone(),
        direction: i.direction.clone(),
        delivery: i.delivery.clone(),
        deadline_ms: (!topic).then_some(i.deadline_ms),
        request: i.input.full_name.clone(),
        request_size: i.input.max_size,
        reply: i.output.full_name.clone(),
        reply_size: if topic { 0 } else { i.output.max_size },
        handlers: u32::from(matches!(op, Op::Subscribe | Op::Serve)),
    }
}

/// The members of a service for a role: the operations of generator.md 12.4. A side that does not take part in a method has no
/// member for it.
pub fn members(s: &Service, role: Role) -> ServiceMembers {
    let mut v = vec![];
    for i in &s.items {
        let topic = i.kind == "topic";
        let from_device = i.direction == "device_to_host";
        let (send, recv) = if topic { (Op::Publish, Op::Subscribe) } else { (Op::Call, Op::Serve) };
        // The side that sends is the device when the item goes from device to host, else the host.
        let sends = role == Role::Both || (role == Role::Device) == from_device;
        let receives = role == Role::Both || (role == Role::Device) != from_device;
        v.extend(sends.then(|| member(i, send)));
        v.extend(receives.then(|| member(i, recv)));
    }
    ServiceMembers {
        service: s.full_name.clone(),
        role,
        handlers_needed: v.iter().map(|m| m.handlers).sum(),
        stream_window_needed: u32::from(s.items.iter().any(Item::streams)),
        members: v,
    }
}

impl ServiceMembers {
    /// The members as text, one line each, for a snapshot: the same list always gives the same text.
    pub fn text(&self) -> String {
        let role = format!("{:?}", self.role).to_lowercase();
        let mut o = format!(
            "service {} role {role}: handlers {}, stream_window {}\n",
            self.service, self.handlers_needed, self.stream_window_needed
        );
        for m in &self.members {
            let deadline = m.deadline_ms.map_or("-".to_string(), |d| d.to_string());
            o += &format!(
                "  {} {} id {} channel {} {} {}: request {} {} bytes, reply {} {} bytes, deadline {deadline}, handlers {}\n",
                m.port(),
                m.proto_name,
                m.id,
                m.channel,
                m.direction,
                m.delivery,
                m.request,
                m.request_size,
                m.reply,
                m.reply_size,
                m.handlers
            );
        }
        o
    }
}
