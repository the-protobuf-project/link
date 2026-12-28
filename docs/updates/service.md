# Updates: the service

Status: design. The field tables are in [messages.md](messages.md); this file says what each RPC does, how it ends and how it is repeated. The service name is a working name: `tpp.updates.v1.Updates`, C prefix `updates_link`. Method names are a verb and a noun, as generator.md 12.2 asks, and each request and reply is a message of its own.

## 1. The service in one table

| Member | Kind (spec.md 7.1, 7.7) | Direction | Channel | Deadline | Purpose |
| --- | --- | --- | --- | --- | --- |
| InspectUpdateStatus | unary call | updater to device | control | 2 s | Read what the device is, what it runs and the state of an attempt. The first call of every session. |
| OfferUpdate | unary call | updater to device | control | 5 s | Hand over a signed manifest. The device checks it and answers ACCEPTED, ALREADY_ACCEPTED or REFUSED with the offset to continue at. |
| UploadImage | client stream: ITEMs then END, one REPLY | updater to device | transfer | 600 s, up to 2097 s | Send chunks, each with its offset. One call is one segment of the transfer. |
| ApplyUpdate | unary call | updater to device | control | 60 s | Check the state, the precheck, the stored manifest and its signature again; answer ACCEPTED with state READY. The read-back of the slot, the SWITCHING record, the trial mark and the restart follow in the device's polls (states.md section 2). The deadline is never the limit, because the call returns after one signature check; the limit that mattered was the retry budget of the REQUEST, 12.4 s (spec.md 6.5), which a read-back inside the call could pass. |
| ConfirmUpdate | unary call | updater to device | control | 5 s | The updater's part of the confirm of a trial boot. |
| RevertUpdate | unary call | updater to device | control | 5 s | Give up a trial boot: roll back and restart. |
| CancelUpdate | unary call | updater to device | control | 5 s | End an attempt before the switch. |
| ReplayUpdateAttempts | server stream | updater to device | history | 10 s | The history of the device, newest first. |
| PublishUpdateProgress | topic, best effort | device to updater | control | none | Offset and state while an attempt runs. |
| PublishUpdateEvent | topic, acknowledged | device to updater | control | none | A change of state that the updater should not miss. |
| CheckUpdate (later, not in the first code) | unary call | device to updater | control | 5 s | The device announces its facts and asks whether there is an offer; the answer is a manifest or none. Makes a pull model possible (tracking.md section 6). |

Three channels, each with a reason (spec.md 7.7: a stream holds the in-flight position of its channel while an item is in flight, so another acknowledged message on that channel answers WOULD_BLOCK; generator.md 12.3 rule 5 warns about it). The control channel carries the unary calls and the two topics. The transfer channel carries UploadImage alone: with the transfer on the control channel a CancelUpdate or a status read would answer WOULD_BLOCK during the transfer. The history channel carries ReplayUpdateAttempts alone, for the same reason: a replay on the control channel would block the status reads for as long as it runs. The first draft had two channels and the replay on the control channel; the generator's warning showed the flaw. The ids come from the lock in order of full name, new entries appended (generator.md 4.2): ApplyUpdate 32 to UploadImage 41 (updates/link.lock). A product that already uses channels 1 to 3 needs a link built with at least three more channels (spec.md section 13: default 4, at most 16); the channels of updates/link.yaml are 1 to 3 and the application renumbers them.

The link.yaml of the proto is updates/link.yaml (max_message 256, C prefix updates_link): the channels are 1 control, 2 transfer, 3 history, and the deadlines are those of the table above. Channels and deadlines are not in the lock: they may change without a new id.

## 2. The normal course of an update

