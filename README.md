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

Hand-written source, Starlark, shell and workflow files have at most 200
lines; every public Starlark name has a doc comment. Bazel 8.9.0 and 9.4.0
both pass (`USE_BAZEL_VERSION=8.9.0 bazelisk test //...`).

`MODULE.bazel.lock` is not used (`--lockfile_mode=off`, and it is ignored by
git) because Bazel 8 and 9 write different lockfiles. Dependencies are pinned
to exact versions in `MODULE.bazel` instead.
