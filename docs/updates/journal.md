# Updates: the store, the journal and the history

Status: design. The states that these records describe are in [states.md](states.md); the store calls are in [platform.md](platform.md) section 5.

## 1. What the store must give

The core needs three durable things. The platform decides where they live (an NVS namespace, a settings area, two flash sectors of its own); the contract is what matters.

| Object | Holds | Rule the store keeps |
| --- | --- | --- |
| Journal | Records of 96 bytes of the attempt that is active, or the last one. A ring: new records go after old ones; the oldest are overwritten. | An append either shows up whole or not at all to a reader, also after a power cut inside it or inside the erase it needed. The newest complete record survives every cut. The ring spans at least two erase units, and the unit that is erased is erased only after the newest record sits safely in the other one. |
| History | Records of 96 bytes, one per attempt that ended, newest kept. At least 8, at most 32. | The same rule. |
| Manifest | The 176 bytes of the signed manifest of the latest attempt, active or ended, with its attempt_id and a CRC. It is kept until the next accepted offer overwrites it, and a repeat of an offer (service.md section 5) is compared with it. One copy is enough: it is written before the OFFERED record that names it. | A read returns the whole blob that was last written whole, or "none". |

A store that cannot keep the rule (a raw flash with no care) is not a store; the fake store of the tests keeps it by construction and the adaptors must show how they do (platform-map.md section 3).

## 2. The record

Fixed 96 bytes, little endian, a multiple of 16 so that flash encryption (16-byte units) can write it whole.

| Offset | Size | Field | Rule |
| --- | --- | --- | --- |
| 0 | 4 | magic | ASCII `UPJR`. An erased cell (all 0xFF) or any other value is "no record here". |
| 4 | 4 | seq | Rises by 1 with every record of the journal (the history has its own seq). a is newer than b when (a - b) mod 2^32 is 1 to 2^31 - 1; for equal numbers and for a difference of exactly 2^31, neither is newer. The newest record of a log is the valid record that is newer than every other valid record of that log, and two valid records of identical 96 bytes count as one. If there is none (equal seq and other bytes, a difference of exactly 2^31, or a cycle of three), the log is damaged: see Evolution. A live ring holds at most about 84 records, so no such pair comes from the writer. |
| 8 | 4 | attempt_id | Of the attempt. |
| 12 | 1 | layout | 1. |
| 13 | 1 | state | The number of UpdateState (messages.md section 2): 2 to 10. |
| 14 | 1 | reason | The number of UpdateReason. |
| 15 | 1 | slot | The index of the slot that this attempt writes. |
| 16 | 4 | offset | Durable bytes of the image (section 3). |
| 20 | 4 | size | image_size of the manifest. |
| 24 | 32 | image_digest | From the manifest. |
| 56 | 8 | to_version | Layout of manifest.md section 1. |
| 64 | 8 | from_version | The version that ran when the attempt began. |
| 72 | 4 | security_version | Of the attempt. |
| 76 | 4 | uptime_s | Seconds since boot when the record was written; for the history only, never compared. |
| 80 | 4 | flags | Bits 0 to 7: for a ROLLED_BACK record, the tpp_updates_reset of the boot that wrote it (platform.md section 3), else 0. Bit 8: the restart after SWITCHING was already tried once (states.md section 4, row 2). The other bits are 0 in v1. |
| 84 | 4 | security_floor | The floor valid after this record (section 6). |
| 88 | 4 | image_tag | The first 4 bytes of the platform's own identity of the image in the target slot (slot image_tag), set from READY on, else 0. It tells the restore table which image runs (states.md section 4); it is not security. |
| 92 | 4 | crc32 | CRC-32/ISO-HDLC, the CRC of spec.md 4.3 (poly 0x04C11DB7, init 0xFFFFFFFF, reflected, xorout 0xFFFFFFFF, check value 0xCBF43926 for the ASCII digits 1 to 9), over bytes 0 to 91, no nonce prefix. |

**Torn writes.** A record that was cut has a magic that may be right and a CRC that is wrong (or an erased tail), and the reader skips it. The newest valid record is the state. A cut inside an erase leaves the other unit whole by the rule of section 1. This CRC finds accidents. It is NOT protection against an attacker: anyone who can write the flash can compute it, and the journal is not signed and not encrypted. The core writes no cryptography of its own; the signature is checked on the manifest (manifest.md), and the platform's own checks stand beside it.

