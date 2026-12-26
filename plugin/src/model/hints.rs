//! Warnings about what the plugin decided without a rule of link.yaml.

use super::Item;
use crate::config::Config;

/// The aip.method_class guessed from a method name: get, list, create, update, delete or custom.
pub fn class(name: &str) -> &'static str {
    ["Get", "List", "Create", "Update", "Delete"]
        .iter()
        .zip(["get", "list", "create", "update", "delete"])
        .find(|(p, _)| name.starts_with(**p))
        .map_or("custom", |(_, c)| c)
}

/// The warning for a call that returns google.protobuf.Empty and that no rule of link.yaml names, or None.
///
/// Such a method is an acknowledged call from host to device by default, which is the wrong direction for a sensor
/// reading. Only a rule whose pattern is the method's full name (no wildcard) counts as the author having decided:
/// a glob also matches methods nobody looked at, so a glob rule does not silence the warning, unless it makes the
/// method a topic or skips it (then the method is not a call and there is nothing to warn about).
pub fn empty_call(i: &Item, cfg: &Config) -> Option<String> {
    if i.kind != "call" || i.output.full_name != "google.protobuf.Empty" || cfg.methods.iter().any(|r| r.pat == i.full_name) {
        return None;
    }
    let n = &i.full_name;
    Some(format!(
        "{n} returns google.protobuf.Empty and no rule of link.yaml names it: it became an acknowledged call, host to device. \
To make it a topic from device to host, add this to link.yaml:\n\
methods:\n  - match: \"{n}\"\n    kind: topic\n    direction: device_to_host\n\
To keep the call and silence this warning, name it in a rule with kind: call."
    ))
}
