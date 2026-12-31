# Updates: the test plan

Status: design, and the suites of sections 2 to 4 are built in C and ran on the host with fakes; nothing ran on a board. The tests are for the code of plan.md; what only a board can show is listed in section 9. Sizes and counts below are estimates; plan.md has the counts that a run gave.

## 1. The setup

| Part | What it is |
| --- | --- |
| The device under test | The C core of runtime-cpp/updates, with the C++ face built over it for its own tests. |
| The fake platform | A fake slot, boot, store and clock (platform.md), a crypto provider with SHA-256 and Ed25519 (the RFC 8032 section 7.1 keys), and hooks that the test controls. |
| The host | A host written in C (not the Kotlin one): the updater state machine of tracking.md, with a fake sink. It runs against the device over the memory pair (api.md section 7), also with the bad link of the Link tests. |
| The scenario | A script of host actions and device polls that ends in CONFIRMED, for a given image and policy. Twelve scenarios (section 3). |

The fake flash is strict, because the design's safety rests on it: an erase unit is erased as a whole (an erase that is cut leaves a random mix of bits); a program may only clear bits (a program that would set a bit is an error); a byte that is programmed twice without an erase between is an error (the resume rule of platform.md section 4 must never do it); a write that is not aligned to write_unit is an error; a read of erased flash gives 0xFF. The fake boot has two profiles, one that behaves as ESP-IDF's bootloader with the rollback option (a new slot is NEW, then PENDING_VERIFY at its boot, ABORTED at the next boot, bootloader_utility.c) and one as MCUboot's test swap (reverts at the next reset unless confirmed), and a third that cannot try a slot once. A fourth profile runs MCUboot in swap mode: after the swap the new image runs from the primary slot, so no slot index ever names the target. A fifth leaves a REVERTED mark from an earlier failed attempt on ESP-like boot. mark_trial can be made to fail after part of its effect. The fake boot "boots" a slot by checking its content against the digest that the test registered for it: booting anything else is a failed test.

## 2. Invariants, checked after every cut and at every end