**Evolution.** A later layout may use the unused flag bits, and may add states and reasons, but never moves a field, never changes the CRC range and never changes the magic. An old image after a rollback reads a record of a later layout by the fields above. A cell whose magic and CRC are right is read as valid, with its numbers as they are, whatever its layout, state and reason, with one exception: layout 0 is no layout (no version wrote it), so such a cell is read as torn. A layout above 1 is read by the fields above. The core treats a state outside 2 to 10 as FAILED (10) with reason STORE_ERROR (25), an end state; the other fields stay as read. A magic it does not know is "no record". The core does not write over a log whose records it cannot read, or that is damaged (seq above), until the application says so (counted); while a log is in that state it is read as having no record, and every OfferUpdate is refused with STORE_ERROR, because the floor of section 6 may have been lost with it. An image that boots after a rollback must therefore always be able to read the records of the one that was rolled back; the tests have a record of every earlier layout (tests.md section 5).

## 3. Durable offsets

The offset in a record is the number of bytes of the image that are on flash and that no later write can damage. It is always a multiple of the erase unit of the slot (erase_size), or equals size. So:

- A checkpoint is written when a write crosses a multiple of erase_size, after slot sync, and at the end of the image. Not at every chunk: 1 MiB at 4096 bytes is 256 records, about six fills of a unit of 42 records; with a ring of two units about three erases of each per MiB. At 100,000 cycles that is tens of thousands of MiB (an estimate; the part's data sheet has the real figure).
- A resume starts at the durable offset. The adaptor erases from there on, so no byte is ever programmed twice without an erase (platform.md section 4, slot begin). At most erase_size bytes plus the staged chunks are sent again. On parts with large sectors (some STM32 at 128 KiB) that is more airtime; the cost is the price of never trusting a half-written sector.
- While the device runs, its live offset (bytes written, any multiple of 16) is what it reports; after a restart it reports the durable one.
- When the slot cannot resume (TPP_UPDATES_SLOT_CAP_RESUME clear in the capabilities of the slot table, platform.md section 4; platform-map.md section 2 says which platforms), the core writes no checkpoint: every restart begins at 0.
- A cut inside a slot write leaves bytes above the durable offset in any state. Nothing reads them: the next begin erases them.

## 4. The slot at the end of an attempt

An end state does not erase the slot: an erase can take seconds, and the content is harmless (the manifest of the next attempt and the digest decide whether anything boots). The slot is erased by slot begin when the next attempt receives its first chunk (states.md, row 2). An attempt that ended after SWITCHING leaves the other slot holding the image that was tried; the platform treats it as invalid (ESP-IDF: ABORTED or INVALID in the OTA data, esp_flash_partitions.h; MCUboot: reverted).

## 5. Verification at apply

Apply is the last step that can still be refused, so it verifies again, in the same boot, before it touches the boot interface: (1) read the manifest from the store and check that its attempt_id and body are those of the journal; (2) verify the signature over the body again with the application's key; (3) read the slot back from 0 to size, hash it, compare with the manifest. Steps (1) and (2) run in the call of ApplyUpdate; step (3) runs in the polls that follow, one block each, so that no call holds the loop for a pass over the image (states.md section 2, What may block). Only then the SWITCHING record and the boot call follow. Why again, when VERIFYING did it: READY can last a long time and span restarts, and a record in a store is only protected against accidents (section 2). The cost is one more pass over the flash and one signature check; the verification of VERIFYING stays, for an early FAILED.

## 6. The security floor

The floor is the lowest security_version the device accepts (manifest.md section 4). Every record carries it. At CONFIRMED the new record carries max(floor, security_version of the attempt); every other record copies the floor of the one before. The device's floor is the highest floor of the newest valid record of the journal and the newest of the history, so the loss of one log does not lower it; a damaged log has no newest record, so its floor is not read, and offers are refused while it lasts (section 2, Evolution). It is software only: it does not stop someone who can erase both logs, and it is not the eFuse anti-rollback of ESP-IDF, which the owner has not enabled and which is not in this design (threats.md).

## 7. The history

When an attempt reaches an end state, the same record is appended to the history (states.md, row 14). The history holds the last N (default 8) ended attempts: attempt_id, the end state and reason, the versions, the size, the digest, the security version, uptime_s. No wall time: the device has none; the updater adds its own times (tracking.md). GetUpdateStatus answers from the journal and the newest history record; ListUpdateAttempts streams the history and then the active attempt, newest first. Nothing is lost by a new offer: it appends to the journal only. An attempt that ended while the history was being written is repaired at start: an end state in the journal whose attempt_id is missing in the history is appended again (the history never holds two records of one attempt); the repair is not made while either log is damaged.
