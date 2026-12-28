# Updates: open questions for the owner, and the work packages

Status on 2026-12-28: the C device, the C host and the C++ face are built and their tests ran on the host; the Kotlin host and rollout function are built, tested against a scripted device and run against the C device over UDP on loopback (section 2a, WP8); nothing ran on a board. Section 2a has the state of each work package. The rest of this file is the design as it stood before the build; every recommendation in it is mine and none is a decision. Where the build showed a document wrong, the file concerned says so (states.md section 2, What may block, is one).

## 1. Questions for the owner, each with a recommendation

| # | Question | Recommendation | Where |
| --- | --- | --- | --- |
| Q1 | Which signature algorithm for a product? | ECDSA P-256 with SHA-256, through a key-management service or an offline module; Ed25519 stays the test algorithm. | signing.md |
| Q2 | Who may sign, where is the key, and who must approve a security_version far above the last? | Not on the updater, the device or the repository; a second person for a jump of the security_version. | signing.md section 4 |
| Q3 | Defaults of the confirm: mode, healthy time, trial timeout. | HOST_OR_SELF, 10 minutes (the firmware design's assumed number), 30 minutes. | states.md section 5 |
| Q4 | Should the device be able to ask for an offer (CheckUpdate)? | Yes, after the push model works; needed for devices behind a broker. Not in the first code. | tracking.md section 6 |
| Q5 | Rollback of a confirmed image? | Not in v1; a way back is a new release at a higher version. | manifest.md section 4 |
| Q6 | The battery threshold, and whether a transfer may stop for a low battery. | The threshold is the product's (the firmware design left it open); the gate is checked at the offer, the first chunk of a call and the apply, not between chunks. | service.md section 6 |
| Q7 | The version scheme. | The four numbers of MCUboot's header (major, minor, revision, build). ESP-IDF products then set PROJECT_VER to "major.minor.revision" with an optional ".build". A string version is more flexible and needs a comparison rule that the owner would have to choose. | manifest.md, platform-map.md |
| Q8 | Where do the groups of a device come from? | From the updater's own registry only; the device's facts are used only to withhold an offer. | rollout.md |
| Q9 | eFuse anti-rollback, secure boot, flash encryption: ever? | Not in this work; reconsider when the product has a key ceremony and a recovery plan. Burning is irreversible and the board has no spare. | threats.md section 5 |
| Q10 | A provider of Ed25519 for the C tests. The Mbed TLS files of Link's test provider have none. | Monocypher, libsodium, or OpenSSL 1.1.1 or later, kept outside the repository and found through a setting, as Link's tests find Mbed TLS (its README: "not vendored and never downloaded"). All need a download, which only the owner may allow; so do the P-256 vector sets of WP2. Licences were not checked here. | platform-app.md section 2 |
| Q11 | Channels and the stream window of a product. | Three channels for updates (control, transfer, history), a link with at least three more channels than the product uses, stream_window 2 and staging_count 2 on the device. | service.md section 1 |
| Q12 | Where do the proto, link.yaml and the vectors live? | In an updates folder at the root of the link repository (proto, vectors), because the runtimes already look for that repository beside them and nothing of Link depends on it. A repository of their own is the alternative. | layering.md section 6 |
| Q13 | The names: package and service. | tpp.updates.v1 and Updates, C prefix updates_link; the ids are appended to the lock in order of name. Working names. | service.md |
| Q14 | The ESP-IDF bootloader option CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE (default n) must be on for a trial boot, and it lives in the bootloader. Is it on the owner's board? If not, turning it on is a bootloader flash by cable. | Decide when the board is next connected; until then the ESP adaptor reports no trial boot and the device refuses every offer (UNSUPPORTED_PLATFORM). Nothing is flashed by this work. | platform-map.md section 1 |

## 2. Work packages, in order, with acceptance checks

Each package ends with the checks of the repositories it touches (line limit of 200 for hand-written files, doc comment on every public name, format, generator golden files) and a commit per step. None needs a board. Estimates are not given; the order is the point.

| WP | What | Acceptance |
| --- | --- | --- |
| 1 | The proto (messages.md, service.md), its link.yaml and the lock, generated for C, C++, Kotlin, Go and Rust under api=service with the plugin of this repository. | The proto passes kiln with warnings as errors and no rule turned off (generator.md 12.2 is the model). Every message is at most 256 bytes by the generator's own bounds. A golden case in plugin/tests/cases. Ids are appended and the lock of the starter does not change. |
| 2 | The manifest codec in C and Kotlin and the manifest vectors. | A vector file passes in both: the valid body signed with the RFC 8032 section 7.1 key, and one case per reason of manifest.md section 3, including each single-bit change of the 172 bytes. The codec never accepts a body that is not exactly 108 bytes. Before ECDSA P-256 is used for a product, P-256 vectors are added with the edge cases of a signature (r or s equal to 0, equal to or above the group order, and high s): the Wycheproof or FIPS 186 sets, which are a download (Q10). |
| 3 | The journal record, its CRC-32, a fake flash with the strict rules of tests.md section 1, and a fake store over it. | The cell tests of tests.md section 7 pass: every flipped byte, every cut length, the ring wrapped twice with a cut at each append. The CRC check value 0xCBF43926 is a test. |
| 4 | The rest of the fake platform: slot, boot with three profiles, clock, hooks, and a crypto provider with SHA-256 and Ed25519. | The fake rules raise on a double program, an unaligned write and a program that sets a bit. The provider passes the RFC 8032 section 7.1 vectors it uses and the FIPS 180 SHA-256 vectors (needs Q10). |
| 5 | The device core: the table of states.md, staging and credit, verification, apply, trial, confirm, history, the restore table. | The exhaustive cut suite of tests.md section 3 passes for the twelve scenarios and the three erase units, with the ten invariants. The code size, the stack and the state are measured with the scripts of the Link repository and given budgets; the figures are stated, not guessed. No allocation (the no-alloc check). |
| 6 | The host in C: status, offer, upload with resume, apply, confirm, history, the record of each attempt, with a fake sink. | The lost-reply, lost-request and session-cut tests of tests.md section 4 pass over the memory pair and the bad link; the host and the device agree in every run. |
| 7 | The C++ face. | The same scenarios 1, 6, 9 and 11 pass through it; no behaviour of its own (a test compares the sequence of port calls with the C one). |
| 8 | The Kotlin host, the rollout function with its vector file and tests, interop. | The rollout vectors and the spread test pass; the Kotlin host against the C device over the memory pair and UDP on loopback gives the same results as the C host for scenarios 1, 6 and 11. |
| 9 | The ESP-IDF and Zephyr adaptors, compile only; a check that a product build holds no test key id. | They compile for the target against the headers read in platform-map.md; a table in the adaptor says, for each function, which call it uses. Not run on a board, and the README says so. The key check fails a build whose table has a key id from 4294967280 up. |
| 10 | The Go and Rust hosts, the docs of each folder, an example next to the starter. | The vectors pass in both; the example builds. |
| Later | Board test of one device by the owner (no fuses, no partition change, the ESP option of Q14 on); the pull model; a fleet service; the Android Intents idea. | The owner's call. |

## 2a. The state of the work packages on 2026-12-28

"Built, tests ran on the host" is the most that is true of any row: nothing ran on a board. Numbers are those that the C build reported (runtime-cpp updates/README.md); the sizes are text and stack in bytes on Cortex-M4, from the size scripts, not from a board.

| WP | State |
| --- | --- |
| 1 | Done: the proto, link.yaml, the lock and the generator cases. The vectors are done: 779 cases (manifest.vec 314, journal.vec 271, rollout.vec 194). |
| 2 | Built in C; manifest.vec 314 of 314 cases ran on the host. Built in Kotlin: manifest.vec 314 ran there too. |
| 3 | Built in C; journal.vec 271 of 271 cases and the cell tests ran on the host. |
| 4 | Built in C: the fake slot, boot (three profiles), clock, hooks and the OpenSSL test provider; ran on the host. |
| 5 | Built in C, tests ran on the host: the power-cut line is "27118 runs, cuts tried 35546, restores 35546, invariant failures 0". Core 7,021 bytes of text and 820 bytes of stack; the service glue 5,046 and 240. |
| 6 | Built in C, tests ran on the host: host and device "98 runs, 0 disagreements"; a two-process test over UDP on loopback. The host is 5,622 bytes of text and 1,584 of stack. |
| 7 | Built in C++ over the C core; its tests ran on the host. |
| 8 | The Kotlin host and the rollout function are built (manifest.vec 314, rollout.vec 194) and tested against a scripted device. The Kotlin host also ran against the C device program over UDP on 127.0.0.1 with the fake platform, and these scenarios pass: a plain update with trial and confirm; a host killed in the middle and a resume from the device's offset; an unconfirmed trial rolled back; three refusals (bad signature, same image, downgrade); the same record from the C host and the Kotlin host. Not run: a power cut against the device program (it saves its state at exit, so a kill loses the run), CONFIRM_TIMEOUT (the device program cannot reach it), a cancel in the middle, other carriers, any board or phone. The run found that apply read the slot back inside its call (states.md section 2) and that a repeated offer after an end started a new attempt (service.md section 5); both are asked of the C build below. |
| 9 | Source for ESP-IDF and Zephyr, syntax-checked and never linked or run. |
| 10 | Go and Rust: not started. |

Asked of the C build by these documents and not yet done: ApplyUpdate answers ACCEPTED with state READY and the read-back of the slot moves into the poll (tpp_updates_apply and tpp_updates_poll, states.md section 2); the power-cut suite and the scenarios must follow. Also asked and not done: an OfferUpdate with the id and the manifest of an attempt that has ended is answered ALREADY_ACCEPTED, not taken as a new offer (same_offer in src/offer.c, service.md section 5).

Working defaults taken on 2026-12-28 so that code can start; each stays changeable: Q3, Q7, Q11, Q12, Q13 as recommended; Q10: OpenSSL 3 of the machine as the test provider of Ed25519 and SHA-256, found through a setting, outside the repository; Q14: the ESP adaptor reports no trial boot until the owner decides; nothing is flashed.

Three points that the author of the proto raised while writing it (messages.md section 4 has each with its rule): three channels, control 1, transfer 2 and history 3, so that a replay of the history does not make a status read answer WOULD_BLOCK; a chunk of at most 240 bytes at max_message 256 (254 bytes encoded in UploadImageRequest, default 192), and a larger chunk needs a larger max_message, which is the owner's decision; and the names InspectUpdateStatus, ReplayUpdateAttempts and RevertUpdate in place of Get, List and Rollback, forced by the lint rules of AIP-131, AIP-132 and AIP-162 (kiln with warnings as errors, no rule turned off). A product that wants the first draft's names or sizes must change a rule or the contract, not these tables.

## 3. What was checked on this machine, and what was not

Read here, and relied on: spec.md sections 1, 2, 7, 8.7, 9, 10 and 13; generator.md sections 2.4, 4, 6 and 12; api.md section 7; the starter; the firmware repository's needs list and its design of updates (docs/design/updates-and-security.md); the headers esp_ota_ops.h, esp_partition.h, esp_flash_partitions.h, esp_app_desc.h and the sources esp_ota_ops.c, bootloader_utility.c, esp_image_format.c and Kconfig.app_rollback of ESP-IDF 6.1.0; mcuboot.h, flash_img.h, flash_map.h and img_mgmt.h of Zephyr 4.5.1.

Not checked: MCUboot's own source (the tree is not on this machine): its trailer layout, swap states and what it does at boot come from the header comments and from memory, and are marked so; RFC 8032 (no download): the section number 7.1 and the use of its test keys are from memory and must be checked against the RFC before WP2; whether a library with Ed25519 is available on ESP-IDF 6.1 or Zephyr 4.5; NVS and the Zephyr settings under a power cut; hwinfo_clear_reset_cause; every figure marked as an estimate (times, wear, sizes of state). That is what was checked while the design was written; what the build ran is in section 2a. Nothing was flashed.
