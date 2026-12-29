# updates: a firmware update capability above Link

Status: built. The device runs in C with a C++ face; hosts are in C, Kotlin, Swift, Go and Rust. They ran against each other on a computer, with a fake flash and bootloader. Nothing has run on a board.

**What it is.** A generic updater for a device: the updater offers a signed release, the device downloads it into the slot that is not running, checks it, switches once on trial, and keeps the new image only when it is confirmed; if it is not, the old image comes back. Every attempt is recorded on the device and by the updater. It is a service that runs on Link: defined in a proto, generated like any other (generator.md section 12), and Link itself does not change. It lives in a folder of its own, `updates`, in each runtime, which depends on `link` and never the reverse.

**What is built.** For ONE device: offer, download with resume, digest and signature check before the switch, confirm after the boot, roll back, progress, and the history of each attempt. The slot and the boot are platform interfaces (ESP-IDF `esp_ota_*`, Zephyr with MCUboot, and a fake with a power cut at every step). The signature check is an interface, the key is the application's, and the tests use the published RFC 8032 test keys. A rollout to a test group or a share of devices is one pure function; no fleet service exists.

**Not decided here.** A production signing scheme (the options and a recommendation are in [signing.md](signing.md)), and anything that touches a key, an eFuse, secure boot or a partition table.

## The documents

| File | What it holds | Design item |
| --- | --- | --- |
| [layering.md](layering.md) | Roles, the layers, what updates needs from Link and must not assume, which runtime first and why | 1 |
| [messages.md](messages.md) | Every message with its fields, types, units and limits; the states, the reasons and the decisions | 2 |
| [service.md](service.md) | Every RPC and topic, channels, deadlines, status codes, idempotency, busy and battery | 2 |
| [transfer.md](transfer.md) | The image transfer: chunk size, resume, a session lost in a chunk, back-pressure, the hash decision, cancel | 2 |
| [manifest.md](manifest.md) | The signed 108-byte body, what is signed, the order of the device's checks, downgrade | 2 |
| [states.md](states.md) | The state machine: states and events, what is stored at each step, power cut windows, restore, confirm | 3 |
| [journal.md](journal.md) | The store contract, the 96-byte record, torn writes, durable offsets, the history, the security floor | 3, 5 |
| [platform.md](platform.md) | C function tables: boot, slot, store, with what may block | 4 |
| [platform-app.md](platform-app.md) | C function tables: hooks, digest and signature, clock, the calls of the core | 4 |
| [platform-map.md](platform-map.md) | Each function mapped to ESP-IDF and MCUboot, and what each cannot do | 4 |
| [tracking.md](tracking.md) | History on the device and at the updater, the two topics, how a reconnecting updater learns the state | 5 |
| [rollout.md](rollout.md) | The pure policy function, the bucket, stages, pause and stop | 6 |
| [threats.md](threats.md) | What each layer protects, attackers, downgrade, limits, what is out of scope | 7 |
| [signing.md](signing.md) | Four signing options and a recommendation for the owner | 7 |
| [tests.md](tests.md) | The fakes, the invariants, power cuts at every step, faults, content cases, what needs a board | 8 |

## The service in one table

Working name `tpp.updates.v1.Updates`; the updater is the caller unless it says otherwise.

| RPC or topic | Direction | Purpose |
| --- | --- | --- |
| InspectUpdateStatus | updater to device | The device's facts (product, hardware, running version, floor, chunk limit, slot size) and the state of an attempt. First call of every session. |
| OfferUpdate | updater to device | Hand over a signed manifest; the device checks it and answers accepted, already accepted, or refused with a reason, and the offset to continue at. |
| UploadImage (client stream) | updater to device | Chunks of the image, each with its offset; one call is one segment; credit follows the flash write. |
| ApplyUpdate | updater to device | Check the manifest and its signature again and answer; then, in the polls, read the slot back, mark it for one trial boot and restart. |
| ConfirmUpdate | updater to device | The updater's part of the confirm of a trial boot. |
| RevertUpdate | updater to device | Give up a trial boot and restart on the old image. |
| CancelUpdate | updater to device | End an attempt before the switch. |
| ReplayUpdateAttempts (server stream) | updater to device | The device's bounded history, newest first. |
| PublishUpdateProgress (topic, best effort) | device to updater | Offset and state while downloading and verifying. |
| PublishUpdateEvent (topic, acknowledged) | device to updater | READY, SWITCHING, TRIAL, CONFIRMED, ROLLED_BACK, FAILED. |
| CheckUpdate (later) | device to updater | The device asks for an offer: a pull model for devices behind a broker. Not in the first code. |

## The states of the device

