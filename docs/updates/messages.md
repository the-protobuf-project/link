# Updates: messages and codes

Status: design. Field numbers are assigned in the order of these tables when the proto is written (plan.md, WP1) and never reused. Sizes are worked by hand, as generator.md 12.2 does; the generator computes the real bounds and refuses a message that does not fit max_message. Every message of the service is at most 256 bytes encoded, so the whole service fits the max_message of the starter (256). Strings are avoided: a version is a message of numbers and an identifier is bytes, so no nanopb string option is needed (generator.md section 8).

## 1. Shared types

| Type | Field | Type | Unit, limit | Meaning |
| --- | --- | --- | --- | --- |
| Version | major | uint32 | 0..255 | The four numbers of MCUboot's own image version (mcuboot_img_sem_ver: u8, u8, u16, u32; Zephyr include/zephyr/dfu/mcuboot.h). |
| | minor | uint32 | 0..255 | |
| | revision | uint32 | 0..65535 | |
| | build | uint32 | 0..4294967295 | Ordered after revision; a build number is not "newer" across a changed revision. |
| SignedManifest | body | bytes | exactly 108 | The signed bytes, as sent, byte for byte (manifest.md). Never re-encoded. |
| | key_id | uint32 | 0..4294967295 | Which of the application's public keys verifies the signature. Outside the signed bytes: a wrong id fails the check, it cannot make a bad signature good. |
| | signature | bytes | 64 in v1 | Signature over body. The algorithm is named inside body. |
| DeviceInfo | product_id | bytes | exactly 16 | The build family: what the firmware design calls build name, board and chip, as one identifier chosen by the product. |
| | hw_rev | uint32 | 0..31 | Hardware revision number of this board. |
| | running_version | Version | | Version of the running image. |
| | security_floor | uint32 | | The lowest security_version the device accepts (journal.md section 6). |
| | running_confirmed | bool | | True when the running image is confirmed; false in a trial boot. |
| | capabilities | uint32 | bit set | Bit 0 resume at an offset, 1 trial boot, 2 rollback in a trial, 3 signature algorithm 1 (Ed25519), 4 signature algorithm 2 (ECDSA P-256), 5 host confirm mode, 6 self confirm mode. Others zero. |
| | max_chunk | uint32 | 16..4096, multiple of 16 | The largest chunk the device takes now: min(its staging buffer, the link's max_message minus 16). |
| | slot_capacity | uint32 | bytes | The largest image the target slot holds (trailer excluded). |
| | erase_size | uint32 | bytes | Erase unit of the target slot; durable offsets are multiples of it (journal.md section 3). |
| AttemptStatus | attempt_id | fixed32 | nonzero | Chosen by the updater (below). |
| | state | UpdateState | | |
| | reason | UpdateReason | | NONE unless state is ROLLED_BACK, FAILED, or a refusal is being reported. |
| | offset | uint32 | 0..size | Bytes of the image the device holds. Live while the device runs; after a restart the last durable offset. |
| | size | uint32 | 1..slot_capacity | Image size from the manifest. |
| | from_version, to_version | Version | | Version running when the attempt began, and the offered one. |
| | image_digest | bytes | exactly 32 | SHA-256 of the image, from the manifest. The updater compares it with its own. |
| | security_version | uint32 | | From the manifest. |
| | reset_reason | uint32 | 0..7 | For ROLLED_BACK: why the boot that found the rollback happened (platform.md, tpp_updates_reset); else 0. |

An attempt_id is a nonzero 32-bit number that the updater picks at random for each decision to offer a release to a device (never derived from the device or the release, so that a retry of a failed release is a new attempt). A collision is a chance of 8 in 2^32 against the history of 8; it is detected, not trusted: an offer whose attempt_id exists with another manifest body is refused (compared byte for byte) (service.md section 5).

## 2. Enumerations

| UpdateState | Value | Persisted | Meaning |
| --- | --- | --- | --- |
| UNSPECIFIED | 0 | no | Never sent. |
| IDLE | 1 | no | No active attempt: nothing recorded, or the latest attempt ended. |
| OFFERED | 2 | yes | An offer was accepted; no byte received. |
| DOWNLOADING | 3 | yes | Receiving the image. |
| VERIFYING | 4 | yes | All bytes are in the slot; the digest is being checked. |
| READY | 5 | yes | Verified; waiting for apply. |
| SWITCHING | 6 | yes | The device is marking the slot for one trial boot and restarting. |
| TRIAL | 7 | yes | The new image runs once and is not yet confirmed. |
| CONFIRMED | 8 | yes | Ended well: the new image is permanent. |
| ROLLED_BACK | 9 | yes | Ended: the old image runs again. |
| FAILED | 10 | yes | Ended before the switch, or the switch did not happen. |

| UpdateReason | Value | Group | Meaning |
| --- | --- | --- | --- |
| NONE | 0 | | |
| BUSY | 1 | refusal | The application's precheck says not now. |
| BATTERY_LOW | 2 | refusal | The application's precheck says the battery is too low. |
| ATTEMPT_ACTIVE | 3 | refusal | Another attempt has not ended; the response names it. |
| TRIAL_PENDING | 4 | refusal | The running image is not confirmed; ESP-IDF itself refuses to begin then (esp_ota_ops.h, ESP_ERR_OTA_ROLLBACK_INVALID_STATE). |
| TOO_MANY_FAILURES | 5 | refusal | Five attempts failed since the last restart (threats.md section 4). |
| BAD_MANIFEST | 6 | refusal | Length, magic, layout, a nonzero reserved or flag bit, size zero. |
| BAD_SIGNATURE | 7 | refusal | The signature does not verify. |
| UNKNOWN_KEY | 8 | refusal | The application has no key for key_id. |
| WRONG_PRODUCT | 9 | refusal | product_id differs. |
| WRONG_HARDWARE | 10 | refusal | hw_mask lacks this board's hw_rev. |
| WRONG_AUDIENCE | 11 | refusal | audience is not zero and not this device's. |
| UNSUPPORTED_TARGET | 12 | refusal | target is not 0 (v1 has one image). |
| TOO_LARGE | 13 | refusal | size exceeds slot_capacity. |
| DOWNGRADE | 14 | refusal | version is lower than the running version. |
| SECURITY_VERSION_LOW | 15 | refusal | security_version is below security_floor. |
| MIN_VERSION | 16 | refusal | The running version is below min_current_version. |
| UNSUPPORTED_ALG | 17 | refusal | digest_alg or sig_alg is not supported by this device's crypto. |
| UNSUPPORTED_PLATFORM | 18 | refusal | The platform cannot boot a slot once on trial (capability bit 1 clear): an image taken could not be rolled back, so none is taken. |
| SAME_IMAGE | 19 | refusal | The version equals the running version and the digest equals that of the last confirmed attempt: a repeat would only wear the flash. |
| CANCELLED | 20 | failure | CancelUpdate. |
| DIGEST_MISMATCH | 21 | failure | The digest read back from the slot differs from the manifest. |
| SIGNATURE_RECHECK | 22 | failure | The signature failed again at apply (journal.md section 5). |
| SLOT_ERROR | 23 | failure | A write, read or erase of the slot failed. |
| PLATFORM_REJECTED | 24 | failure | The platform's own image check refused the slot (for example esp_ota_end, ESP_ERR_OTA_VALIDATE_FAILED). |
| STORE_ERROR | 25 | failure | The journal could not be written. |
| BOOT_ERROR | 26 | failure | The boot interface refused to mark the slot. |
| TRIAL_RESET | 30 | rollback | A reset before the confirm: power, watchdog, panic, brownout or any other. |
| HEALTH_FAILED | 31 | rollback | The application's health hook said no. |
| CONFIRM_TIMEOUT | 32 | rollback | No confirm within the trial timeout. |
| HOST_ROLLBACK | 33 | rollback | RollbackUpdate. |
| NOT_SWITCHED | 34 | rollback | The journal says SWITCHING and no trial was seen (states.md section 4). |
| VERSION_MISMATCH | 35 | rollback | The image that booted is not the offered one: its tag, or its version when the platform gives no tag, differs. |

| Decision | Value | Meaning |
| --- | --- | --- |
| UNSPECIFIED | 0 | Never sent. |
| ACCEPTED | 1 | The offer or apply was taken now. |
| ALREADY_ACCEPTED | 2 | The same attempt_id and manifest were taken before; the answer is the same as then plus the live state. |
| REFUSED | 3 | A policy refusal; reason says which. The status of the reply is still OK (service.md section 4). |

## 3. Requests and responses

| Message | Field | Type | Unit, limit | Meaning |
| --- | --- | --- | --- | --- |
| GetUpdateStatusRequest | attempt_id | fixed32 | 0 or an id in the history | 0 asks for the latest attempt. |
| GetUpdateStatusResponse | device | DeviceInfo | | |
| | attempt | AttemptStatus | absent when the history is empty | The attempt asked for. |
| OfferUpdateRequest | attempt_id | fixed32 | nonzero | |
| | manifest | SignedManifest | | |
| | preferred_chunk | uint32 | 0 or 16..4096, multiple of 16 | A hint; 0 means no wish. The device picks chunk_size. |
| OfferUpdateResponse | decision | Decision | | |
| | reason | UpdateReason | | NONE unless REFUSED. |
| | state | UpdateState | | State after the call. |
| | offset | uint32 | | Where the updater continues. 0 for a fresh attempt. |
| | chunk_size | uint32 | 16..max_chunk, multiple of 16 | The chunk size the updater uses until this attempt ends. |
| | current_attempt_id | fixed32 | | The attempt that blocks the offer, when reason is ATTEMPT_ACTIVE. |
| | retry_after_s | uint32 | 0..86400 | A hint for BUSY and BATTERY_LOW; 0 means unknown. |
| UploadImageRequest (one item) | attempt_id | fixed32 | nonzero | The attempt this chunk belongs to. |
| | offset | uint32 | 0..size minus 1 | Position of the first byte of data in the image. |
| | data | bytes | 1..chunk_size; a multiple of 16 unless it ends the image | The chunk. The item has at most 14 bytes of header (5 for attempt_id, 6 for offset, 3 for the data tag and length), so 206 bytes at 192. |
| UploadImageResponse | attempt_id | fixed32 | | |
| | stored_offset | uint32 | | Offset held by the device when the stream ended. |
| | state | UpdateState | | |
| | reason | UpdateReason | | NONE, or BUSY or BATTERY_LOW when the precheck refused the call at its first item; stored_offset is then unchanged. |
| | retry_after_s | uint32 | 0..86400 | A hint with that reason. |
| ApplyUpdateRequest | attempt_id | fixed32 | | |
| | reboot_delay_ms | uint32 | 200..60000 | Wait between the reply and the restart, so that the reply is acknowledged. 0 means the device default (1000). |
| ApplyUpdateResponse | decision | Decision | | ACCEPTED, ALREADY_ACCEPTED or REFUSED (reason BUSY, BATTERY_LOW, TRIAL_PENDING). |
| | reason | UpdateReason | | |
| | state | UpdateState | | SWITCHING when accepted. |
| ConfirmUpdateRequest | attempt_id | fixed32 | | |
| ConfirmUpdateResponse | state | UpdateState | | TRIAL when the device still waits for its health check, CONFIRMED when done. |
| RollbackUpdateRequest | attempt_id | fixed32 | | |
| RollbackUpdateResponse | state | UpdateState | | ROLLED_BACK; the restart follows the reply by 1 s. |
| CancelUpdateRequest | attempt_id | fixed32 | | |
| CancelUpdateResponse | state | UpdateState | | FAILED with reason CANCELLED, or the state the attempt already had when it had ended. |
| ListUpdateAttemptsRequest | max_count | uint32 | 1..32 | Newest first. |
| ListUpdateAttemptsResponse (one reply item) | attempt | AttemptStatus | | One ended or active attempt; the offset of an ended attempt is the last durable one. |
| PublishUpdateProgressRequest (topic) | attempt_id, state | fixed32, UpdateState | | |
| | offset, size | uint32 | | At most one per second and per 5 percent. |
| PublishUpdateEventRequest (topic) | attempt_id, state, reason | fixed32, UpdateState, UpdateReason | | Sent at READY, SWITCHING, TRIAL, CONFIRMED, ROLLED_BACK, FAILED. |
| | running_version | Version | | The version running when the event was made. |

The responses of the two topics are empty messages that are never sent (generator.md 12.2). Worst encoded sizes by hand: OfferUpdateRequest 193 bytes, GetUpdateStatusResponse 165, an UploadImageRequest at chunk 192 is 206, every other message under 100.
