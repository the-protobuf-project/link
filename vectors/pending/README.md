# vectors/pending

Vector files that no runner reads: nothing outside `tools/check_vectors.sh` looks into this folder (the Bazel filegroup of `vectors/`, the copy scripts of the Go and Rust runtimes and the generators use `vectors/*.linkvec` only).

`mqtt.linkvec` (function cases of the MQTT 5 binding, spec.md 4.7, link#22) is here and not in `vectors/` because a 17th file there would fail runner suites as they stand. C: the always-on parser test of `link/tests/vectors` fails on a file that is not in `vectors.bzl`, and the parser fails on an unknown step (`mqtt_topic` and the others). Go and Rust: after `tools/sync-vectors.sh` the checksum list, the count of 16 files and the count of 1665 cases fail, and an unknown directive is a parse error. Kotlin lists its files by name and would not read it. To move the file up one folder, give every runner the four functions (docs/vectors.md, "Function cases of the MQTT 5 binding") and its list of files and counts first.

4.7 does not decide these cases, so they are left out: P = 130 and P = 16387 (no PUBLISH packet has that size, so the length of the remaining length field of the largest packet is not defined there), a configured size C below 20, a Receive Maximum of 0 (a protocol error of MQTT 5, but 4.7 does not say what the binding does).
