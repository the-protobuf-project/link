//! The plugin binary: a CodeGeneratorRequest on stdin, a CodeGeneratorResponse on stdout.
//! An input that is not a request is an error on stderr and exit code 1; nothing is written to stdout.

use std::io::{Read, Write};

fn fail(why: &str) -> ! {
    eprintln!("protoc-gen-link: {why}");
    std::process::exit(1)
}

fn main() {
    let mut input = Vec::new();
    if let Err(e) = std::io::stdin().read_to_end(&mut input) {
        fail(&format!("cannot read the request: {e}"));
    }
    match link_gen::generate::generate(&input) {
        Ok(out) => {
            if std::io::stdout().write_all(&out).is_err() {
                std::process::exit(1);
            }
        }
        Err(e) => fail(&format!("invalid request: {e}")),
    }
}