1. Updater opens the session and calls InspectUpdateStatus. It learns the device facts and any attempt in the journal.
2. The rollout policy says offer (rollout.md). The updater picks an attempt_id and calls OfferUpdate. The device checks the manifest (manifest.md section 3) and answers ACCEPTED with offset 0 and a chunk_size.
3. The updater opens UploadImage and sends ITEMs from the offset. The device stages each chunk, writes it, consumes it, and the next grant arrives. Progress topics come about once a second.
4. After the last byte the updater sends END. The device answers the REPLY with the stored offset, then verifies the digest by reading the slot back (state VERIFYING), and publishes the event READY.
5. The updater calls ApplyUpdate. The device checks the stored manifest and its signature again and answers ACCEPTED, still in state READY. Then, in its polls, it reads the slot back, writes the journal, marks the slot for one trial boot, waits reboot_delay and restarts; a failed read-back ends the attempt FAILED, which the updater learns from the event or the status. ACCEPTED does not mean switched.
6. The session is lost (PEER_RESTART). The updater reconnects and calls InspectUpdateStatus: state TRIAL and the new version.
7. The updater calls ConfirmUpdate. The device confirms when its health hook says yes, now or after its healthy time (states.md section 5). Event CONFIRMED.
8. Any restart before the confirm rolls back by the platform's own rule; the device reports ROLLED_BACK with the reason on its next boot.

## 3. Status codes

Statuses are those of google.rpc.Code as spec.md 7.5 lists them. The ones a device sends from its handler:

| Status | When the device sends it |
| --- | --- |
| OK | The call was processed. A policy refusal is also OK (section 4). |
| INVALID_ARGUMENT | A field is out of its limit: attempt_id 0, a chunk of 0 bytes or longer than chunk_size, a chunk that is not 16-aligned and does not end the image, offset plus length beyond size, reboot_delay out of range, max_count out of range. |
| NOT_FOUND | The attempt_id is in neither the journal nor the history. |
| ALREADY_EXISTS | The attempt_id exists with a different manifest. |
| FAILED_PRECONDITION | The state does not allow the call (apply when not READY, confirm when not in a trial), or an upload call is already open. |
| OUT_OF_RANGE | A chunk starts beyond the stored offset: a gap. The call ends; the updater reads the status. The glue answers it, not the core (below). |
| ABORTED | The attempt ended while the call ran (CancelUpdate during an upload). |
| DATA_LOSS | The slot or the journal failed during this call. The attempt is FAILED with the matching reason. (A failed read-back at apply happens after the reply and is not a status: the attempt is FAILED with DIGEST_MISMATCH or SLOT_ERROR.) |
| UNAVAILABLE | An UploadImage call arrives while chunks of an earlier call are still being written: a pause; the updater reads the status until the offset stops rising and tries again (transfer.md section 3). |
| UNIMPLEMENTED | Not sent by the handler: Link answers it for an id the device does not have (spec.md 7.5). |
| INTERNAL | The core met a state that cannot happen. The attempt is FAILED with STORE_ERROR and the device logs a counter. |

Which layer answers what. The core returns its own results (platform.md section 1), not statuses, and for a chunk it cannot take it returns one result, INVALID_ARGUMENT, whatever the fault: a gap, a chunk that is too long, one beyond the image, one that is not 16-aligned. The service glue (the layer that holds the call, and the only one that knows the offset it expects) turns the results into the statuses above and checks the gap itself, before it gives the chunk to the core: the expected offset is the stored offset plus the chunks staged for the call, and a chunk that starts beyond it ends the call with OUT_OF_RANGE. Every other fault of a chunk stays INVALID_ARGUMENT. A runtime that leaves the gap to the core would answer INVALID_ARGUMENT for it, which the table above does not allow; the glue's check comes first and the core's is a second line of defence.

At the updater, Link adds DEADLINE_EXCEEDED, CANCELLED, UNAVAILABLE, RESOURCE_EXHAUSTED and INVALID_ARGUMENT from its own final ACKs (spec.md 7.5). UNAVAILABLE and DEADLINE_EXCEEDED mean "the device may or may not have acted": the updater reads the status before it repeats anything.

## 4. A refusal is an answer, a fault is a status

