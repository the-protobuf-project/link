# Updates: the state machine of the device

Status: design. The journal and the store behind it are in [journal.md](journal.md); the platform calls named here are in [platform.md](platform.md). Rule of the whole file: before the device does anything that it cannot undo, it writes down that it is about to; after a restart it reads that note and what the platform says, and decides from both. The platform is the authority on what boots; the journal is the authority on what the attempt was.

## 1. States

| State | In the journal | What is true | Calls that are allowed |
| --- | --- | --- | --- |
| IDLE | No (no record, or the latest one is an end state) | No attempt is active. | OfferUpdate; reads. |
| OFFERED | Yes, with the manifest saved | The manifest passed manifest.md section 3. The slot is untouched. | UploadImage, CancelUpdate, OfferUpdate (the same one). |
| DOWNLOADING | Yes, with the durable offset | The slot is being written from 0. Bytes below the durable offset are intact; above it they are junk. | UploadImage, CancelUpdate. |
| VERIFYING | Yes | All bytes are on the slot; the digest is read back and compared. | CancelUpdate (stops at the next block). |
| READY | Yes | The digest matched. Nothing boots from the slot yet. | ApplyUpdate, CancelUpdate. |
| SWITCHING | Yes | The device wrote that it will mark the slot for one trial boot, did, and restarts. | None that change the attempt (a repeat of apply is answered). |
| TRIAL | Yes | The new image runs once and is not confirmed. A restart for any reason rolls back. | ConfirmUpdate, RevertUpdate. |
| CONFIRMED | Yes (end state) | The new image is permanent. | OfferUpdate. |
| ROLLED_BACK | Yes (end state, with reason) | The old image runs again. | OfferUpdate. |
| FAILED | Yes (end state, with reason) | The attempt ended before the switch, or the switch did not happen. The old image runs. | OfferUpdate. |

IDLE is derived, not stored. An end state stays readable in InspectUpdateStatus and in the history until a new offer is accepted, so the updater can learn the outcome of an attempt that ended while nobody was connected.

## 2. Transitions: what is written, in what order

"Journal X" is one append of a record (journal.md section 2). Writes are listed in the order they are done. A step that changes the platform comes after the journal record that announces it, except a confirm, which follows the platform (section 5).

| # | From | Event and guard | Durable steps, in order | To |
| --- | --- | --- | --- | --- |
| 1 | IDLE, or an end state | OfferUpdate with a new attempt_id (not the latest attempt's and not in the history: those are repeats, service.md section 5) passes the checks of manifest.md section 3 | store the manifest; journal OFFERED (offset 0) | OFFERED |
| 2 | OFFERED | The first item arrives (offset 0); the precheck hook says OK | journal DOWNLOADING (offset 0); slot begin (erases) | DOWNLOADING |
| 3 | DOWNLOADING | A write crosses a multiple of erase_size | slot sync; journal DOWNLOADING (offset = the boundary) | DOWNLOADING |
| 4 | DOWNLOADING | The offset reaches size | slot sync; slot finish; journal VERIFYING (offset = size) | VERIFYING |
| 5 | VERIFYING | The digest read back equals the manifest | slot image_tag; journal READY (it carries the tag) | READY |
| 6 | VERIFYING | The digest differs, or a read fails | journal FAILED (DIGEST_MISMATCH or SLOT_ERROR) | FAILED |
| 7 | DOWNLOADING | A slot write, sync or finish fails | journal FAILED (SLOT_ERROR, or PLATFORM_REJECTED when finish refused the image) | FAILED |
| 8 | OFFERED to READY | CancelUpdate | journal FAILED (CANCELLED) | FAILED |
| 9 | READY | ApplyUpdate; the precheck says OK; the manifest of the store and its signature verify again (journal.md section 5, steps 1 and 2). Then, one block per poll, the slot read back matches the digest (step 3) | in the call: none (a flag in RAM says that the read-back is pending); reply ACCEPTED with state READY. In the polls, after the last block: journal SWITCHING; boot mark trial; wait; restart | SWITCHING |
| 10 | READY | The signature check fails (in the call), or the read-back differs or fails (in a poll) | journal FAILED (STORE_ERROR, SIGNATURE_RECHECK, DIGEST_MISMATCH or SLOT_ERROR) | FAILED |
| 11 | READY | The read-back matched; boot mark trial fails (in the poll that ends it) | journal FAILED (BOOT_ERROR); boot cancel trial, because a failed mark may have left a part of itself | FAILED |
| 12 | TRIAL | Health OK and the confirm mode is met (section 5) | boot confirm; journal CONFIRMED with the new security floor | CONFIRMED |
| 13 | TRIAL | The health hook says FAILED, or the trial times out, or RevertUpdate | journal ROLLED_BACK (HEALTH_FAILED, CONFIRM_TIMEOUT, HOST_ROLLBACK); boot request rollback; restart | ROLLED_BACK |
| 14 | any end state | An end state is written | the same record is appended to the history (journal.md section 7) | |

Rows 1 to 11 and 13 are the only transitions the application's calls cause (rows 9 to 11 end in the polls that follow the call of ApplyUpdate). The rest happen at a restart (section 4).

What may block: apply does not read the slot inside its call. The first design did, and the C core built so showed the cost. For one pass over the image the device reads no frame, runs no Link timer and sends no ACK, not even the final ACK of the REQUEST, which is the return of the handler (spec.md 7.3). The updater sends the REQUEST again at 0.4, 1.2, 2.8, 6.0 and 9.2 s and loses the session (reason RETRIES) at 12.4 s (spec.md 6.5), so the limit is 12.4 s and not the 60 s of the call's deadline. Estimates, not measured: 4 MiB at 1 MB/s of flash is 4 s of reading and 1 to 2 s of SHA-256 on a Cortex-M4, so 5 to 7 s with no margin; a flash of 0.5 MB/s, an image of 8 MiB or a slower core is over the limit. A task watchdog (the default of ESP-IDF is 5 s) can also fire, and no platform function feeds it. Decision: the read-back goes in the polls, one block each as in VERIFYING, and no call of the service waits for more than one platform call of platform.md section 2 plus one signature check (the application's crypto: up to about a second on a small core, assumed). The consequences: ApplyUpdate answers ACCEPTED with state READY when the cheap checks passed, and ACCEPTED does not mean switched; the updater learns the outcome (SWITCHING and a restart, or FAILED) from PublishUpdateEvent or InspectUpdateStatus, never from the reply; a repeat of ApplyUpdate while the read-back runs is answered ALREADY_ACCEPTED with state READY; CancelUpdate in that time ends the attempt and stops the read-back; a power cut leaves READY and nothing written, and the apply is repeated (section 3). While the signature is checked the device answers nothing, for the time of that one check; that is the longest wait of a call.