IDLE (derived, not stored), OFFERED, DOWNLOADING (with a durable offset), VERIFYING, READY, SWITCHING, TRIAL, CONFIRMED, ROLLED_BACK (with a reason), FAILED (with a reason). The last three are end states; they stay readable until the next offer. Reasons are in messages.md section 2; the transitions and what is written at each are in states.md section 2.

## The decisions taken

| Decision | Where | Why in one line |
| --- | --- | --- |
| A Link service, generated like any other; Link unchanged | layering.md | The owner asked for a capability of its own above Link. |
| Image bytes as a client-stream call whose items carry their own offset; the device reports the offset and it is the truth | transfer.md | A session can end at any byte and nothing is replayed (spec.md 7.6, 7.7). |
| One SHA-256 over the whole image, read back from the slot; no hash per chunk | transfer.md section 6 | The same safety for less cost; Link's CRC covers accidents on the wire. |
| A fixed 108-byte little-endian manifest, sent as opaque bytes and signed as they are | manifest.md | Protobuf is not canonical; a signature needs exact bytes. |
| Refusals on policy grounds are status OK with a reason; statuses mean faults | service.md section 4 | A refusal is an outcome to record, and Link's BUSY would trigger resends. |
| Durable offsets are multiples of the erase unit; a resume erases from there | journal.md section 3 | No byte is ever programmed twice without an erase. |
| Write the intent to the journal before every platform step that cannot be undone; the platform is the authority on what boots | states.md | A cut at any point leaves a defined state. |
| Verify again at apply, in the same boot | journal.md section 5 | READY can last long; a store is protected only against accidents. |
| One boot of trial; the device confirms itself, the updater's confirm is a condition; a timeout rolls back | states.md section 5 | The platforms revert on any reset before the confirm. |
| Rollback after a confirm is a new release at a higher version | manifest.md section 4 | One rule, not two. |
| The rollout is a pure function of facts, release and policy, with a SHA-256 bucket | rollout.md | Deterministic, testable, the same in every language. |
| The restore reads the platform by an image tag, never by slot index; one restart after the switch, then the attempt ends; staging belongs to the attempt, not to the call | states.md section 4, transfer.md section 3 | After a swap MCUboot runs the new image from the primary slot; a pending mark must never be left unclaimed or loop. |
| Order of runtimes: C device with a C++ face and a C host first, then Kotlin, Go, Rust and Swift | layering.md section 6 | The device is where a power cut can brick a product. |

## Open questions

| Question | Recommendation |
| --- | --- |
| Which signature algorithm does a product use? | ECDSA P-256 through a key service, or Ed25519 with an offline key. The hosts sign Ed25519 today. See [signing.md](signing.md) |
| Who may sign, and who approves a large jump of the security version? | Never the updater, the device or a repository; a second person for the jump |
| When does a trial count as confirmed? | The updater or the device itself, after 10 minutes, and back to the old image after 30. These are the defaults |
| May the device ask for an offer by itself? | Later. Devices behind a broker need it |
| From which battery level is an update refused? | The product decides, in the precheck hook |
| Are eFuses, secure boot or flash encryption used? | Not until there is a plan for keys and for recovery: a burnt fuse cannot be undone |
| Is `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE` on in the ESP-IDF bootloader of the board? | It must be, for a trial. Turning it on is one flash of the bootloader by cable |

## Numbers worth knowing

| Number | Value | Where |
| --- | --- | --- |
| Chunk | 192 bytes by default, a multiple of 16, at most 240; an item is at most 14 bytes of header more | transfer.md section 2 |
| Every message | At most 256 bytes encoded | messages.md |
| Manifest body, signature, blob | 108, 64, 176 bytes | manifest.md, journal.md |
| Journal record | 96 bytes, CRC-32 (the CRC of spec.md 4.3) | journal.md section 2 |
| History | 8 attempts by default, 4 to 32 | journal.md section 7 |
| A call | At most 2,097,151 ms, so a long image is several calls | transfer.md section 1 |
| Staging | 2 buffers of one chunk by default, at least the stream_window | transfer.md section 3 |

## How it was checked

Read from Link's own documents, and from the headers and sources of ESP-IDF 6.1.0 and Zephyr 4.5.1 on this machine (platform-map.md names each file). MCUboot's bootloader tree is not on this machine, and RFC 8032 was not downloaded: what depends on them is marked where it stands. The design had a read-only second opinion from an advisor agent on three choices (the transfer, the order of durable steps around the switch, the public contract). It kept all three and found holes that are now closed: staging that outlives a call, restore rows that assumed a slot index, a restart that could loop, an unclaimed pending mark after a failed mark, an upload refusal that was a status instead of an answer, and a key that was not tied to its algorithm. It is not an independent review of the whole.