| # | Invariant |
| --- | --- |
| I1 | The state read after a restart is one of the ten states of states.md, and the next call answers as the table of states.md section 4 says. |
| I2 | The fake boot never ran a slot whose content digest was not the digest of a verified attempt. |
| I3 | The slot that was running when the attempt began is never written, erased or marked bad during the attempt, until the confirm. |
| I4 | The bytes of the target slot below the durable offset of the journal equal the image. |
| I5 | No byte was programmed twice without an erase (the fake raises it). |
| I6 | After the restore, the platform's confirmed flag and the journal agree (CONFIRMED only when the fake boot says confirmed; TRIAL only when it says unconfirmed). |
| I7 | The security floor never falls, also after the loss of the journal or of the history, and after a torn record. |
| I8 | The device answers every call with a status of service.md section 3 and never with a crash, a hang, or a state that is not in section 1 of states.md. |
| I9 | A repeat of any step (service.md section 5) leaves the state and the stored bytes as the first one did. |
| I10 | No restart loops: after SWITCHING the device restarts at most once on its own before it ends the attempt (states.md section 4, row 2), and for an ended attempt whose image still runs on trial it restarts at most once (row 13: bit 8 of flags, set before the restart; a bootloader that never reverts a trial gets that one restart and then the platform's own rule). Every run is bounded, by 20,000 steps of the host and by 8 restarts that the core asks for apart from the cuts; a run that reaches either bound is stuck and counts as an invariant failure, never as a wait, because a suite that can hang hides a device that restarts for ever. After 100 such failures the suite stops: a broken core fails every run. |

## 3. A power cut at every step, exhaustively

Every durable operation of the fakes is numbered while a scenario runs without a cut: slot begin, write, sync, finish, erase; store log_append and blob_write; boot mark_trial, confirm, request_rollback. N is the count. Then, for each k from 1 to N and each of three modes, the scenario runs again with a cut at operation k:

| Mode | What the fake does at operation k |
| --- | --- |
| BEFORE | The operation does not happen; the device loses power. |
| TORN | The operation happens in part: a write programs its first byte, or half of its bytes, or all but the last; an erase clears half of the unit and leaves the rest random; a log_append writes a prefix of the cell. The device loses power. |
| AFTER | The operation is complete; the device loses power before it returns. |

After the cut the test throws away every byte of RAM (a new core over the same fake flash), runs tpp_updates_start, reconnects the host, lets the host do what tracking.md section 4 says (read status, resume from the device's offset, apply, confirm), and runs the scenario to its end. It checks the invariants after the restart and at the end, and that the end is CONFIRMED with the right bytes in the slot and the right version running, or an end state that the cut explains (for a cut in the switch, NOT_SWITCHED is allowed and the host then offers again and ends in CONFIRMED).

The scenarios: (1) a plain update of 16 KiB; (2) an image of one byte; (3) one of exactly the erase unit; (4) one that ends inside a 16-byte unit; (5) one that is not a multiple of the chunk; (6) a resume after a session lost at each fifth chunk; (7) a rollback by health failure; (8) a rollback by timeout; (9) a rollback by a reset in the trial; (10) a cancel at each state; (11) a digest mismatch; (12) a platform that cannot resume (restart at 0): it exists through the capability bit, the fake slot clears TPP_UPDATES_SLOT_CAP_RESUME (platform.md section 4) and refuses a begin at any offset but 0, so a core that resumed would fail. With an erase unit of 1 KiB, a chunk of 192 and 16 KiB, N is about 135, so one scenario is about 400 runs and the twelve about 5000; at some milliseconds each, seconds in all (an estimate). A second cut during the recovery of a first, over the transitions only (about 25 operations), adds about 5600 runs. A third family repeats scenario 1 with an erase unit of 256 bytes and of 128 KiB.

## 4. A lost reply, a lost request, a session lost at every message

| Test | How | Expected |
| --- | --- | --- |
| Lost reply at each RPC | For each call of the normal course (service.md section 2) the memory pair drops the REPLY once, so the host sees DEADLINE_EXCEEDED or UNAVAILABLE | The host reads the status, repeats per service.md section 5, and the end state equals that of a run without the loss. |
| Lost request at each RPC | The REQUEST is dropped | The same. |
| Session ended at every message | The pair ends the session after the k-th message in each direction, k = 1 to the end | The host reconnects, reads the status, resumes; the offset the device reports is never beyond the bytes it holds and never behind the durable offset. |
| Duplicate and stale copies | The pair repeats a message | Link absorbs it (spec.md 5.2); the device sees no second item. |
| Reconnect while staging is full | The session is lost with chunks staged and the host opens UploadImage at once | UNAVAILABLE at the REQUEST; the host reads the status until the offset stops rising, then the next call works; no stall counted. |
| Session lost with the call open | The core's record of the call is freed (CALL_CANCELLED, CALL_EXPIRED, SESSION_LOST) | The next UploadImage is not FAILED_PRECONDITION. |
| Slow flash | The fake slot makes write take 50 ms of simulated time | No BUSY at the Link level, no more than stream_window items unconsumed, the grants follow the writes. |
| stream_window above S | Link configured with W above staging_count | The core refuses to start (INVALID_ARGUMENT). |
| No streaming | Either side with stream_window 0 | UploadImage is refused before the REQUEST; the updater records the outcome "unsupported". |

## 5. Content: a bad image, a bad signature, a downgrade

| Case | Expected |
| --- | --- |
| One bit flipped in the image at the first byte, the second, the middle, the last byte and at each chunk boundary | VERIFYING gives FAILED (DIGEST_MISMATCH); the running image is unchanged; the next attempt with the good image works and the slot is erased by begin. |
| An image that the digest accepts and that the fake platform refuses at finish | FAILED (PLATFORM_REJECTED). |
| An END before the last byte | The REPLY has stored_offset below size; the attempt stays DOWNLOADING. |
| A chunk beyond size, of length 0, misaligned, of another attempt_id, a second upload call | The status of service.md section 3 for each; the stored bytes unchanged. |
| Each of the 108 bytes of the body and the 64 of the signature changed by one bit | Never ACCEPTED: BAD_SIGNATURE, or the reason of the earlier step of manifest.md section 3 that sees the change (BAD_MANIFEST, UNSUPPORTED_ALG, UNSUPPORTED_TARGET, WRONG_PRODUCT, WRONG_HARDWARE, WRONG_AUDIENCE, TOO_LARGE). `updates/vectors/manifest.vec` gives the reason for each byte (108 body bytes and 64 signature bytes). |
| key_id unknown; sig_alg swapped; a test key id in a build configured as a product | UNKNOWN_KEY, UNSUPPORTED_ALG or BAD_SIGNATURE, UNKNOWN_KEY. |
| Product, hardware, audience, target wrong; size above the slot; flags bit set; layout 2 | The reason of messages.md section 2 for each. |
| A deflated image (flags bit 1): whole, in chunks of 16 to the largest, resumed after a lost session; and a power cut at every step | CONFIRMED with the inflated image on the slot; after a cut the stored offset is 0 and the attempt goes on from there. |
| DEFLATE to a device without an inflater; a stream that is damaged, that ends early, that gives more than image_size, or with bytes after its end | UNSUPPORTED_ALG at the offer; FAILED (DIGEST_MISMATCH) for each of the others, nothing past image_size written. |
| Version lower; equal with the same digest; equal with another digest; equal with no digest of a confirmed attempt to compare; security_version below the floor; running below min_current_version | DOWNGRADE; SAME_IMAGE; accepted; SAME_IMAGE; SECURITY_VERSION_LOW; MIN_VERSION. |
| The floor after a confirm, then the journal erased | The history still holds it (I7). |
| A signature that verifies at the offer and the stored manifest changed before apply | SIGNATURE_RECHECK at apply. |

## 6. The trial boot

| Case | Expected |
| --- | --- |
| A reset one tick after the first start of the new image, after the health hook says OK, between the boot confirm and the journal record | ROLLED_BACK (TRIAL_RESET) with the reset reason; ROLLED_BACK; CONFIRMED (row 7 of states.md section 4). |
| The health hook says FAILED; says NOT_YET until the timeout | ROLLED_BACK (HEALTH_FAILED); ROLLED_BACK (CONFIRM_TIMEOUT). |
| Each confirm mode with and without ConfirmUpdate and with and without the healthy time | The conditions of states.md section 5. |
| RevertUpdate in a trial; after a confirm; ConfirmUpdate after a rollback | ROLLED_BACK; FAILED_PRECONDITION; FAILED_PRECONDITION. |
| The image that boots has another version than offered | ROLLED_BACK (VERSION_MISMATCH). |
| An offer while the running image is unconfirmed | REFUSED (TRIAL_PENDING). |
| A platform that cannot try a slot once | Offer refused (UNSUPPORTED_PLATFORM). |
| mark_trial fails after part of its effect; a cut between the ROLLED_BACK record and the request rollback; the slot stays PENDING after one restart | Rows 14, 13 and 2 of states.md section 4: cancel trial, request rollback and restart, FAILED (BOOT_ERROR); never an unclaimed trial and never a loop. |
| SWITCHING and a REVERTED mark left from an earlier attempt, cut before the mark | ROLLED_BACK (NOT_SWITCHED) (row 3). |
| Five failed attempts in a row | The sixth offer is REFUSED (TOO_MANY_FAILURES) until a restart. |

## 7. Journal and format

Every byte of a record flipped in turn: the CRC rejects it and the previous record is current. A cell cut at every length from 0 to 95. A ring filled and wrapped more than twice with a cut at each append. A record of each earlier layout (a golden file in the vectors) read by the current core, and a record of a later layout, made by a test with unused flag bits set and an unknown state, read as journal.md section 2 says. The history with 8, 4 and 32 records, wrapped. An end state in the journal and none in the history after a cut: repaired at start.

## 8. Vectors and interop

The manifest vectors (manifest.md section 5) in C and Kotlin; the rollout vectors in Kotlin, then Go and Rust; the journal vectors in C and later in Kotlin if a host reads a journal dump. Interop: the Kotlin host against the C device over the memory pair, then over UDP on loopback, as the starter is tested; the same scenarios 1, 6 and 11. The Kotlin host and the C host must give the same sequence of calls for the same scenario.

## 9. What needs a board and cannot be tested here

| Item | Why a computer cannot show it |
| --- | --- |
| Real flash: erase and program times, a program cut in the middle, the state of an erase that was cut, retention | The fake models a rule; a part's behaviour is its own. |
| The real bootloader: ESP-IDF's rollback with its option, MCUboot's swap, revert and trailer | The headers and the ESP-IDF sources were read; MCUboot's tree is not on this machine; nothing ran. |
| Reset reasons after a brownout or a watchdog in a trial | They come from the chip. |
| Throughput over Bluetooth, serial and UDP, and the best chunk size | Radio and stack; all figures in transfer.md are estimates. |
| The time of a signature check and of a hash of the whole image, the stack, the code size, the RAM | Compiler, chip, library. They get budgets when measured (plan.md, WP5). |
| Deep sleep and keep awake in a trial, and what a wake does to the trial (CONFIG_BOOTLOADER_SKIP_VALIDATE_IN_DEEP_SLEEP, an open point of the firmware design) | Needs the chip and its bootloader. |
| Flash encryption with 16-byte writes | Needs the eFuse that is not burned. |
| The platform's own signature and secure boot | Never turned on here. |
| A real power loss (a falling supply) | The fake's cut is logical. |
| The Android host: Bluetooth unit size, background limits, the phone's reconnects | Needs the phone. |
| NVS or settings under a power cut as the store | Their own guarantees were not read; a bench is needed. |