## 3. A power cut at any point

The core numbers every durable step of the table above. For each pair of neighbouring steps, a cut between them leaves the state of the left one in the journal and the matching platform state, and the next start repairs forward or ends the attempt cleanly. The windows that matter:

| Cut between | Journal says | Platform has | The next start does |
| --- | --- | --- | --- |
| The manifest and OFFERED | IDLE or an end state | Nothing | Nothing. The updater repeats the offer: a fresh one. |
| OFFERED and the reply | OFFERED | Nothing | The repeated offer gets ALREADY_ACCEPTED with offset 0. |
| DOWNLOADING (0) and the slot erase | DOWNLOADING at 0 | A slot that may be half erased | Slot begin erases again from 0. |
| A slot write and the next checkpoint | DOWNLOADING at an older boundary | More bytes than the journal counts | Slot begin resumes at the boundary (erases from there); the updater sends from the boundary. |
| The last slot sync and VERIFYING | DOWNLOADING at an older boundary | All bytes | The same: at most erase_size bytes are sent again. |
| VERIFYING and READY | VERIFYING | All bytes | The digest is read again; the result is the same. |
| READY, and the end of the new check at apply | READY | Nothing pending | Nothing. The updater repeats the apply. |
| The SWITCHING record and boot mark trial | SWITCHING | Nothing pending, old image | Row 3 of section 4: ROLLED_BACK (NOT_SWITCHED). The slot may be offered again as a new attempt. |
| Boot mark trial and the restart | SWITCHING | The slot is pending | The restart goes on (row 2 of section 4). |
| The first boot of the new image and the TRIAL record | SWITCHING | The new image, unconfirmed | The new image writes TRIAL (row 4). |
| Any reset during the trial | TRIAL | The platform reverted | The old image writes ROLLED_BACK (TRIAL_RESET) (row 6). |
| Boot confirm and the CONFIRMED record | TRIAL | The image is confirmed | The next start writes CONFIRMED (row 7). |
| A journal append and its end | The older record, or the new one | | A record that is cut has a bad CRC and is skipped; the older record is current (journal.md section 2). |

The invariants that the tests check after every cut (tests.md section 2): the state is one of section 1; the running image is never one whose digest was not verified; the old slot is never written during an attempt; bytes below the durable offset equal the image; the platform's confirmed flag and the journal agree after the restore.

## 4. What a start does (restore)

