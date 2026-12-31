# Updates: moving the image

Status: design. Fields are in [messages.md](messages.md), calls in [service.md](service.md). Link's rules used here: spec.md 7.4 (calls and deadlines), 7.6 (what is guaranteed), 7.7 (streams and credit), 8.7 (session lost).

## 1. Segments

The image travels in one or more calls of UploadImage. A call is one segment: it has a deadline of at most 2,097,151 ms (spec.md 7.7), and it ends at END, at its deadline, at a Link cancel, or when the session is lost. The attempt does not end with the call. The updater runs this loop:

1. Read the device's offset: from OfferUpdateResponse, or InspectUpdateStatus after a reconnect. This number is the truth; the updater's own count of bytes sent is not (spec.md 7.6 item 7).
2. Open UploadImage. The REQUEST has no payload (spec.md 7.7, table of methods), so the first item names the attempt.
3. Send items from the offset, each with its own offset, while Link has credit; wait for CAN_SEND when it has none.
4. At the end of the image send END and read the REPLY: stored_offset equal to size means the device has everything.
5. If the call ends in any other way, go to step 1. The updater counts consecutive segments that gained no byte; at 3 it stops and records the attempt as stalled (it is not a device state). An answer UNAVAILABLE from the device is a pause and not a segment (section 3).

## 2. Chunk size

| Rule | Value | Why |
| --- | --- | --- |
| Default chunk | 192 bytes | The size the firmware design uses (its docs/design/updates-and-security.md, 12.6); an item is then 206 bytes, which fits one Bluetooth unit of 244 and the 256 of the starter. |
| Multiple of 16 | Every chunk except the one that ends the image | ESP-IDF asks for 16-byte alignment of data when flash encryption is on (esp_ota_ops.h, esp_ota_write_with_offset). The offsets stay multiples of 16, so a resume never starts inside a 16-byte unit. |
| Upper bound | min(device max_chunk, max_message minus 16), which is at most 240 at the max_message of 256 (the proto bounds data at 240: UploadImageRequest is then 254 bytes) | An item has at most 14 bytes of header; 16 leaves room. A larger chunk means fewer round trips, but staging memory is stages times chunk. |
| Who decides | The device, in OfferUpdateResponse.chunk_size, from the updater's hint | The device knows its RAM and the size of its slot's write buffer (for Zephyr, CONFIG_IMG_BLOCK_BUF_SIZE of flash_img_context). |

An item is one acknowledged message, so a chunk costs ITEM and ACK, where a unary call would cost REQUEST, ACK, REPLY and ACK (spec.md 7.1, 7.3). With one acknowledged message in flight on a channel, throughput is chunk size divided by the round trip; the firmware design estimates 41 to 328 seconds for 1 MiB over Bluetooth with its unary carrier. An item needs about half the messages of a unary call per chunk. Nothing was measured here.

## 3. Staging, credit and back-pressure

