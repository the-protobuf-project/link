//! Helpers of the Go service file (generator.md 12.15): the imports, and the spelling of a payload type.

use super::{Ctx, size_msgs};
use crate::model::MessageRef;
use crate::names_go::{alias, is_go_keyword, split};

/// The import path of the Go runtime of Link. One place.
pub const RUNTIME: &str = "github.com/the-protobuf-project/runtime-go/link";

/// Names that an import alias must not take: what the generated code itself writes.
const TAKEN: [&str; 16] = ["link", "context", "time", "protobuf", "ctx", "l", "p", "v", "q", "h", "s", "in", "out", "stop", "err", "base"];

/// The payload packages of a service file and the alias of each.
pub struct Imports {
    /// (import path, alias) in the order of first use; an empty alias means the package of the file itself.
    list: Vec<(String, String)>,
}

/// True when the import path is the package that the file belongs to: the same directory below the module.
fn is_own(path: &str, dir: &str) -> bool {
    path == dir || path.ends_with(&format!("/{dir}"))
}

impl Imports {
    /// The packages of the payload messages of the service of ctx, each once, with distinct aliases.
    pub fn of(ctx: &Ctx) -> Imports {
        let mut list: Vec<(String, String)> = vec![];
        for m in size_msgs(ctx.svc) {
            let Some(t) = ctx.model.go_types.get(&m.full_name) else { continue };
            let path = split(&t.spec).0.to_string();
            if list.iter().any(|(p, _)| *p == path) {
                continue;
            }
            let mut a = alias(&t.spec);
            if is_own(&path, &ctx.svc.go_package) {
                a = String::new();
            } else {
                let base = a.clone();
                let mut n = 1;
                while TAKEN.contains(&a.as_str()) || is_go_keyword(&a) || list.iter().any(|(_, x)| *x == a) {
                    n += 1;
                    a = format!("{base}{n}");
                }
            }
            list.push((path, a));
        }
        Imports { list }
    }

    /// The type of a payload message as the typed functions of the runtime take it: a pointer to the generated message.
    pub fn ty(&self, ctx: &Ctx, m: &MessageRef) -> String {
        let t = &ctx.model.go_types[&m.full_name];
        let a = self.list.iter().find(|(p, _)| *p == split(&t.spec).0).map_or("", |(_, a)| a.as_str());
        if a.is_empty() { format!("*{}", t.name) } else { format!("*{a}.{}", t.name) }
    }

    /// The import block for a body: the standard packages it uses, then the runtime and the payload packages, sorted by path.
    pub fn block(&self, body: &str) -> String {
        // Comments say "time." and "context." too: only the lines of code count.
        let code: String = body.lines().filter(|l| !l.trim_start().starts_with("//")).collect::<Vec<_>>().join("\n");
        let std: Vec<&str> = ["context", "time"].into_iter().filter(|p| code.contains(&format!("{p}."))).collect();
        let mut other: Vec<(String, String)> = self.list.iter().filter(|(_, a)| !a.is_empty()).cloned().collect();
        other.push((RUNTIME.to_string(), String::new()));
        other.sort();
        let spell = |(p, a): &(String, String)| if a.is_empty() { format!("\t\"{p}\"\n") } else { format!("\t{a} \"{p}\"\n") };
        let mut o = String::from("import (\n");
        o.extend(std.iter().map(|p| format!("\t\"{p}\"\n")));
        if !std.is_empty() {
            o.push('\n');
        }
        o.extend(other.iter().map(spell));
        o + ")\n"
    }
}

/// A Go comment of one line: the whitespace of the text made single spaces.
pub fn comment(indent: &str, text: &str) -> String {
    format!("{indent}// {}\n", text.split_whitespace().collect::<Vec<_>>().join(" "))
}