In this table a record whose state is not 2 to 10 is FAILED (journal.md section 2, Evolution), and a damaged log is "none". At start the core reads the latest valid journal record and asks boot for its info (platform.md section 3), then follows the first row that matches. Trial states of the platform are NONE (nothing pending, a confirmed image runs), PENDING (marked, not yet booted), RUNNING_UNCONFIRMED (a first boot on trial), REVERTED (a trial failed and the old image runs; only platforms that can tell). "The running image is the attempt's" means running_image_tag equals image_tag of the record when both are not 0, else the running version equals to_version; it never means "the slot index is the target", because after a swap MCUboot runs the new image from the primary slot.

| # | Journal | Platform | Action |
| --- | --- | --- | --- |
| 1 | none, or an end state | NONE or REVERTED: not on trial, nothing pending | IDLE. |
| 2 | SWITCHING | PENDING | Bit 8 of flags clear: journal SWITCHING again with bit 8 set, then restart. Bit 8 set (one restart did not take the slot): boot cancel trial, journal FAILED (BOOT_ERROR). One restart, never a loop. |
| 3 | SWITCHING | NONE or REVERTED | Journal ROLLED_BACK (NOT_SWITCHED). |
| 4 | SWITCHING | RUNNING_UNCONFIRMED, the running image is the attempt's | Journal TRIAL; start the trial timer; keep awake on. |
| 5 | SWITCHING | RUNNING_UNCONFIRMED, another image | Journal ROLLED_BACK (VERSION_MISMATCH); request rollback; restart. |
| 6 | TRIAL | NONE or REVERTED, and the running image is not the attempt's (the old image) | Journal ROLLED_BACK (TRIAL_RESET); the reset reason of boot info goes into the flags of the record. |
| 7 | TRIAL | NONE, and the running image is the attempt's (confirmed) | Journal CONFIRMED (the confirm was made, the record was not). |
| 8 | TRIAL | RUNNING_UNCONFIRMED | The core restarted without a reset: stay TRIAL, timer restarts. |
| 9 | OFFERED | any | Stay. The manifest must read back with the same attempt_id, or journal FAILED (STORE_ERROR). |
| 10 | DOWNLOADING | any | Stay, live offset = the durable offset. |
| 11 | VERIFYING | any | Read the digest again. |
| 12 | READY | any | Stay. The slot is checked again at apply, not here. |
| 13 | ROLLED_BACK or FAILED | RUNNING_UNCONFIRMED, the running image is the attempt's | The end was written and the platform step was not done (a cut, or a restart without a reset). Bit 8 of flags clear: journal the same record again with bit 8 set (not appended to the history), request rollback, restart; counted. Bit 8 set (one restart did not take the image off its trial, as with a bootloader that never reverts one): no request and no restart; counted; the attempt stays ended, the platform's own rule reverts the image at the next reset, and the application decides, as in row 15. One restart, never a loop: with the first build, a bootloader that never reverts a trial made this row restart for ever (41 restarts in 40 rounds). |
| 14 | none, CONFIRMED, ROLLED_BACK or FAILED | PENDING | The mark is still on and no record announces it: after an end state, a failed mark_trial or a cut before the rollback; after none or CONFIRMED, a lost SWITCHING record or a log that is damaged or locked (journal.md section 2, Evolution). Boot cancel trial; counted. |
| 15 | none, CONFIRMED, or an end state | RUNNING_UNCONFIRMED, the running image is no attempt's | An unknown image: the core confirms nothing and the application decides; counted. |

## 5. Confirm: who, when, and the timeout

A trial boot is the first and only boot of the new image: any reset before the confirm sends the platform back to the old image (MCUboot: "Absent a confirm command, revert back on next boot", mcuboot.h; ESP-IDF: a reset in the pending state is aborted, esp_flash_partitions.h). So during the trial the device holds the application's keep-awake hook on: a deep sleep is a reset.

| Setting (application) | Meaning | Recommended default |
| --- | --- | --- |
| confirm_mode | HOST: health OK and ConfirmUpdate. SELF: health OK for healthy_ms. HOST_OR_SELF: health OK and either. | HOST_OR_SELF |
| healthy_ms | Time the health hook must stay OK for SELF. | 600000 (the firmware design's 10 minutes, marked an assumption there) |
| trial_timeout_ms | From the start of the trial; at the end without a confirm the core rolls back. | 1800000 |
| health hook | Returns OK, NOT_YET or FAILED. The application puts here what "works" means for the product, including "the link opened again" (the firmware design's rule). | |

Who calls what: the updater calls ConfirmUpdate when it sees state TRIAL and the version it offered; the core calls boot confirm itself, never the application. In the C core the function that takes the host's confirm is tpp_updates_confirm_trial (tpp_updates_confirm is the struct of the settings, platform-app.md section 1). The host's confirm is only a condition; a FAILED health hook always wins. After a confirm the old slot is left as it is (no call reads it in v1; ESP-IDF's erase of it is not used). A failed request rollback does not stop the restart: the platform's own rule on the next boot decides.