| Step | Who | What |
| --- | --- | --- |
| 1 | Link at the device | Delivers an ITEM to the item handler of the generated service (a copy is the handler's job: the core stores nothing, spec.md 7.7, Memory). |
| 2 | Updates core | Copies the chunk into a free staging buffer and returns OK. Link sends the final ACK. It never writes flash inside the handler. |
| 3 | Updates core, in its poll | Takes the oldest staged chunk, checks its offset (service.md section 5), calls slot write, and when the write returned calls consume for that item. |
| 4 | Link | The grant is built when consumed has moved far enough (spec.md 7.7 rule 3) and goes to the updater; the updater may send more. |

The device keeps S staging buffers of chunk_size bytes (default S = 2, so 384 bytes at 192). Link lets the sender have up to W unconsumed items, with W the stream_window of the device, so S must be at least W. The core checks this when the link is configured and refuses (INVALID_ARGUMENT) a stream_window above S. A slow flash makes the grant late and the updater waits; nothing overflows, and no BUSY is used. Staging belongs to the attempt, not to the call. When a call ends (a Link CANCEL, its deadline, or the loss of the session) the staged chunks are still written. The core closes its record of the open call on CALL_CANCELLED, CALL_EXPIRED and SESSION_LOST (spec.md 8.7 frees a served call on a session loss with no CALL_EXPIRED), so a new call is not refused for an old one. A new UploadImage that arrives while chunks of an earlier call are still staged would have a fresh credit of W and no free buffer, and the core cannot answer BUSY, so it answers the REQUEST at once with UNAVAILABLE. The updater reads InspectUpdateStatus until the offset stops rising and opens the call again. The poll does at most one slot operation or one verify block (at most 1 KiB read) per call, then returns, so Link's timers run between operations (spec.md 1, every entry point runs due timers first).

What a device implementation must do. The credit of an upload follows the flash write, not the return of the handler: the handler takes the item (it is staged) and the consume of that item is made when the core has written its chunk. A chunk that was stored before (a repeat, no write) is consumed at once. Where the runtime consumes by itself when a handler returns OK, the glue must stop that and give the credit back chunk by chunk. The generated C poll does consume at once (generator.md 12.9): runtime-cpp therefore attaches a node first in the hub, so that its poll runs before the generated one, which sets to zero the count of taken items of the UploadImage slots and calls tpp_link_consume for each chunk the core wrote (updates/service/service.c, taker_poll and svc_upload_poll; the count is a private field of the generated slot, so the node breaks with a change of the generated service). A runtime that can defer (C++ with in.keep(), generator.md 12.6) needs no such node. Without it the window W is not held back by the flash: the grant returns at once, the updater sends the next items, the core has no free staging buffer and the glue answers them BUSY; Link then sends each again after 100 ms, 200 ms and so on, and ends the call with RESOURCE_EXHAUSTED after the ninth send (spec.md 6.6), so the transfer goes in steps and ends calls for nothing.

## 4. A session that ends in the middle of a chunk

| What was in flight | After the loss | Offset the device reports |
| --- | --- | --- |
| Fragments of an item, not all received | Link drops the partial message (spec.md 6.2). Nothing reached the handler. | Unchanged. |
| An item delivered, its final ACK lost | The device has it. The sender does not know. | Includes the chunk. The updater sends from the reported offset, so nothing repeats. |
| Items staged, not yet written, session lost | The device writes them anyway: it owns them. | Rises while it drains; the updater asks after the reconnect. |
| The device restarted (power, reset) | The staging buffers and the live offset are lost. | The last durable offset: the last erase boundary crossed (journal.md section 3), at most erase_size bytes behind. |
| The updater restarted | It has no memory of the transfer. | The device's offset; the updater needs only the manifest and the image. |

The updater never assumes that a sent chunk was written, and the device never assumes that the updater received a REPLY.

## 5. Gaps, repeats and overlap

The device accepts a chunk when offset is at most the stored offset. It writes the bytes from the stored offset on (none, when offset plus length is not beyond it). A chunk that starts beyond the stored offset ends the call with OUT_OF_RANGE, and the updater reads the status. The service glue answers it: it compares offset with the next offset it expects (the stored offset plus the chunks staged) before it gives the chunk to the core. The core's own check of a gap returns INVALID_ARGUMENT, as for every chunk it cannot take (service.md section 3), so a glue that leaves the gap to the core answers the wrong status. A chunk of another attempt_id than the call's first item ends the call with INVALID_ARGUMENT. A second UploadImage call while one is open is FAILED_PRECONDITION; one that arrives while staged chunks of an earlier call remain is UNAVAILABLE (section 3). The device never writes outside [0, size) and never beyond slot_capacity, whatever the updater sends.

## 6. A hash per chunk, or only over the whole image: decided

| Option | Cost | What it gives | Decision |
| --- | --- | --- | --- |
| One SHA-256 over the whole image, read back from the slot | 32 bytes in the manifest; one pass over the flash at VERIFYING and again at apply | The slot is checked as it is on flash, so a flash fault, a torn write and a bad stream are all caught. With the signature it is the whole check. | Chosen. |
| A digest in each ITEM | 32 bytes per item (16 percent at 192) and a hash per chunk on the device | An earlier failure. No more safety: a bad chunk still fails the whole digest. | Rejected. |
| A list of block digests in the manifest | 8 KiB for 1 MiB in 4 KiB blocks, more than max_message | Resume without a re-read, early failure. | Rejected for v1; the manifest has a flags field to add it later. |
| A CRC in each ITEM | 4 bytes | Duplicates what Link's CRC trailer or the transport already gives for accidents (spec.md 4.3, 10.7). | Rejected. |

After DIGEST_MISMATCH the attempt is FAILED and the slot is not trusted; a new attempt starts at offset 0. The updater does not retry the same release more than the policy allows (rollout.md section 5), because a repeat is likely to fail the same way.

## 7. Four things called cancel

| What | Who | Effect on the attempt | Effect on the transfer |
| --- | --- | --- | --- |
| Link CANCEL of the UploadImage call (spec.md 7.4) | Updater | None. | This segment ends; the device keeps the stored offset. |
| The deadline of the call | Both sides | None. | Same. |
| Loss of the session (spec.md 8.7) | Link | None. | Same; staged chunks are still written. |
| CancelUpdate | Updater | FAILED with CANCELLED, from OFFERED to READY. | Any open call ends with ABORTED; the slot is erased when the next attempt begins (or by the application, journal.md section 4). |

## 8. The end of the transfer

END closes the request stream (spec.md 7.7); the REPLY carries stored_offset, which is size when all bytes are written. If the staging is not drained yet, the device replies after the last write, so the REPLY never promises more than the slot holds. The device then moves to VERIFYING, reads the slot back in blocks, hashes it, compares it with the manifest and moves to READY or FAILED. The updater learns the result from PublishUpdateEvent or InspectUpdateStatus. The digest of the image is not sent again: it is in the manifest, which was checked at the offer.

## 9. A deflated image (manifest flags bit 1)

The updater may send the image as one raw deflate stream (RFC 1951: no zlib or gzip header, a window of at most 32 KiB). It is measured in runtime-cpp#30: a 223,056-byte ESP32-S3 application takes about 61% of its size, which saves about 40% of the time over Bluetooth.

| Rule | What it means |
| --- | --- |
| Offsets | Every offset of the transfer, the chunks' and stored_offset, counts bytes of the stream. The updater knows the stream's length; the device does not need it, since the stream ends itself. |
| The slot | The device inflates as it writes: the bytes it writes to the slot are the image, from offset 0. image_size and image_digest (manifest.md section 2) are checked on them as for any image. |
| The end | The image ends when the stream's last block ends. The device then has exactly image_size bytes, or the attempt is FAILED with DIGEST_MISMATCH; so is a damaged stream, one that gives more than image_size bytes, and bytes sent after its end. |
| Chunks | Every chunk but the last of the stream is a multiple of 16, as in section 2. The device writes the inflated bytes to the slot in its own units. |
| A restart of the device | The state of the inflater is in RAM, so a deflated image has no checkpoint: after a restart its stored offset is 0 and the slot is written again from the start (section 4). A lost session or a restarted updater resumes at the device's offset as for any image. |
| The inflater | The application gives it (platform-app.md section 2b), as it gives the crypto; a device without one refuses DEFLATE with UNSUPPORTED_ALG. Its RAM is the window, up to 32 KiB, and its state. |
