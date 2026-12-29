# Firmware updates

Send a signed release to a device. The device downloads it into the slot that is not running, checks it, tries it once, and keeps it only when it is confirmed.

> [!WARNING]
> Nothing here has run on a board. It ran on a computer, with a fake flash and a fake bootloader kept in a file. No production signing scheme is chosen. The tests sign with the public key of RFC 8032, so anybody can sign for the test device.

The updater sits above Link. The service is `tpp.updates.v1.Updates`, with ten methods, defined in [`updates/`](../../updates/README.md) of this repository. The updater offers a release, sends the image in chunks from the offset the device reports, then applies it, confirms it, reverts it or cancels it.

## What exists now

- **The device, in C.** `updates/` of [runtime-cpp](https://github.com/the-protobuf-project/runtime-cpp/tree/HEAD/updates): the core, the glue that serves the service on a link (`tpp_updates_attach`), and a C++ face, `tpp::updates::Updates`. The platform (boot, slot, store) and the crypto are tables that you supply. The adaptors for ESP-IDF and Zephyr are source only.
- **The host, in C.** The same folder: the procedure that offers, uploads, applies and confirms, and writes a record of the attempt.
- **The host, in Kotlin.** `updates/` of [runtime-kotlin](https://github.com/the-protobuf-project/runtime-kotlin/tree/HEAD/updates).
- **The host, in Swift, Go and Rust.** `updates/` of runtime-swift, runtime-go and runtime-rs: the same procedure, the signing of a release, and the function that decides which devices are offered it first.

## Run a device and a host on one computer

The C device, the C host and a signing tool run over UDP on 127.0.0.1, with a fake platform: no flash and no bootloader, only a state file. The three programs are built with Bazel (`bazelisk build //updates/examples:all`, which needs the OpenSSL and nanopb folders of `user.bazelrc`). Below, they were already built and were copied to one folder.

```sh
./updates_sign image image.bin 400000 1                  # a test image of 400,000 bytes
./updates_sign manifest image.bin manifest.bin 1.0.0.2   # signed with the public TEST 1 key
while true; do                                           # the device exits with 75 when the new image must start
  ./updates_device --port 47210 --peer 47211 --image-slot-size 1048576 --state device.state
  [ $? -eq 75 ] || break
done &
./updates_host --port 47211 --device 47210 --image image.bin --manifest manifest.bin
```

The host exited 0:

```text
host: updates_host (C, runtime-cpp), UDP 127.0.0.1:47211 to 127.0.0.1:47210
host: image image.bin, 400000 bytes, attempt 7, key id 4294967280 (a TEST key id)
host: record attempt 7 state 2 reason 0 offset 0 of 400000 segments 0 sent 0 resent 0 calls 2 errors 0 outcome 0
host: record attempt 7 state 5 reason 0 offset 400000 of 400000 segments 1 sent 400000 resent 0 calls 5 errors 0 outcome 0
host: record attempt 7 state 6 reason 0 offset 400000 of 400000 segments 1 sent 400000 resent 0 calls 7 errors 0 outcome 0
host: record attempt 7 state 7 reason 0 offset 400000 of 400000 segments 1 sent 400000 resent 0 calls 10 errors 1 outcome 0
host: record attempt 7 state 8 reason 0 offset 400000 of 400000 segments 1 sent 400000 resent 0 calls 12 errors 1 outcome 0
host: record attempt 7 state 8 reason 0 offset 400000 of 400000 segments 1 sent 400000 resent 0 calls 12 errors 1 outcome 1
host: outcome 1 reason 0 segments 1 sent 400000 resent 0 calls 12 errors 1
```

The state numbers are those of the proto: 2 offered, 5 ready, 6 switching, 7 trial, 8 confirmed. The device printed `restart requested, state saved`, exited with 75, and the loop started it again: it then said `running 1.0.0.2 in trial`. The one error is the call that met the restart. Other exit codes of the host: 20 rolled back, 21 failed, 22 cancelled, 23 stalled, 24 unreachable, 25 refused.

The device keeps the flash, the journal and the bootloader state in the `--state` file, so you can kill it with SIGKILL and start it again. The host resumes at the offset the device reports. `//updates/examples:two_process_test` does this: a host killed in the middle of the upload, a resume, a trial, a confirm, a revert, and the device killed twice. Not run by the author of this page: that test, because it needs Bazel.

## The Kotlin host

```kotlin
val crypto = JcaCrypto.create(mapOf(keyId to publicKeyBytes))   // your keys; none is created here
val host = Updates.use(link, scope, UpdatesOptions(sha256 = crypto, deviceId = "unit-7", verifier = crypto, sink = { store(it) }))
val record = host.run(UpdateRelease(SignedManifest(body, keyId, signature), image), attemptId = 7)
```

`link` is made with `LinkTable.config` of the generated code. The calls one by one are `status`, `offer`, `upload`, `apply`, `confirm`, `revert`, `cancel`, `history` and `sync`. The runtime-kotlin tests ran this host against the C device over UDP on 127.0.0.1: a plain update, a kill and a resume, a trial that rolled back, and the refusal of a bad signature, a repeated image and a downgrade. Not tried: Android. Ed25519 in the JCA is there from API 33, from memory and unchecked.

## The Swift, Go and Rust hosts

The README of the folder `updates` in each runtime shows how to send and to sign a release. Each has a program `updates_host` with the flags, the lines and the exit codes of the C host above, so it can take its place:

| Runtime | Start it with |
| --- | --- |
| Swift | `swift run updates_host` |
| Go | `go run ./updates/cmd/updates_host` |
| Rust | `cargo run -p tpp-updates --example updates_host --` |

All three went through `two_process_test` against the C device: kills of either side, a resume, a trial, a confirm and a revert.

## How an update goes

The device goes through these states: offered, downloading, verifying, ready, switching and trial, then confirmed, rolled back or failed. After a reboot into the new image, the device is on trial. If nobody confirms, it reverts. Read [states](../updates/states.md), [the service](../updates/service.md) and [the transfer](../updates/transfer.md) for the rules. [The manifest](../updates/manifest.md) is the signed 108-byte header of a release.

Not tried: a real flash, a real bootloader (ESP-IDF rollback, MCUboot), a power cut of a real device, and a signing scheme of your own.

See also: [Encryption](encryption.md), [Transports](transports.md).
