//! The resolved Model (generator.md section 3): every default and every check lives here.

mod build;
mod hints;
pub mod kotlin;
pub mod schema;
pub mod sizes;

pub use build::build;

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

/// One live method of the table.
#[derive(Clone, Debug)]
pub struct Item {
    /// Table position, from 1.
    pub position: u32,
    /// Message id.
    pub id: u32,
    /// topic or call.
    pub kind: String,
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
    /// Payload sent by the caller or publisher.
    pub input: MessageRef,
    /// Payload of the reply (Empty for a topic).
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
    /// C++ namespace a::b.
    pub cpp_namespace: String,
    /// Kotlin package of the generated file (set when the target kotlin is on).
    pub kotlin_package: String,
    /// Kotlin name of the object and the file (set when the target kotlin is on).
    pub kotlin_name: String,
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
    /// The configured largest payload.
    pub max_message: u64,
    /// Warnings for stderr; never in an output file.
    pub warnings: Vec<String>,
    /// The text of the new link.lock.
    pub lock_text: String,
    /// True when kiln facts were given.
    pub facts: bool,
}
