# Updates: tracking everything

Status: design. What is recorded on the device is in [journal.md](journal.md); the topics are in [messages.md](messages.md). Nothing here needs a fleet service or a database: a device keeps a bounded history, the updater keeps a record of each attempt through a sink that the application supplies, and a reconnect rebuilds the picture from the device.

## 1. On the device

| What | Where | Bound | Holds |
| --- | --- | --- | --- |
| The active attempt | The journal | One attempt; the ring keeps recent records | attempt_id, state, reason, durable offset, size, digest, both versions, security_version, uptime_s, floor. |
| Ended attempts | The history | 8 by default (4 to 32), newest kept | The record of each end: the same 96 bytes. |
| Counters | RAM, lost at restart | A few u32 | Chunks written, chunks dropped as duplicates, gaps, offers refused by reason, hook calls, journal records skipped for a bad CRC. Read through the application; not on the wire in v1. |

The device keeps no wall time and no log text. It cannot say when an attempt ran, only in which order and how long after boot (uptime_s). Times are the updater's.

## 2. On the updater, for each device

The host library keeps one record of each attempt in memory and gives every change to a sink that the application supplies (a callback; a file, a database or nothing). The first code has no store of its own. The record:

| Field | Meaning |
| --- | --- |
| device_id | The application's name for the device (a string chosen by the application; the policy uses it, rollout.md). |
| attempt_id, release_id | The attempt, and the release of the updater's catalog it came from. |
| decision | The policy's answer: offer or hold, with its reason (rollout.md section 4), and the bucket. |
| versions | from, to, and the version that ran at each later read. |
| state, reason | The latest state read from the device or from an event; the reason of a refusal or an end. A refused offer is the exception: its reply carries the state of the device's latest attempt (IDLE when it has none), which is another attempt's, so the record of the refused attempt does not take it. The C host leaves state unset (0) and the Kotlin host sets FAILED; both set the reason of the refusal. |
| offset, size, bytes_sent, segments, resends | Progress: the device's offset, the bytes the updater sent, the number of UploadImage calls, and bytes sent that the device already had. |
| times | The updater's wall clock in UTC milliseconds: planned, offered, first byte, last byte, verified, applied, trial seen, ended; and the time of the last event of any kind. |
| link errors | The last 8 Link statuses with the call that got them (UNAVAILABLE, DEADLINE_EXCEEDED, RESOURCE_EXHAUSTED and the rest), each with its time. |
| outcome | One of the outcomes of the table below, and the reason that goes with it. |

The outcomes, with the numbers of tpp_updates_outcome of the C host (run.h); the example host of the Kotlin repository prints the same numbers, and NONE (0) is a run that is still going. "Both" means the C and the Kotlin host.

| # | Outcome | Given when |
| --- | --- | --- |
| 1 | confirmed | The device says CONFIRMED for the attempt (a read, an event or the history). Both. |
| 2 | rolled back | The device says ROLLED_BACK for the attempt; the reason is the device's. Both. |
| 3 | failed | The device says FAILED before the switch, or refuses ApplyUpdate (the C host first waits out BUSY and BATTERY_LOW); the reason is the device's. Both. |
| 4 | cancelled | The device says FAILED with reason CANCELLED. Both. |
| 5 | stalled | Three segments in a row sent a chunk and gained no byte. Both. |
| 6 | unreachable | No session, or no answer, within the limits of the run. C: connect_ms (60 s by default), total_ms (1 hour) or 200 failed status reads in a row. Kotlin: the device does not come back within its timings. |
| 7 | refused | The offer was refused with a reason of 1 to 19 (messages.md section 2) and was not worth waiting for: BUSY and BATTERY_LOW are asked again for up to 10 minutes (C). The C host gives this outcome. The Kotlin library records outcome failed with that reason, and its example host prints 7 when the reason is 1 to 19. |
| 8 | unknown | The device has no record of the attempt: it is not the latest and the history of 8 does not hold it. Both. The reason is 0. |
| 9 | foreign | C only: the latest attempt of the device is another one and still active (OFFERED to TRIAL); it is not touched and the offer is not made. The reason field holds that attempt_id. The Kotlin host does not look first: its offer is refused ATTEMPT_ACTIVE (outcome 7 as above). |
| 10 | ready | The run was asked not to apply and the image is READY. The Kotlin library gives no outcome to such a record; its example host reports 10 from the state READY when the run stops. |
| 11 | trial | The run was asked to wait in the trial and the new image runs, unconfirmed. Kotlin as for 10, from the state TRIAL. |
| 12 | unsupported | Kotlin only: the session has no streaming, or the device has no table of updates; the C host has no such outcome. |

