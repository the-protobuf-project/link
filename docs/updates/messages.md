# Updates: messages and codes

Status: design, and the proto of plan.md WP1 is written from it (updates/proto/tpp/updates/v1: enums.proto, types.proto, transfer.proto, calls.proto, updates.proto; section 4 lists where the rules of kiln and the generator changed a name or a type, and these tables agree with the proto). Field numbers are assigned in the order of these tables and never reused. The enum values in the proto carry the prefix of their enum (UPDATE_STATE_READY, UPDATE_REASON_BUSY, DECISION_REFUSED); the tables use the short names. Sizes are worked by hand, as generator.md 12.2 does; the generator computes the real bounds and refuses a message that does not fit max_message. Every message of the service is at most 256 bytes encoded, so the whole service fits the max_message of the starter (256). Strings are avoided: a version is a message of numbers and an identifier is bytes, so no nanopb string option is needed (generator.md section 8).

## 1. Shared types

| Type | Field | Type | Unit, limit | Meaning |
| --- | --- | --- | --- | --- |
| Version | major | int32 | 0..255 | The four numbers of MCUboot's own image version (mcuboot_img_sem_ver: u8, u8, u16, u32; Zephyr include/zephyr/dfu/mcuboot.h). |
| | minor | int32 | 0..255 | |
| | revision | int32 | 0..65535 | |
| | build | int64 | 0..4294967295 | Ordered after revision; a build number is not "newer" across a changed revision. |
| SignedManifest | body | bytes | exactly 108 | The signed bytes, as sent, byte for byte (manifest.md). Never re-encoded. |
| | key_id | int64 | 0..4294967295 | Which of the application's public keys verifies the signature. Outside the signed bytes: a wrong id fails the check, it cannot make a bad signature good. |
| | signature | bytes | 64 in v1 | Signature over body. The algorithm is named inside body. |
| DeviceInfo | product_id | bytes | exactly 16 | The build family: what the firmware design calls build name, board and chip, as one identifier chosen by the product. |
| | hw_rev | int32 | 0..31 | Hardware revision number of this board. |
| | running_version | Version | | Version of the running image. |
| | security_floor | int64 | 0..4294967295 | The lowest security_version the device accepts (journal.md section 6). |
| | running_confirmed | bool | | True when the running image is confirmed; false in a trial boot. |
| | capabilities | int32 | bit set, 0..2147483647 | Bit 0 resume at an offset, 1 trial boot, 2 rollback in a trial, 3 signature algorithm 1 (Ed25519), 4 signature algorithm 2 (ECDSA P-256), 5 host confirm mode, 6 self confirm mode. Others zero. |
| | max_chunk | int32 | 16..240, multiple of 16 | The largest chunk the device takes now: min(its staging buffer, the link's max_message minus 16). |
| | slot_capacity | int64 | bytes, 0..4294967295 | The largest image the target slot holds (trailer excluded). |
| | erase_size | int64 | bytes, 0..4294967295 | Erase unit of the target slot; durable offsets are multiples of it (journal.md section 3). |
| AttemptStatus | attempt_id | sfixed32 | nonzero | Chosen by the updater (below). |
| | state | UpdateState | | |
| | reason | UpdateReason | | UNSPECIFIED (no reason) unless state is ROLLED_BACK, FAILED, or a refusal is being reported. |
| | offset | int64 | 0..size | Bytes of the image the device holds. Live while the device runs; after a restart the last durable offset. |
| | size | int64 | 1..slot_capacity | Image size from the manifest. |
| | previous_version, target_version | Version | | Version running when the attempt began, and the offered one (named from and to in the first draft; AIP-140 refuses prepositions in field names). |
| | image_digest | bytes | exactly 32 | SHA-256 of the image, from the manifest. The updater compares it with its own. |
| | security_version | int64 | 0..4294967295 | From the manifest. |
| | reset_reason | int32 | 0..7 | For ROLLED_BACK: why the boot that found the rollback happened (platform.md, tpp_updates_reset); else 0. |

An attempt_id is a nonzero 32-bit number that the updater picks at random for each decision to offer a release to a device (never derived from the device or the release, so that a retry of a failed release is a new attempt). A collision is a chance of 8 in 2^32 against the history of 8; it is detected, not trusted: an offer whose attempt_id exists with another manifest is answered with the status ALREADY_EXISTS (service.md section 5). The same attempt_id with the same manifest is a repeat of the offer, also after the attempt ended; to offer an image again the updater picks a new attempt_id.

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
| UNSPECIFIED | 0 | | No reason. This is the first design's NONE: AIP-126 wants the zero value to be UNSPECIFIED. |
| BUSY | 1 | refusal | The application's precheck says not now. |
| BATTERY_LOW | 2 | refusal | The application's precheck says the battery is too low. |
| ATTEMPT_ACTIVE | 3 | refusal | Another attempt has not ended; the response names it. |
| TRIAL_PENDING | 4 | refusal | The running image is not confirmed; ESP-IDF itself refuses to begin then (esp_ota_ops.h, ESP_ERR_OTA_ROLLBACK_INVALID_STATE). |
| TOO_MANY_FAILURES | 5 | refusal | Five attempts failed since the last restart (threats.md section 4). |
| BAD_MANIFEST | 6 | refusal | Length, magic, layout, a nonzero reserved bit or a flag bit other than DEFLATE, size zero. |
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
| UNSUPPORTED_ALG | 17 | refusal | digest_alg or sig_alg is not supported by this device's crypto, or flags has DEFLATE and the device has no inflater (manifest.md section 3). |
| UNSUPPORTED_PLATFORM | 18 | refusal | The platform cannot boot a slot once on trial (capability bit 1 clear): an image taken could not be rolled back, so none is taken. |
| SAME_IMAGE | 19 | refusal | The version equals the running version and the digest equals that of the last confirmed attempt, or the device has no such digest to compare (manifest.md section 3): a repeat would only wear the flash. |
| CANCELLED | 20 | failure | CancelUpdate. |
| DIGEST_MISMATCH | 21 | failure | The digest read back from the slot differs from the manifest; or a deflated image's stream is damaged, gives more than image_size bytes, or ends before image_size (transfer.md section 9). |
| SIGNATURE_RECHECK | 22 | failure | The signature failed again at apply (journal.md section 5). |
| SLOT_ERROR | 23 | failure | A write, read or erase of the slot failed. |
| PLATFORM_REJECTED | 24 | failure | The platform's own image check refused the slot (for example esp_ota_end, ESP_ERR_OTA_VALIDATE_FAILED). |
| STORE_ERROR | 25 | failure | The journal could not be written, or a record of an unknown state was read, or a log is damaged and every offer is refused (journal.md section 2, Evolution). |
| BOOT_ERROR | 26 | failure | The boot interface refused to mark the slot. |
| TRIAL_RESET | 30 | rollback | A reset before the confirm: power, watchdog, panic, brownout or any other. |
| HEALTH_FAILED | 31 | rollback | The application's health hook said no. |
| CONFIRM_TIMEOUT | 32 | rollback | No confirm within the trial timeout. |
| HOST_ROLLBACK | 33 | rollback | RevertUpdate. |
| NOT_SWITCHED | 34 | rollback | The journal says SWITCHING and no trial was seen (states.md section 4). |
| VERSION_MISMATCH | 35 | rollback | The image that booted is not the offered one: its tag, or its version when the platform gives no tag, differs. |

| Decision | Value | Meaning |
| --- | --- | --- |
| UNSPECIFIED | 0 | Never sent. |
| ACCEPTED | 1 | The offer or apply was taken now. |
| ALREADY_ACCEPTED | 2 | The same attempt_id and manifest were taken before, and the attempt may have ended since; nothing starts, and the answer carries the state the attempt has now (service.md section 5). |
| REFUSED | 3 | A policy refusal; reason says which. The status of the reply is still OK (service.md section 4). |

## 3. Requests and responses

| Message | Field | Type | Unit, limit | Meaning |
| --- | --- | --- | --- | --- |
| InspectUpdateStatusRequest | attempt_id | sfixed32 | 0 or an id in the history | 0 asks for the latest attempt. |
| InspectUpdateStatusResponse | device | DeviceInfo | | |
| | attempt | AttemptStatus | absent when the history is empty | The attempt asked for. |
| OfferUpdateRequest | attempt_id | sfixed32 | nonzero | |
| | manifest | SignedManifest | | |
| | preferred_chunk | int32 | 0 or 16..240, multiple of 16 | A hint; 0 means no wish. The device picks chunk_size. |
| OfferUpdateResponse | decision | Decision | | |
| | reason | UpdateReason | | UNSPECIFIED unless REFUSED. |
| | state | UpdateState | | State after the call. |
| | offset | int64 | 0..4294967295 | Where the updater continues. 0 for a fresh attempt. For an ended attempt, its last durable offset: nothing is to be sent. |
| | chunk_size | int32 | 16..max_chunk, multiple of 16; 0 when refused or when the attempt has ended | The chunk size the updater uses until this attempt ends. |
| | current_attempt_id | sfixed32 | | The attempt that blocks the offer, when reason is ATTEMPT_ACTIVE. |
| | retry_delay | Duration | 0..86400 s | A hint for BUSY and BATTERY_LOW; 0 means unknown. It was retry_after_s: AIP-142 asks for a Duration and AIP-140 refuses "after". |
| UploadImageRequest (one item) | attempt_id | sfixed32 | nonzero | The attempt this chunk belongs to. |
| | offset | int64 | 0..size minus 1 | Position of the first byte of data in the image. |
| | data | bytes | 1..chunk_size, at most 240; a multiple of 16 unless it ends the image | The chunk. The item has at most 14 bytes of header (5 for attempt_id, 6 for offset, 3 for the data tag and length), so 206 bytes at 192. |
| UploadImageResponse | attempt_id | sfixed32 | | |
| | stored_offset | int64 | 0..4294967295 | Offset held by the device when the stream ended. |
| | state | UpdateState | | |
| | reason | UpdateReason | | UNSPECIFIED, or BUSY or BATTERY_LOW when the precheck refused the call at its first item; stored_offset is then unchanged. |
| | retry_delay | Duration | 0..86400 s | A hint with that reason. |
| ApplyUpdateRequest | attempt_id | sfixed32 | | |
| | reboot_delay | Duration | 0, or 200 ms..60 s | Wait between the trial mark and the restart, which come in the polls after the read-back (the reply came long before), so that the SWITCHING event and the last ACKs are sent. 0 means the device default (1 s). It was reboot_delay_ms (AIP-142). The proto bounds it at 60 s; the 200 ms floor is the device's check. |
| ApplyUpdateResponse | decision | Decision | | ACCEPTED, ALREADY_ACCEPTED or REFUSED (reason BUSY, BATTERY_LOW, TRIAL_PENDING). |
| | reason | UpdateReason | | |
| | state | UpdateState | | READY, for ACCEPTED and for ALREADY_ACCEPTED while the read-back runs: ACCEPTED means that the cheap checks passed, not that the slot is switched. The outcome (SWITCHING and a restart, or FAILED) is learned from PublishUpdateEvent or InspectUpdateStatus, never from this reply (states.md section 2, What may block). A repeat after the switch has begun carries SWITCHING, TRIAL or CONFIRMED. |
| ConfirmUpdateRequest | attempt_id | sfixed32 | | |
| ConfirmUpdateResponse | state | UpdateState | | TRIAL when the device still waits for its health check, CONFIRMED when done. |
| RevertUpdateRequest | attempt_id | sfixed32 | | |
| RevertUpdateResponse | state | UpdateState | | ROLLED_BACK; the restart follows the reply by 1 s. |
| CancelUpdateRequest | attempt_id | sfixed32 | | |
| CancelUpdateResponse | state | UpdateState | | FAILED with reason CANCELLED, or the state the attempt already had when it had ended. |
| ReplayUpdateAttemptsRequest | max_count | int32 | 1..32 | Newest first. |
| ReplayUpdateAttemptsResponse (one reply item) | attempt | AttemptStatus | | One ended or active attempt; the offset of an ended attempt is the last durable one. |
| PublishUpdateProgressRequest (topic) | attempt_id, state | sfixed32, UpdateState | | The proto marks state OUTPUT_ONLY (core::0216::state-field-output-only asks for it on every field named state), the other fields REQUIRED. |
| | offset, size | int64 | 0..4294967295 | At most one per second and per 5 percent. |
| PublishUpdateEventRequest (topic) | attempt_id, state, reason | sfixed32, UpdateState, UpdateReason | | Sent at READY, SWITCHING, TRIAL, CONFIRMED, ROLLED_BACK, FAILED. |
| | running_version | Version | | The version running when the event was made. |

The responses of the two topics are empty messages that are never sent (generator.md 12.2). Worst encoded sizes, as the generator computes them (max_size in the contract): UploadImageRequest 254 (240 bytes of data; 206 at the default chunk of 192), OfferUpdateRequest 193, InspectUpdateStatusResponse 170, ReplayUpdateAttemptsResponse 101, every other message under 50.

## 4. Where the proto differs from the first draft of these tables

The proto passes `kiln -D warnings` with no rule turned off and is generated by the plugin of this repository. Every difference below was forced by a rule; the tables above already show the proto's names and types. Nothing of the semantics changed.

| Draft | Proto | Rule that forced it |
| --- | --- | --- |
| GetUpdateStatus (and its Request and Response) | InspectUpdateStatus | A name that starts with Get is a standard Get of a resource: core::0131::request-name-required, request-unknown-fields, response-message-name, method-signature and http-uri-name. "Read" is a synonym of Get (core::0131::synonyms). |
| ListUpdateAttempts | ReplayUpdateAttempts (as the starter's ReplayReadings) | A name that starts with List is a paginated unary List: core::0132::request-parent-required, core::0158::request-page-size-field, request-page-token-field, response-next-page-token-field, response-unary. |
| RollbackUpdate | RevertUpdate | Rollback is the AIP-162 method of a revision: core::0162::rollback-request-name-field, rollback-request-revision-id-field, rollback-response-message-name. |
| uint32, fixed32 | int32 or int64 with a bound, sfixed32 for the attempt_id | core::0141::forbidden-types. A value of the full range of 32 bits (key_id, build, security_floor, security_version, offsets and sizes, capacity) is an int64 bounded to 0..4294967295, which is 5 bytes encoded like a uint32; a small one is an int32 bounded. attempt_id keeps 4 bytes and all 32 bits as sfixed32 (it may read negative in a language with signed types; only nonzero matters). |
| from_version, to_version | previous_version, target_version | core::0140::prepositions. |
| retry_after_s, reboot_delay_ms | retry_delay, reboot_delay, both google.protobuf.Duration | core::0140::prepositions ("after"); AIP-142 asks for a Duration. A Duration is at most 22 bytes (24 as a field) where a uint32 was 5. |
| Reason NONE = 0 | UPDATE_REASON_UNSPECIFIED = 0 | core::0126::unspecified: the first value of an enum is NAME_UNSPECIFIED. It means "no reason". |
| The field state in the two topic messages REQUIRED | OUTPUT_ONLY | core::0216::state-field-output-only. |
| A chunk of 16 to 4096 bytes | 16 to 240 | The generator checks every message against max_message 256 (generator.md 8): 240 bytes of data are 254 bytes encoded in UploadImageRequest. The draft's 4096 could not fit its own 256. The default of 192 is unchanged (206). A larger chunk needs a larger max_message in link.yaml, which is a decision for the owner. |
| Two channels (control, transfer) | Three: control (1), transfer (2), history (3) | generator.md 12.3 rule 5 warns when a stream shares its channel: a stream holds the in-flight position of its channel (spec.md 7.7), so a status read would answer WOULD_BLOCK during a replay. Three channels is 1 to 3, the default link count of 4 (channels_needed 4). |

Also added, not forced: `idempotency_level` IDEMPOTENT on the calls and the topics, no NO_SIDE_EFFECTS option (the two reads have a GET binding and kiln derives them as read only); the facts of kiln are method_class custom for every method, read_only true for InspectUpdateStatus and ReplayUpdateAttempts. A custom method has an HTTP binding with a suffix of its own name (core::0136::http-uri-suffix); nothing serves HTTP. The journal record of journal.md keeps the names from_version and to_version: it is not a proto message. CheckUpdate is not in the proto and nothing is reserved for it.

The sizes the generator computes (max_size of each message, the contract file): UploadImageRequest 254, OfferUpdateRequest 193, InspectUpdateStatusResponse 170, ReplayUpdateAttemptsResponse 101, OfferUpdateResponse 44, UploadImageResponse 39, the rest under 30. The largest is 254, at most 256.
