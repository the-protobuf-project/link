# Updates: the manifest and what is signed

Status: design. The manifest is the one thing the device trusts about a release. It is a fixed binary layout, not a protobuf, because protobuf encoding is not canonical (two encoders may write different bytes for one message), and a signature is over bytes. The body travels as an opaque bytes field of SignedManifest (messages.md section 1), so the bytes that were signed are the bytes that are checked, with no re-encoding on either side.

## 1. The body: 108 bytes, little endian

Fixed-width integers are unsigned and little endian, as in spec.md section 1.

| Offset | Size | Field | Rule |
| --- | --- | --- | --- |
| 0 | 8 | magic | ASCII `TPPUMNF1`. It is also the domain separation of the signature: a signature over another kind of message cannot be taken for one over a manifest. |
| 8 | 1 | layout | 1. Another value is BAD_MANIFEST. |
| 9 | 1 | digest_alg | 1 = SHA-256. |
| 10 | 1 | sig_alg | 1 = Ed25519 (RFC 8032, the test algorithm), 2 = ECDSA P-256 with SHA-256, signature as r then s, 32 bytes each, big endian. Inside the signed bytes, so the algorithm cannot be swapped by an attacker. 0 and others: UNSUPPORTED_ALG. |
| 11 | 1 | target | The image index. 0 in v1; other values: UNSUPPORTED_TARGET (room for MCUboot's several images). |
| 12 | 4 | image_size | Bytes of the image, 1..slot_capacity. |
| 16 | 32 | image_digest | SHA-256 over the image_size bytes of the image, exactly as they are on the slot from offset 0. |
| 48 | 8 | version | major u8, minor u8, revision u16, build u32: the layout of MCUboot's image version. |
| 56 | 8 | min_current_version | The running version must be at least this, or the offer is refused (MIN_VERSION). All zero means no minimum. A stepping stone for a migration that must pass through an intermediate release. |
| 64 | 4 | security_version | A counter that only rises; the rollback counter (section 4). |
| 68 | 4 | hw_mask | Bit n set means hardware revision n may take this image; 32 revisions. |
| 72 | 16 | product_id | Must equal the device's product_id. |
| 88 | 16 | audience | All zero: any device of the product. Otherwise it must equal the device's audience id (supplied by the application, for example a hash of its serial). For a release signed for one device or a test group by name. |
| 104 | 4 | flags | 0 in v1. A set bit is BAD_MANIFEST, so a later bit cannot be ignored by an old device. Bit 0 is reserved for "block digests follow" (transfer.md section 6). |

Total 108 bytes. The signature is over exactly these 108 bytes (Ed25519 signs the message as is, RFC 8032 section 5.1; for ECDSA the message is hashed with SHA-256 as the algorithm says). Nothing else is signed: not the attempt_id, not the chunk size, not the key_id, not the transport.

## 2. What the image is

The image is the byte string that the platform writes to the slot, from offset 0, for image_size bytes. For MCUboot it is the whole signed image (header, payload, TLVs); for ESP-IDF it is the application binary. The digest is computed over that, not over a part, so the device can check it by reading the slot back and nothing else. The platform's own image checks (MCUboot's image signature, ESP-IDF's app signature block and image hash) are a second, separate layer and stay in force when the product turns them on (signing.md); this manifest does not replace them and does not depend on them.

## 3. What the device checks, in this order

Every step names its reason (messages.md section 2). The first failure refuses the offer. The order puts the cheap checks first and the signature before any flash is touched.

| Step | Check | Reason on failure |
| --- | --- | --- |
| 1 | The attempt is allowed: no active attempt, the running image is confirmed, the failure counter is under its limit, the precheck hook says OK. | ATTEMPT_ACTIVE, TRIAL_PENDING, TOO_MANY_FAILURES, BUSY, BATTERY_LOW |
| 2 | body is 108 bytes; magic, layout, reserved bits of flags and the fixed fields are as in section 1; image_size is not 0. | BAD_MANIFEST |
| 3 | digest_alg and sig_alg are supported by the application's crypto; target is 0; the platform can boot a slot once on trial. | UNSUPPORTED_ALG, UNSUPPORTED_TARGET, UNSUPPORTED_PLATFORM |
| 4 | product_id equals the device's; bit hw_rev of hw_mask is set; audience is zero or the device's. | WRONG_PRODUCT, WRONG_HARDWARE, WRONG_AUDIENCE |
| 5 | image_size is at most slot_capacity. | TOO_LARGE |
| 6 | The application has a key for key_id; the signature over body verifies. | UNKNOWN_KEY, BAD_SIGNATURE |
| 7 | version is not lower than the running version (equal is allowed when the digest differs from that of the last confirmed attempt: a repair of the same version, as the firmware design allows; the same digest is SAME_IMAGE); security_version is not below security_floor; the running version is not below min_current_version. | DOWNGRADE, SAME_IMAGE, SECURITY_VERSION_LOW, MIN_VERSION |

Checks 2 to 5 and 7 are on claims of the body; they are trusted only because step 6 covers the body. The device does not trust them alone: the image's own version is read again after the trial boot (states.md section 4, VERSION_MISMATCH), because the manifest and the image could disagree if the publisher made a mistake. A signature check is not run before step 5, so a flood of offers cannot make the device compute many signatures on malformed input.

## 4. Downgrade and the counters

- Version order is major, minor, revision, then build. A release that must not be installable after a fix sets a higher security_version in the fix.
- security_floor is a number in the store. At CONFIRMED the device raises it to the security_version of the confirmed image if that is higher (journal.md section 6). It never falls. This is software: without eFuse or anti-rollback hardware, an attacker with write access to flash can lower it, and then owns the device anyway (threats.md section 2).
- No expiry. The device has no wall clock, so a manifest has no "valid until". An old signed manifest stays acceptable while its version and security_version pass; the updater side controls what is offered, and a release withdrawn from the updater is stopped there (rollout.md).
- A rollback after a confirm is a new offer of an older image: its version is lower, so it needs the publisher to sign it with a security_version at or above the floor and a version rule that accepts it. In v1 the version rule has no exception; to go back, the publisher signs the old payload as a new, higher version. This keeps one rule instead of two.

## 5. Vectors

The manifest is checked by a file of vectors that the C and Kotlin codecs both pass before anything else is built (plan.md, WP2): a valid body signed with the RFC 8032 test key of section 7.1, TEST 1 (the key pair is public, and is used for tests only), and one case for each reason of section 3, each by flipping one byte or one field. The expected bytes of the body and the signature come from the vector file and are never recomputed in the test. The file is `updates/vectors/manifest.vec` (its README gives the line format, and the reason that each changed bit gives and why); it is written, and no codec has passed it yet. The vectors for ECDSA P-256 (edge cases of r and s) are added before that algorithm is used for a product (plan.md, WP2).
