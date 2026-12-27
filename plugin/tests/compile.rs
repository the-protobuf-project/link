//! Every golden NAME.link.c, NAME.link.h and NAME.link.hpp of every case compiles under strict flags: C as c11 with
//! -Wall -Wextra -Wpedantic -Werror (and as c17 and c23, syntax only), C++ as c++20 with the same warnings. The payload
//! headers (nanopb) are stand-ins written here from the type names the generated files use. Needs clang and the runtime.

mod support;
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};
use std::{env, fs};
use support::{Scratch, runtime_snapshot, s, try_sh};

const WARN: [&str; 4] = ["-Wall", "-Wextra", "-Wpedantic", "-Werror"];

/// Every file under dir, sorted.
fn walk(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(rd) = fs::read_dir(dir) else { return };
    for e in rd.flatten() {
        if e.path().is_dir() { walk(&e.path(), out) } else { out.push(e.path()) }
    }
    out.sort();
}

/// The golden directories: tests/cases/*/golden and testdata/*/golden.
fn golden_roots() -> Vec<PathBuf> {
    let m = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let mut v = vec![];
    for top in [m.join("tests/cases"), m.join("testdata")] {
        let mut dirs: Vec<_> = fs::read_dir(top).unwrap().flatten().map(|e| e.path().join("golden")).collect();
        dirs.sort();
        v.extend(dirs.into_iter().filter(|d| d.is_dir()));
    }
    v
}

/// The proto full names a generated file uses: the comments of the codecs in C, the ::a::b::T arguments in C++.
fn types(text: &str, out: &mut BTreeSet<String>) {
    for l in text.lines().filter(|l| l.contains("tpp_link_codec ") && l.contains("/* ")) {
        out.insert(l.split("/* ").nth(1).unwrap().trim_end_matches(" */").to_string());
    }
    for t in text.split(|c: char| !(c.is_alphanumeric() || c == '_' || c == ':')).filter(|t| t.starts_with("::")) {
        if !t.starts_with("::std") && !t.starts_with("::tpp") {
            out.insert(t.trim_start_matches("::").replace("::", "."));
        }
    }
}

/// Writes the stand-in payload headers of one golden root into inc: one types header and a stub per missing include.
fn standins(root: &Path, files: &[PathBuf], inc: &Path) {
    let (mut names, mut stubs) = (BTreeSet::new(), BTreeSet::new());
    for f in files {
        let text = fs::read_to_string(f).unwrap();
        types(&text, &mut names);
        for l in text.lines().filter_map(|l| l.strip_prefix("#include \"")) {
            let h = l.trim_end_matches('"');
            if !root.join(h).exists() {
                stubs.insert(h.to_string());
            }
        }
    }
    let mut t = String::from("#ifndef STANDIN_TYPES_H\n#define STANDIN_TYPES_H\n#include <stdint.h>\n");
    for n in &names {
        t += &format!("typedef struct {0} {{ int32_t dummy; }} {0};\n", n.replace('.', "_"));
    }
    t += "#ifdef __cplusplus\n";
    for n in &names {
        let (ns, last) = n.rsplit_once('.').unwrap_or(("", n));
        t += &format!("namespace {} {{ using {last} = ::{}; }}\n", ns.replace('.', "::"), n.replace('.', "_"));
    }
    t += "#endif\n#endif\n";
    fs::create_dir_all(inc).unwrap();
    fs::write(inc.join("standin_types.h"), t).unwrap();
    for h in stubs {
        fs::create_dir_all(inc.join(&h).parent().unwrap()).unwrap();
        fs::write(inc.join(&h), "#include \"standin_types.h\"\n").unwrap();
    }
}

/// The compiler runs for one file: (compiler, language flags, whether to write an object).
fn runs(ext: &str) -> Vec<(&'static str, Vec<&'static str>, bool)> {
    match ext {
        "hpp" => vec![("clang++", vec!["-x", "c++", "-std=c++20"], false)],
        _ => vec![
            ("clang", vec!["-x", "c", "-std=c11"], true),
            ("clang", vec!["-x", "c", "-std=c17"], false),
            ("clang", vec!["-x", "c", "-std=c23"], false),
        ],
    }
}

#[test]
fn every_golden_file_compiles_with_strict_flags() {
    let work = env::temp_dir().join(format!("link-compile-{}", std::process::id()));
    let _ = fs::remove_dir_all(&work);
    fs::create_dir_all(&work).unwrap();
    let _guard = Scratch(work.clone());
    let Some(snap) = runtime_snapshot("compile", &work) else { return };
    let (mut failures, mut count) = (vec![], 0);
    for (n, root) in golden_roots().iter().enumerate() {
        let mut all = vec![];
        walk(root, &mut all);
        let gen_files: Vec<PathBuf> =
            all.into_iter().filter(|f| ["c", "h", "hpp"].contains(&f.extension().and_then(|e| e.to_str()).unwrap_or(""))).collect();
        let inc = work.join(format!("inc{n}"));
        standins(root, &gen_files, &inc);
        for f in &gen_files {
            let ext = f.extension().unwrap().to_str().unwrap();
            let wrap = work.join(if ext == "hpp" { "wrap.cc" } else { "wrap.c" });
            // A source is compiled as it is; a header through a file that only includes it.
            let src = if ext == "c" { f.clone() } else { wrap.clone() };
            fs::write(&wrap, format!("#include \"{}\"\n", f.strip_prefix(root).unwrap().display())).unwrap();
            for (cc, lang, object) in runs(ext) {
                let mut a: Vec<String> = s(&lang);
                a.extend(s(&WARN));
                // The stand-in of tpp/link_hub.h comes last: a runtime that has the header wins.
                let standin = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/standin");
                for d in [root.as_path(), inc.as_path(), &snap.join("src"), standin.as_path()] {
                    a.extend(["-I".to_string(), d.display().to_string()]);
                }
                let out = work.join("out.o").display().to_string();
                a.extend(if object { s(&["-c", "-o", &out]) } else { s(&["-fsyntax-only"]) });
                a.push(src.display().to_string());
                count += 1;
                if let Err(e) = try_sh(&work, cc, &a) {
                    failures.push(format!("{} {}: {e}", f.display(), lang.join(" ")));
                }
            }
        }
    }
    assert!(count >= 30, "only {count} compiler runs: the golden files were not found");
    assert!(failures.is_empty(), "{} of {count} runs failed:\n{}", failures.len(), failures.join("\n"));
}
