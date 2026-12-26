# link

Specification repository for the link protocol. It will hold `docs/spec.md`,
the protos, test vectors, a conformance runner and a protoc plugin under
`plugin/`. It holds no runtime code: runtimes live in their own repositories.

**Status: skeleton.** Only the Bazel and CI scaffolding exists. The module
name (`tpp_link`) is provisional, and `vectors/placeholder.txt` is a stand-in.

## Checks

```console
$ bazelisk test //...              # line limit, buildifier format, doc comments
$ tools/check_line_count.sh        # the line limit alone, as CI runs it
```

What `bazelisk test //...` covers here, and what it does not:

| Check | `bazel test //...` | cargo job in CI |
| --- | --- | --- |
| Vector lint, generator check (`gen_all.py --check`), line counts | yes | no (separate CI jobs run the same scripts) |
| Plugin `cargo fmt`, `clippy`, unit, golden and end-to-end tests, `cargo doc` | no | yes (job `plugin`) |

The plugin has no Bazel target: rules_rust would download a Rust toolchain, which is not allowed on this machine now.
The end-to-end test needs the runtime checkout (`LINK_RUNTIME_CPP`) and skips without it; the job fails if it is absent.
To bring the plugin under Bazel later: add `rules_rust` from the Bazel Central Registry, a `rust_binary` and
`rust_library` over `plugin/src`, a `rust_test` per test file with `tests/cases` as `data` (see plugin/README.md).

Hand-written source, Starlark, shell and workflow files have at most 200
lines; every public Starlark name has a doc comment. Bazel 8.9.0 and 9.4.0
both pass (`USE_BAZEL_VERSION=8.9.0 bazelisk test //...`).

`MODULE.bazel.lock` is not used (`--lockfile_mode=off`, and it is ignored by
git) because Bazel 8 and 9 write different lockfiles. Dependencies are pinned
to exact versions in `MODULE.bazel` instead.
