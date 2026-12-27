//! protoc-gen-link: the code generator of Link. It reads a CodeGeneratorRequest, resolves the Model (ids, channels, bounds),
//! keeps link.lock, and writes C, C++ and contract output.

#![deny(missing_docs)]

pub mod config;
pub mod desc;
pub mod digest;
pub mod emit;
pub mod facts;
pub mod feat;
pub mod generate;
pub mod glob;
pub mod json;
pub mod keys;
pub mod lock;
pub mod model;
pub mod names;
pub mod names_go;
pub mod names_rust;
pub mod opts;
pub mod request;
pub mod rules;
pub mod service;
pub mod sha256;
pub mod wire;
pub mod yaml;
