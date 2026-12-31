# Updates: threats and limits, plainly

Status: design. Nothing here has had an independent review; spec.md section 10 says the same of Link's own protection, and this design is built on top of it and beside it. No signing key, eFuse, secure boot or partition change is part of it.

## 1. What protects what

| Layer | Protects against | Does not protect against |
| --- | --- | --- |
| The signature of the manifest (manifest.md) | Installing an image that the publisher did not sign, from any peer on any transport. It covers the body: digest, size, version, security version, product, hardware, audience, algorithms. | A peer sending an older release that the publisher did sign; a stolen signing key; anything after the switch; a device whose firmware or flash was changed by its owner or a thief. No freshness: a manifest has no expiry. |
| The digest of the image, read back from the slot | A bad stream, a flash fault, a torn write: the bytes on the slot are the bytes that were signed. | Nothing on its own: a digest that an attacker can also change protects only with the signature over it. |
| Link's own protection (spec.md section 10, optional) | A peer without the pre-shared key: it cannot publish, call, or reset the session; no replay. Confidentiality of the transfer on the wire. | A peer that holds the key (a key shared by a fleet lets one opened device pose as the updater, spec.md 10.5); denial of service; the key at rest. No runtime has it yet (README of this repository). |
| Link's CRC and digests (spec.md 4.3, 9.4) | Accidents. | Attackers: anyone can compute them (spec.md 10.7). |
| The CRC of the journal (journal.md section 2) | A torn write or a flash bit error. | An attacker with flash access, who can compute it. |
| The platform's checks (ESP-IDF image validation and secure boot signature; MCUboot's image signature) | Depends on the product's configuration; they stand beside this design and are not relied on by it. | Whatever the product has not turned on. |

The two protections are different things. Link's encryption says who may talk to the device. The signature says who made the firmware. A device that relies on Link's key alone lets whoever holds the key install anything; a device that relies on the signature alone lets anyone on the air waste its flash and block its updates (section 2, A1). The design needs the signature always, and wants Link's protection where the transport has none (spec.md 10.7: CAN has none at all).

## 2. Who can do what

| # | Attacker | Can | Cannot | What stops the rest |
| --- | --- | --- | --- | --- |
| A1 | A peer on the air or the wire, with no key, Link unprotected | Send offers and chunks; replay a signed old manifest that passes the version rules (a release newer than the device runs) and then send garbage: the attempt fails at the digest, the slot is erased and written, and after five such failures the device refuses offers until a restart. | Make the device boot a chosen image. | The signature and the digest. The denial of service is not stopped without Link's protection; this is the price of accepting offers from anyone. |
| A2 | A peer that holds the Link key | Everything A1 can; also look like the updater to every device that shares the key. | Sign. | One key per device pair (spec.md 10.5). |
| A3 | A stolen or hacked updater (backend or app) | Offer any signed release that passes the rules, to any device; skip the staged rollout (the policy is not a security control); cancel and cancel again. | Sign a new image, unless the signing key is on the same host. | Keep the signing key off the updater (signing.md). Bind a test build to its devices with the audience field. |
| A4 | A malicious or broken stream | Send bad bytes, gaps, repeats, chunks for another attempt, or nothing for hours. | Write outside [0, size) or beyond the slot; run two uploads; make the core allocate. | Every chunk is checked against the attempt, the offset and size (transfer.md section 5); one call at a time; the digest at the end. A silent updater leaves the attempt open: with no wall clock there is no expiry, and any updater may cancel it (no ownership in v1: cancel is a nuisance that any peer can cause; an owner token can be added later as an optional field without breaking anything). |
| A5 | Someone with flash or debug access | Replace the images, the journal, the keys in firmware and the security floor. | | Nothing here. Secure boot and flash encryption would, and they are out of scope (section 5). |
| A6 | A release that is signed and bad | Boot and misbehave. | Stay if it fails to reach the confirm. | The trial boot, the health hook, the timeout and the platform's revert. A build that confirms itself while broken, or that damages the bootloader or the journal, is not caught. |
| A7 | A publisher's mistake (wrong product, wrong board) | | | WRONG_PRODUCT, WRONG_HARDWARE and the trial boot. |

## 3. Downgrade and replay

- version may not fall, and security_version may not fall below the floor (manifest.md section 4); the floor only rises, at CONFIRMED.
- A repeat of the running image is SAME_IMAGE: the device remembers the digest of its last confirmed attempt, so a replayed manifest cannot be used to wear the flash. An attempt of the same version with another digest is a repair and is allowed.
- A manifest is replayable for as long as its version passes. The updater must stop offering a release that should not install any more; the device cannot know. A release that must never install again is replaced by one with a higher security_version, which raises the floor on every device that confirms it.
- The floor is a ratchet that a stolen signing key can push to the top and so lock every later honest release out (signing.md section 4). The floor is a number in the store: whoever can write the store can lower it (A5). ESP-IDF's anti-rollback keeps it in eFuse; that is not used (plan.md, Q9).
- A downgrade that is wanted (a bad release in the field) is a new release with a higher version that carries the old code (manifest.md section 4).

## 4. Limits on what a peer can make the device do

| Limit | Value | Why |
| --- | --- | --- |
| Cheap checks before the signature | Section 3 of manifest.md steps 2 to 5 | A flood of malformed offers costs no signature check and no flash write. |
| Flash writes on an offer | Only after every check passed: the manifest blob, then one record | An offer that passes costs two small writes; an offer that fails costs none. |
| Slot erase | At the first chunk, not at the offer | An offer alone never erases. |
| Failed attempts | Five since the last restart, then TOO_MANY_FAILURES | Bounds the wear that A1 can cause; the counter is RAM, so a restart clears it and an attacker cannot restart the device. It also blocks the real updater: the application may offer a way to clear it (a button, a restart). |
| One attempt, one upload call | Always | No second writer. |
| Time | None on the device | There is no wall clock. A call has a deadline; an attempt has none. |
| Messages | At most 256 bytes; chunks at most 240 | The generator's bounds (generator.md section 8). |

## 5. Out of scope, and why

| Item | Why it is not here |
| --- | --- |
| Secure boot (chain of trust from the chip's ROM) | It needs eFuse or OTP on the chips in question: irreversible, with a risk of a dead board, and a decision about the product, not about an updater. The firmware design reaches the same ruling (its docs/design/updates-and-security.md, 12.3). |
| eFuse and OTP: anti-rollback counter, key digests, flash encryption keys, key revoke | The same. The software floor stands in, and its limit is stated in section 3. |
| Provisioning of keys: the public keys in the firmware, a Link key per device | A factory and product process. The design takes the keys through the application's crypto and says what shape they must have (signing.md section 3). |
| The bootloader, the partition table, the bootloader option of ESP-IDF that turns the trial boot on | They are changed by a cable, and the first code does not. The adaptor says when the option is missing (platform-map.md) and the device then refuses updates (UNSUPPORTED_PLATFORM). |
| Image encryption, differential images | Not asked for; the manifest has a flags field to add them. A compressed image is flags bit 1, DEFLATE (transfer.md section 9): it changes the bytes on the wire, not what is checked, since the digest is over the inflated image. A stream made to inflate into much more than image_size is cut at image_size and fails. |
| A fleet service | Section 7 of rollout.md. |

What follows from leaving out secure boot: a person with a cable can put any image on the board. The signature stops a person on the network or in radio range, which is what an update path can stop. The firmware design says the same in its own words.
