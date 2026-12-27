//! The refusal of an unbounded field (generator.md section 3): the error names the proto file and the field by its full name and says
//! which buf.validate rule to add. One proto per field, so each message is pinned alone, in the exact text the plugin writes.

use std::path::PathBuf;
use std::process::Command;
use std::{env, fs};

const HEAD: &str = "syntax = \"proto3\";\npackage acme.thermo.v1;\nimport \"buf/validate/validate.proto\";\nimport \"google/protobuf/empty.proto\";\n\
service Thermometer {\n  rpc Reading(.acme.thermo.v1.Reading) returns (google.protobuf.Empty);\n}\nmessage Reading {\n";

/// (field line, the rule the error asks for, the type word it starts with)
const CASES: [(&str, &str, &str); 7] = [
    ("string label = 1;", "string.max_len", "string"),
    ("bytes raw = 1;", "bytes.max_len", "bytes"),
    ("repeated uint32 history = 1;", "repeated.max_items", "repeated"),
    ("map<string, uint32> tags = 1;", "map.max_pairs", "map"),
    ("repeated string names = 1 [(buf.validate.field).repeated.max_items = 2];", "repeated.items.string.max_len", "string"),
    ("map<string, uint32> tags = 1 [(buf.validate.field).map.max_pairs = 2];", "map.keys.string.max_len", "string"),
    ("map<uint32, bytes> blobs = 1 [(buf.validate.field).map.max_pairs = 2];", "map.values.bytes.max_len", "bytes"),
];

fn field_name(line: &str) -> &str {
    let before = line.split(" =").next().unwrap();
    before.rsplit(' ').next().unwrap()
}

#[test]
fn an_unbounded_field_is_refused_with_its_full_name_and_the_rule_to_add() {
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("refusals");
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(dir.join("proto/acme/thermo/v1")).unwrap();
    fs::write(dir.join("link.yaml"), "version: v1\nmethods:\n  - match: \"acme.thermo.v1.Thermometer.Reading\"\n    kind: topic\n")
        .unwrap();
    for (n, (line, rule, ty)) in CASES.iter().enumerate() {
        let proto = format!("{HEAD}  {line}\n}}\n");
        fs::write(dir.join("proto/acme/thermo/v1/thermo.proto"), proto).unwrap();
        let protoc = env::var("PROTOC").unwrap_or("/opt/homebrew/bin/protoc".into());
        let o = Command::new(protoc)
            .current_dir(&dir)
            .args(["-I", "proto", "-I"])
            .arg(manifest.join("tests/common"))
            .arg(format!("--plugin=protoc-gen-link={}", env!("CARGO_BIN_EXE_protoc-gen-link")))
            .arg(format!("--link_out={}", dir.join("out").display()))
            .arg(format!("--link_opt=target=nanopb,config={}", dir.join("link.yaml").display()))
            .arg("acme/thermo/v1/thermo.proto")
            .output()
            .unwrap();
        let all = String::from_utf8_lossy(&o.stderr);
        // protoc's own warnings (an unused import) are not the plugin's text.
        let err: String = all.lines().filter(|l| !(l.contains("warning") && l.contains(".proto:"))).map(|l| format!("{l}\n")).collect();
        assert!(!o.status.success(), "case {n}: {line}: the plugin accepted it");
        let want = format!(
            "--link_out: acme/thermo/v1/thermo.proto: acme.thermo.v1.Reading.{}: {ty} has no bound; add (buf.validate.field).{rule}\n",
            field_name(line)
        );
        assert_eq!(err, want, "case {n}: {line}");
    }
}
