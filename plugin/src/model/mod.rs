//! The resolved Model (generator.md section 3): every default and every check lives here.

mod build;
mod c_names;
mod candidates;
mod clash;
pub mod cpp_names;
pub mod go;
mod hints;
pub mod kotlin;
pub mod members;
mod other_names;
pub mod schema;
pub mod services;
pub mod sizes;
pub mod table;
mod unit_names;

pub use build::build;
pub use c_names::file_names as c_service_file_names;

use crate::digest::Digest;
use crate::lock::Entry;

/// A payload type of an item.
#[derive(Clone, Debug)]
pub struct MessageRef {
    /// Proto full name.
    pub full_name: String,
    /// Declaring file.
    pub file: String,
    /// Package of that file.
    pub package: String,
    /// Largest encoded size in bytes.
    pub max_size: u64,
    /// True when the size cannot vary.
    pub fixed: bool,
}

/// The shape of a method: how many messages travel each way (generator.md 12.3). The two flags of the method decide it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Shape {
    /// One request, one reply (a call), or one message and no reply (a topic).
    Unary,
    /// The caller streams items, one reply.
    ClientStream,
    /// One request, a stream of reply items.
    ServerStream,
    /// Items both ways.
    BidiStream,
}

impl Shape {
    /// The shape of a method from its client_streaming and server_streaming flags.
    pub fn of(client: bool, server: bool) -> Shape {
        match (client, server) {
            (false, false) => Shape::Unary,
            (true, false) => Shape::ClientStream,
            (false, true) => Shape::ServerStream,
            (true, true) => Shape::BidiStream,
        }
    }
    /// The word of the shape: unary, client_stream, server_stream or bidi_stream. For a stream it is also the kind word of the
    /// lock entry and of the contract.
    pub fn word(self) -> &'static str {
        match self {
            Shape::Unary => "unary",
            Shape::ClientStream => "client_stream",
            Shape::ServerStream => "server_stream",
            Shape::BidiStream => "bidi_stream",
        }
    }
    /// True for the three stream shapes.
    pub fn streams(self) -> bool {
        self != Shape::Unary
    }
}

/// One live method of the table.
#[derive(Clone, Debug)]
pub struct Item {
    /// Table position, from 1.
    pub position: u32,
    /// Message id.
    pub id: u32,
    /// topic, call, client_stream, server_stream or bidi_stream: the kind word of the lock entry.
    pub kind: String,
    /// The shape of the method; a stream shape is also the kind.
    pub shape: Shape,
    /// Method full name.
    pub full_name: String,
    /// Method name as written in the proto.
    pub proto_name: String,
    /// snake_case method name.
    pub name: String,
    /// First sentence of the comment.
    pub doc: String,
    /// host_to_device or device_to_host.
    pub direction: String,
    /// Channel 1..15.
    pub channel: u64,
    /// best_effort or acknowledged.
    pub delivery: String,
    /// Deadline of a call in ms.
    pub deadline_ms: u64,
    /// Payload sent by the caller or publisher; for a stream the type of the request, or of each request item.
    pub input: MessageRef,
    /// Payload of the reply: the type of the reply, or of each reply item of a stream. For a topic it is the message that the proto
    /// names (google.protobuf.Empty or a message with no fields) and its size is 0.
    pub output: MessageRef,
    /// Calling twice equals once.
    pub idempotent: bool,
    /// Changes nothing.
    pub read_only: bool,
    /// aip.method_class, or a guess from the method name (get, list, create, update, delete or custom).
    pub method_class: String,
    /// aip.resource: the resource the method works on; None when there is none or no facts.
    pub resource: Option<String>,
    /// The fields above that are the plugin's guess because no fact gave them, sorted: doc, idempotent, method_class, read_only, resource.
    pub derived: Vec<&'static str>,
}

impl Item {
    /// True for a client_stream, server_stream or bidi_stream item.
    pub fn streams(&self) -> bool {
        self.shape.streams()
    }
    /// The kind in words for a comment: Topic, Call, Client stream, Server stream or Bidi stream.
    pub fn label(&self) -> &'static str {
        match (self.kind.as_str(), self.shape) {
            ("topic", _) => "Topic",
            (_, Shape::Unary) => "Call",
            (_, Shape::ClientStream) => "Client stream",
            (_, Shape::ServerStream) => "Server stream",
            (_, Shape::BidiStream) => "Bidi stream",
        }
    }
}

/// A service with its items.
#[derive(Clone, Debug)]
pub struct Service {
    /// Full name.
    pub full_name: String,
    /// Name as written.
    pub proto_name: String,
    /// snake_case name.
    pub name: String,
    /// Package.
    pub package: String,
    /// Declaring file.
    pub file: String,
    /// First sentence of the comment.
    pub doc: String,
    /// C prefix.
    pub c_prefix: String,
    /// The path without extension of this service's files NAME.link.h, NAME.link.c and NAME.link.hpp (generator.md 2.4, 7).
    pub file_stem: String,
    /// C++ namespace a::b.
    pub cpp_namespace: String,
    /// Kotlin package of the generated file (set when the target kotlin is on).
    pub kotlin_package: String,
    /// Kotlin name of the object and the file (set when the target kotlin is on).
    pub kotlin_name: String,
    /// Go directory of the generated file, the same as its import path below the module (set when the target go is on).
    pub go_package: String,
    /// Go package name of the generated file (set when the target go is on).
    pub go_pkg: String,
    /// Go name of the service object, and of the file as snake case (set when the target go is on).
    pub go_name: String,
    /// Live methods in file order.
    pub items: Vec<Item>,
}

/// The whole model of a run.
#[derive(Clone, Debug)]
pub struct Model {
    /// Services sorted by full name.
    pub services: Vec<Service>,
    /// Every lock entry, removed ones included.
    pub entries: Vec<Entry>,
    /// d(0)..d(n).
    pub digests: Vec<Digest>,
    /// The schema digest.
    pub schema: Digest,
    /// Highest channel used + 1.
    pub channels_needed: u64,
    /// The values of the whole link, written once by the table unit under api=service.
    pub table: table::Table,
    /// The Go type of each payload message, by proto full name (set when the target go is on).
    pub go_types: std::collections::BTreeMap<String, go::GoType>,
    /// The configured largest payload.
    pub max_message: u64,
    /// Warnings for stderr; never in an output file.
    pub warnings: Vec<String>,
    /// The text of the new link.lock.
    pub lock_text: String,
    /// True when kiln facts were given.
    pub facts: bool,
}
