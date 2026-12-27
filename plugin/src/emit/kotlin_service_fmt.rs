//! Layout helpers of the Kotlin service file: where a list of type arguments or a call breaks over lines, and the names of the
//! classes of a service. The rules keep every line under the 120 characters that detekt allows.

use crate::model::Service;

/// The width up to which a declaration stays on one line.
const WIDTH: usize = 110;
/// The width up to which the call of an initializer stays on the line after the declaration.
const WIDE: usize = 120;

/// `{prefix}{name}<{args}>{suffix}` on one line when it fits, else one argument on each line, indented by four more than the
/// prefix, the closing bracket at the indent of the prefix. Without arguments there are no brackets at all.
pub fn generic(prefix: &str, name: &str, args: &[String], suffix: &str) -> String {
    if args.is_empty() {
        return format!("{prefix}{name}{suffix}");
    }
    let one = format!("{prefix}{name}<{}>{suffix}", args.join(", "));
    if one.len() <= WIDTH {
        return one;
    }
    let indent = " ".repeat(prefix.len() - prefix.trim_start().len());
    let lines: Vec<String> = args.iter().map(|a| format!("{indent}    {a},")).collect();
    format!("{prefix}{name}<\n{}\n{indent}>{suffix}", lines.join("\n"))
}

/// A member declaration `    {lead} {callee}({args})`: on one line when it fits, else the call on the next line, else one
/// argument on each line. `spread` puts one argument on each line whatever the width (the descriptors of the codecs class).
/// `lead` may span lines (a long type); the call then follows it.
pub fn assign(lead: &str, callee: &str, args: &[String], spread: bool) -> String {
    let one = format!("{lead} {callee}({})", args.join(", "));
    if !spread && !lead.contains('\n') && one.len() <= WIDTH {
        return one;
    }
    let two = format!("        {callee}({})", args.join(", "));
    if !spread && two.len() <= WIDE {
        return format!("{lead}\n{two}");
    }
    let a: Vec<String> = args.iter().map(|a| format!("            {a},")).collect();
    format!("{lead}\n        {callee}(\n{}\n        )", a.join("\n"))
}

/// The type parameters of a service's classes, each bounded by Any: `TReadingRequest : Any`.
pub fn bounded(params: &[String]) -> Vec<String> {
    params.iter().map(|t| format!("{t} : Any")).collect()
}

/// The name of the codecs class of a service.
pub fn codecs_name(s: &Service) -> String {
    format!("{}Codecs", s.kotlin_name)
}

/// The name of the service class: the proto service name plus Service.
pub fn service_name(s: &Service) -> String {
    format!("{}Service", s.proto_name)
}
