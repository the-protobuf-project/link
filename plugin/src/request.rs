//! The CodeGeneratorRequest: files, services and the parameter string.

use crate::desc::{Enum, Message, enumeration, message};
use crate::feat::Feat;
use crate::service::service;
use crate::wire::{self, fields, packed_varints};
use std::collections::BTreeMap;

/// One rpc method.
#[derive(Clone, Debug)]
pub struct Method {
    /// Method name.
    pub name: String,
    /// Input message full name, no leading dot.
    pub input: String,
    /// Output message full name, no leading dot.
    pub output: String,
    /// True when the client streams.
    pub client_streaming: bool,
    /// True when the server streams.
    pub server_streaming: bool,
    /// google.protobuf.MethodOptions.idempotency_level: 0 unknown, 1 no side effects, 2 idempotent.
    pub idempotency: u64,
    /// The first sentence of the leading comment.
    pub doc: String,
}

/// A service with its methods in file order.
#[derive(Clone, Debug)]
pub struct Service {
    /// Service name.
    pub name: String,
    /// Package.
    pub package: String,
    /// Declaring file.
    pub file: String,
    /// The first sentence of the leading comment.
    pub doc: String,
    /// Methods in file order.
    pub methods: Vec<Method>,
}

/// One proto file.
#[derive(Clone, Debug, Default)]
pub struct File {
    /// Path as protoc names it.
    pub name: String,
    /// Package.
    pub package: String,
    /// Services declared here.
    pub services: Vec<Service>,
    /// The option go_package of the file, else empty.
    pub go_package: String,
}

/// The whole request.
#[derive(Debug, Default)]
pub struct Request {
    /// Files to generate.
    pub to_generate: Vec<String>,
    /// The plugin parameter string.
    pub parameter: String,
    /// All files, dependencies first.
    pub files: Vec<File>,
    /// Every message of every file, map entries included.
    pub messages: Vec<Message>,
    /// Every enum of every file.
    pub enums: Vec<Enum>,
    /// The kiln Context attached to the request (field 536870911), if any.
    pub context: Option<Vec<u8>>,
}

fn file(b: &[u8], req: &mut Request) -> Result<(), String> {
    let mut f = File::default();
    let (mut syntax, mut edition, mut opts) = (String::new(), 0, &[][..]);
    let mut comments: BTreeMap<Vec<u64>, String> = BTreeMap::new();
    for (n, v) in fields(b) {
        match n {
            1 => f.name = v.s(),
            2 => f.package = v.s(),
            8 => opts = v.b(),
            12 => syntax = v.s(),
            14 => edition = v.u(),
            9 => {
                for (_, loc) in fields(v.b()).filter(|(n, _)| *n == 1) {
                    let path = fields(loc.b()).find(|(n, _)| *n == 1).map(|(_, p)| packed_varints(p.b()));
                    let doc = fields(loc.b()).find(|(n, _)| *n == 3).map(|(_, d)| d.s());
                    comments.extend(path.zip(doc));
                }
            }
            _ => {}
        }
    }
    f.go_package = fields(opts).find(|(n, _)| *n == 11).map(|(_, v)| v.s()).unwrap_or_default();
    let feat = Feat::defaults(&syntax, edition).from_options(opts, 50);
    let mut si = 0u64;
    for (n, v) in fields(b) {
        let prefix = format!(".{}", f.package);
        match n {
            4 => message(v.b(), &prefix, &f.name, feat, &mut req.messages, &mut req.enums)?,
            5 => req.enums.push(enumeration(v.b(), &prefix, feat)),
            6 => {
                f.services.push(service(v.b(), &f, si, &comments));
                si += 1;
            }
            _ => {}
        }
    }
    req.files.push(f);
    Ok(())
}

/// Why a request could not be used.
#[derive(Clone, Debug, PartialEq)]
pub enum Error {
    /// The bytes are not a CodeGeneratorRequest (bad wire data, no file_to_generate): there is nothing to answer.
    Malformed(String),
    /// A well formed request that holds something Link cannot read, such as an unknown field type: answered in the response.
    Unsupported(String),
}

/// Parses a serialized CodeGeneratorRequest; it rejects bad wire data, an empty input, no file_to_generate, and a
/// file_to_generate that is not among the proto_file entries.
pub fn parse(b: &[u8]) -> Result<Request, Error> {
    wire::clear_error();
    let mut r = Request::default();
    let mut bad = None;
    for (n, v) in fields(b) {
        match n {
            1 => r.to_generate.push(v.s()),
            2 => r.parameter = v.s(),
            crate::facts::CONTEXT_FIELD => r.context = Some(v.b().to_vec()),
            15 => bad = bad.or(file(v.b(), &mut r).err()),
            _ => {}
        }
    }
    let malformed = |why: String| Err(Error::Malformed(format!("not a CodeGeneratorRequest: {why}")));
    if let Some(e) = wire::take_error() {
        return malformed(e);
    }
    if r.to_generate.is_empty() {
        return malformed(if b.is_empty() { "the input is empty".into() } else { "file_to_generate is empty".into() });
    }
    if let Some(f) = r.to_generate.iter().find(|f| !r.files.iter().any(|x| &x.name == *f)) {
        return malformed(format!("file_to_generate {f} is not among the proto_file entries"));
    }
    if let Some(e) = bad {
        return Err(Error::Unsupported(e));
    }
    resolve_maps(&mut r);
    Ok(r)
}

fn resolve_maps(r: &mut Request) {
    let entries: BTreeMap<String, (String, String, String)> = r
        .messages
        .iter()
        .filter(|m| m.map_entry)
        .filter_map(|m| {
            let k = m.fields.iter().find(|f| f.number == 1)?;
            let v = m.fields.iter().find(|f| f.number == 2)?;
            Some((m.full_name.clone(), (k.ty.clone(), v.ty.clone(), v.type_name.clone())))
        })
        .collect();
    for f in r.messages.iter_mut().flat_map(|m| m.fields.iter_mut()) {
        if let (true, Some((k, v, t))) = (f.card == "repeated" && f.ty == "message", entries.get(&f.type_name)) {
            (f.card, f.map_key, f.ty, f.type_name) = ("map", k.clone(), v.clone(), t.clone());
            // A message_encoding feature of the file or message does not reach a map: its values always have a length prefix.
            f.delimited = false;
        }
    }
}
