# Updates: the manifest and what is signed

Status: design. The manifest is the one thing the device trusts about a release. It is a fixed binary layout, not a protobuf, because protobuf encoding is not canonical (two encoders may write different bytes for one message), and a signature is over bytes. The body travels as an opaque bytes field of SignedManifest (messages.md section 1), so the bytes that were signed are the bytes that are checked, with no re-encoding on either side.

## 1. The body: 108 bytes, little endian

Fixed-width integers are unsigned and little endian, as in spec.md section 1.

| Offset | Size | Field | Rule |
| --- | --- | --- | --- |
| 0 | 8 | magic | ASCII `TPPUMNF1`. It is also the domain separation of the signature: a signature over another kind of message cannot be taken for one over a manifest. |
| 8 | 1 | layout | 1. Another value is BAD_MANIFEST. |
| 9 | 1 | digest_alg | 1 = SHA-256. 0 and others: UNSUPPORTED_ALG (step 3), as for sig_alg; layout 1 has no other digest algorithm, and the crypto of every device has SHA-256. |
| 10 | 1 | sig_alg | 1 = Ed25519 (RFC 8032, the test algorithm), 2 = ECDSA P-256 with SHA-256, signature as r then s, 32 bytes each, big endian. Inside the signed bytes, so the algorithm cannot be swapped by an attacker. 0 and others: UNSUPPORTED_ALG. |
| 11 | 1 | target | The image index. 0 in v1; other values: UNSUPPORTED_TARGET (room for MCUboot's several images). |
| 12 | 4 | image_size | Bytes of the image, 1..slot_capacity. |
| 16 | 32 | image_digest | SHA-256 over the image_size bytes of the image, exactly as they are on the slot from offset 0. |
| 48 | 8 | version | major u8 at offset 0, minor u8 at 1, revision u16 at 2, build u32 at 4, each little endian: the layout of MCUboot's image version. Read as these four fields, never as one 64-bit integer; the comparison is in section 4. |
| 56 | 8 | min_current_version | Read and compared as version. The running version must be at least this, or the offer is refused (MIN_VERSION). All zero means no minimum. A stepping stone for a migration that must pass through an intermediate release. |
| 64 | 4 | security_version | A counter that only rises; the rollback counter (section 4). |
| 68 | 4 | hw_mask | Bit n set means hardware revision n may take this image; 32 revisions. |
| 72 | 16 | product_id | Must equal the device's product_id. |
| 88 | 16 | audience | All zero: any device of the product. Otherwise it must equal the device's audience id (supplied by the application, for example a hash of its serial). For a release signed for one device or a test group by name. |
| 104 | 4 | flags | Bit 1, DEFLATE: the image travels as one raw deflate stream (transfer.md section 9). Any other set bit is BAD_MANIFEST, so a later bit cannot be ignored by an old device. Bit 0 is reserved for "block digests follow" (transfer.md section 6). |

Total 108 bytes. The signature is over exactly these 108 bytes (Ed25519 signs the message as is, RFC 8032 section 5.1; for ECDSA the message is hashed with SHA-256 as the algorithm says). Nothing else is signed: not the attempt_id, not the chunk size, not the key_id, not the transport.

## 2. What the image is

The image is the byte string that the platform writes to the slot, from offset 0, for image_size bytes. For MCUboot it is the whole signed image (header, payload, TLVs); for ESP-IDF it is the application binary. The digest is computed over that, not over a part, so the device can check it by reading the slot back and nothing else. The platform's own image checks (MCUboot's image signature, ESP-IDF's app signature block and image hash) are a second, separate layer and stay in force when the product turns them on (signing.md); this manifest does not replace them and does not depend on them.

An image that travels deflated (flags bit 1) is the same byte string once inflated: image_size and image_digest are those of the bytes on the slot, never of the stream. The stream itself is not signed; what it gives is checked by the digest, as any image is.

## 3. What the device checks, in this order

Every step names its reason (messages.md section 2). The first failure refuses the offer. The order puts the cheap checks first and the signature before any flash is touched.

| Step | Check | Reason on failure |
| --- | --- | --- |
| 1 | The attempt is allowed: no active attempt, the running image is confirmed, the failure counter is under its limit, the precheck hook says OK. | ATTEMPT_ACTIVE, TRIAL_PENDING, TOO_MANY_FAILURES, BUSY, BATTERY_LOW |
| 2 | body is 108 bytes; magic and layout are as in section 1; no bit of flags is set but bit 1 (DEFLATE); image_size is not 0. | BAD_MANIFEST |
| 3 | digest_alg and sig_alg are supported by the application's crypto, and DEFLATE only when the application gives an inflater (platform-app.md section 2b); target is 0; the platform can boot a slot once on trial. | UNSUPPORTED_ALG, UNSUPPORTED_TARGET, UNSUPPORTED_PLATFORM |
| 4 | product_id equals the device's; bit hw_rev of hw_mask is set; audience is zero or the device's. | WRONG_PRODUCT, WRONG_HARDWARE, WRONG_AUDIENCE |
| 5 | image_size is at most slot_capacity. | TOO_LARGE |
| 6 | The application has a key for key_id; the signature over body verifies. | UNKNOWN_KEY, BAD_SIGNATURE |
| 7 | version is not lower than the running version (equal is allowed when the digest differs from that of the last confirmed attempt: a repair of the same version, as the firmware design allows; the same digest is SAME_IMAGE, and so is an equal version when the device has no such digest to compare, see below); security_version is not below security_floor; the running version is not below min_current_version. | DOWNGRADE, SAME_IMAGE, SECURITY_VERSION_LOW, MIN_VERSION |

Inside one step the checks are made in the order in which the row lists the reasons (step 1: ATTEMPT_ACTIVE, TRIAL_PENDING, TOO_MANY_FAILURES, then the precheck; step 3: digest_alg and sig_alg, then target, then the platform; step 4: product, hardware, audience; step 6: the key, then the signature; step 7: DOWNGRADE, SAME_IMAGE, SECURITY_VERSION_LOW, MIN_VERSION), and the first that fails gives the reason.

The last confirmed attempt of step 7 is the newest CONFIRMED record of the history, or of the journal when the history holds none (journal.md section 7), and it counts only when its to_version equals the running version, because only then is its image_digest known to be that of the running image. When there is no such record, an equal version is SAME_IMAGE: the device cannot show that the digest differs, so it refuses with a named reason and keeps the running image. The publisher then raises the build.

Checks 2 to 5 and 7 are on claims of the body; they are trusted only because step 6 covers the body. The device does not trust them alone: the image's own version is read again after the trial boot (states.md section 4, VERSION_MISMATCH), because the manifest and the image could disagree if the publisher made a mistake. A signature check is not run before step 5, so a flood of offers cannot make the device compute many signatures on malformed input.

## 4. Downgrade and the counters

- Version order: the 8 bytes are four unsigned fields, compared field by field, major first and build last, which is the unsigned number major * 2^56 + minor * 2^48 + revision * 2^32 + build. Two versions are equal when all four fields are equal, build included. Reading the 8 bytes as one little endian 64-bit integer is wrong, because it puts the build in the high bytes; a signed type is wrong too (major 128 and up, revision 32768 and up, build 2^31 and up). From memory, not checked here: MCUboot's own comparison leaves the build out unless MCUBOOT_VERSION_CMP_USE_BUILD_NUMBER is set, so it may call two versions equal that this design tells apart, which is the safe side. ESP-IDF has a string, not four numbers: the adaptor parses it (platform-map.md section 1, info: version). A release that must not be installable after a fix sets a higher security_version in the fix.
- security_floor is a number in the store. At CONFIRMED the device raises it to the security_version of the confirmed image if that is higher (journal.md section 6). It never falls. This is software: without eFuse or anti-rollback hardware, an attacker with write access to flash can lower it, and then owns the device anyway (threats.md section 2).
- No expiry. The device has no wall clock, so a manifest has no "valid until". An old signed manifest stays acceptable while its version and security_version pass; the updater side controls what is offered, and a release withdrawn from the updater is stopped there (rollout.md).
- A rollback after a confirm is a new offer of an older image: its version is lower, so it needs the publisher to sign it with a security_version at or above the floor and a version rule that accepts it. In v1 the version rule has no exception; to go back, the publisher signs the old payload as a new, higher version. This keeps one rule instead of two.

## 5. Vectors

The manifest is checked by a file of vectors that the C and Kotlin codecs both pass before anything else is built (plan.md, WP2): a valid body signed with the RFC 8032 test key of section 7.1, TEST 1 (the key pair is public, and is used for tests only), and one case for each reason of section 3, each by flipping one byte or one field. The expected bytes of the body and the signature come from the vector file and are never recomputed in the test. The file is `updates/vectors/manifest.vec` (its README gives the line format, and the reason that each changed bit gives and why); it is written, and no codec has passed it yet. The vectors for ECDSA P-256 (edge cases of r and s) are added before that algorithm is used for a product (plan.md, WP2).