The device doing its job can say no: a version that is too old, a battery that is too low, a key it does not know. Those come back as status OK with decision REFUSED and a reason (messages.md section 2), so the reason travels in a typed field and is recorded by the updater as an outcome. A status other than OK means the request could not be processed. Link's own BUSY (a final ACK that makes the sender resend up to 8 times and then fail with RESOURCE_EXHAUSTED, spec.md 6.6) is for a moment of no free slot, never for "not now": the device never answers BUSY at the Link level because of the battery or the application.

## 5. Idempotency: every step can be repeated after a lost reply

| Call | Key of a repeat | When the first call took effect | When it did not |
| --- | --- | --- | --- |
| InspectUpdateStatus, ReplayUpdateAttempts | none, read only | Same data, live. | Same. |
| OfferUpdate | attempt_id, then the manifest | The same attempt_id is a repeat and a new attempt_id is a new attempt, whatever state the first one has reached. An id that is the latest attempt's or is in the history, with the same manifest, is answered before the precheck and the checks of manifest.md section 3: ALREADY_ACCEPTED with the state the attempt has now, live or ended (reason UNSPECIFIED, current_attempt_id 0; for an ended attempt chunk_size 0 and the offset of its record), and nothing starts, so a lost reply costs nothing and a repeat never runs a confirmed or rolled-back attempt again. The manifest is compared byte for byte against the stored blob when the blob names that attempt (its attempt_id and CRC match the record), otherwise by image_digest, size, to_version and security_version of the record. The same id with another manifest: status ALREADY_EXISTS. To offer an image again, a rolled-back one for example, the updater picks a new attempt_id. | A fresh offer: a new attempt_id, or an id that the history no longer holds (judged by manifest.md section 3 as any offer). |
| UploadImage item | attempt_id and offset | offset equal to the stored offset: written. offset plus length at most the stored offset: dropped, counted, OK. offset below the stored offset and the end beyond it: only the part from the stored offset on is written. Beyond the stored offset: OUT_OF_RANGE. | The same chunk is sent again. |
| UploadImage call | attempt_id | After UNAVAILABLE the updater reads the status and starts a new call at the stored offset. A call that starts while staged chunks remain gets UNAVAILABLE at once. | Same. |
| ApplyUpdate | attempt_id | READY with the read-back running, SWITCHING, TRIAL or CONFIRMED of that attempt: ALREADY_ACCEPTED with the state. | READY: the checks run, ACCEPTED, the read-back starts. |
| ConfirmUpdate | attempt_id | CONFIRMED: OK with CONFIRMED. ROLLED_BACK or FAILED: FAILED_PRECONDITION. | In a trial: the host's confirm is recorded. |
| RevertUpdate | attempt_id | ROLLED_BACK: OK with that state. CONFIRMED: FAILED_PRECONDITION (a rollback after a confirm is a new offer of an older image, which the rules of manifest.md section 3 judge). | In a trial: rolled back. |
| CancelUpdate | attempt_id | Ended attempts: OK with the state they have. | OFFERED to READY: FAILED with CANCELLED. SWITCHING and TRIAL: FAILED_PRECONDITION. |
| The two topics | attempt_id, state, offset | A copy is harmless. | The updater reads the status on connect, so a lost event costs nothing but delay. |

The Link CANCEL of an UploadImage call, its deadline, and the loss of the session never end the attempt: they pause the transfer. Only CancelUpdate, a failure, or the switch end it.

## 6. Busy and on battery

The application supplies a precheck hook (platform-app.md section 1). The device calls it at OfferUpdate, at the first item of each UploadImage call and at ApplyUpdate. It returns OK, BUSY or BATTERY_LOW. At OfferUpdate and ApplyUpdate a refusal is decision REFUSED with that reason and retry_after_s from the hook. At the first item of an upload call a refusal ends the call with status OK, the unchanged stored_offset, the reason and retry_after_s in UploadImageResponse (a refusal is an answer, section 4); the attempt stays and the updater tries again later. While chunks flow the device does not abort for the battery: a flash erase on a low battery is a risk that the journal survives and that the product accepts by its threshold (an open question for the owner, plan.md Q6).