An attempt of the updater has two more states that the device does not have: PLANNED (a decision to offer, no offer yet) and WAITING (offered, session lost, waiting for the device to return). They are the updater's own and are never sent.

## 3. What the topics are for

| Topic | Delivery | Sent when | What the updater does |
| --- | --- | --- | --- |
| PublishUpdateProgress | best effort | While DOWNLOADING and VERIFYING, at most once a second and at each 5 percent of the image | Shows progress. A lost one costs nothing. It never decides anything. |
| PublishUpdateEvent | acknowledged | At READY, SWITCHING, TRIAL, CONFIRMED, ROLLED_BACK and FAILED | Writes the change to the record at once and may act (ApplyUpdate after READY is the updater's choice, not the device's). When the session is lost before the final ACK, the event may or may not have arrived (spec.md 7.6 item 6): the updater never relies on getting every event. |

## 4. How an updater that connects learns the state

Always the same two reads, in this order, whatever the updater believes: InspectUpdateStatus (the device, and the latest attempt), then ReplayUpdateAttempts with max_count 8 when the attempt_id of the latest is not the one in the record, or when the record has an open attempt that is not the latest.

| What the record says | What the device says | The updater does |
| --- | --- | --- |
| No open attempt | IDLE, or an end state it already recorded | Nothing. |
| No open attempt | An end state of an attempt it does not know, or an active attempt | Records an attempt of unknown origin (another updater, or a lost record): attempt_id, state, versions. It does not touch it; ConfirmUpdate and the others are only for attempts the updater owns. |
| An open attempt, DOWNLOADING | The same attempt, DOWNLOADING or OFFERED | Resumes at the device's offset (transfer.md section 1). |
| An open attempt, DOWNLOADING or READY | An end state of the same attempt (FAILED, CANCELLED, ROLLED_BACK) | Closes the record with that outcome and reason. |
| An open attempt | IDLE and no such attempt in the history | The history lost it (more than 8 attempts later, or a wiped store): records outcome unknown. |
| SWITCHING, waiting | TRIAL, with the version offered | Calls ConfirmUpdate (when its mode needs the host). |
| SWITCHING, waiting | READY | The read-back runs, or a power cut ended it before the switch: calls ApplyUpdate again (a repeat is answered ALREADY_ACCEPTED while it runs, service.md section 5). |
| SWITCHING, waiting | ROLLED_BACK with NOT_SWITCHED or TRIAL_RESET | Records the rollback and the reason; the policy decides whether to offer again (rollout.md). |
| SWITCHING, waiting | The old version, nothing recorded for the attempt | Not possible in a correct device; recorded as outcome unknown and counted. |
| TRIAL | CONFIRMED | Closes the record: confirmed. |

## 5. A rollback while nobody was connected

The old image rewrites the journal at its first start after the revert (states.md section 4, rows 3, 5 and 6): ROLLED_BACK with a reason (TRIAL_RESET for a reset in the trial, with the reset reason of boot info in the flags of the record, NOT_SWITCHED when the trial never began, VERSION_MISMATCH, HEALTH_FAILED, CONFIRM_TIMEOUT). The end record also goes to the history. When the updater next connects, section 4 reads it. The device sends no event for it on its own: an acknowledged event with no peer would be lost, and keeping a flag "reported" would cost a flash write for each. The rule is pull on connect; the events are a convenience while connected.

A device that is only ever reachable for short sessions (a battery device that wakes, reports and sleeps) works the same way: its updater runs the two reads of section 4 at each wake. Because a deep sleep is a restart and a restart in the trial is a rollback, such a device holds keep-awake in a trial, which the application must be able to afford (states.md section 5; the firmware design makes the same rule).

## 6. A pull model (later)

The device may call CheckUpdate (service.md section 1) to say what it is and ask for an offer; the updater answers with a manifest or none, after running the policy. This is how a device behind a broker (MQTT, spec.md 4.7) is updated without the updater opening a session to it. The answer is the same signed manifest, and OfferUpdate follows as in the push model. It is not in the first code; it needs only the same policy function, a call in the other direction and a rate limit on the device (one call per hour is the proposal).
