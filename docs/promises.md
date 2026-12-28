# What the specification promises

A short list. [`spec.md`](spec.md) is the definition; where this page and the spec differ, the spec wins. Each runtime's README says what it has built.

- **Acknowledged messages** arrive in order, at most once in a session. The sender learns the final status.
- **Best-effort messages** arrive once or not at all.
- **Calls** have a deadline, one reply and a status code, and can be cancelled.
- **Streaming calls** (spec 7.7) are in the C core, the C++ layer, Kotlin, Go, Rust and Swift (each README says so), tested with the shared vectors and against each other.
- **Generated services** (`api=service`, [generator.md](generator.md) section 12): each service of a `.proto` becomes a typed service object, and several services share one link, with one table written once for the run. `api=flat` writes only the lower layer.
- **A small C core.** The C core is held to 24,576 bytes of code on Cortex-M4 (GCC `-Os`, streaming on; 21,495 measured on 2026-12-27) and its stack to 576 bytes (532 measured). RISC-V code is larger, 28,545 bytes, with a proposed budget of 32,768. With the protected session the C core measures 25,705 bytes and 576 bytes of stack (2026-12-28); no budget is set for it (spec.md section 13).
- **It is not security yet.** The checksum finds accidents, not attackers. The spec defines an optional protected session (pre-shared key, Noise NNpsk0, section 10). The C, Kotlin, Go, Rust and Swift cores pass its vectors. Nothing has had an independent review, and the design needs one before a product relies on it.
