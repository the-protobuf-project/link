"""Macros for the repository checks."""

load("@rules_shell//shell:sh_test.bzl", "sh_test")

def package_sources(name = "sources", sources = [], starlark = []):
    """Declares the filegroups the checks read for one package.

    Creates `:sources` with the hand-written files of the package (shell, YAML,
    proto, Rust, TOML and Starlark by default) and
    `:starlark` with its Starlark files.

    Args:
      name: name of the sources filegroup; the Starlark one is `<name>_starlark`
        unless name is "sources", where it is `starlark`.
      sources: extra files to check besides the defaults.
      starlark: extra Starlark files to check besides the defaults.
    """
    star = "starlark" if name == "sources" else name + "_starlark"
    star_files = ["BUILD.bazel", "*.bzl"]
    native.filegroup(
        name = star,
        srcs = native.glob(star_files, allow_empty = True) + starlark,
        visibility = ["//visibility:public"],
    )
    native.filegroup(
        name = name,
        srcs = native.glob(["*.sh", "*.yml", "*.yaml", "*.proto", "*.rs", "*.toml"] + star_files, allow_empty = True) + sources + starlark,
        visibility = ["//visibility:public"],
    )

def line_limit_test(name, srcs, limit = 200):
    """Fails when a file in srcs has more than limit lines.

    Args:
      name: name of the test.
      srcs: labels of the files to count.
      limit: the largest number of lines allowed.
    """
    sh_test(
        name = name,
        size = "small",
        srcs = ["//tools:check_line_count.sh"],
        data = srcs,
        args = ["--limit=%d" % limit] + ["$(rootpaths %s)" % s for s in srcs],
    )
