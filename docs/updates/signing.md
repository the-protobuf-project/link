# Updates: signing options, and a recommendation for the owner

Status: design, and a recommendation, not a decision. The first code implements one algorithm for tests (Ed25519 with the published keys of RFC 8032 section 7.1) behind an interface that names the algorithm in the signed bytes (manifest.md section 1, sig_alg), so choosing another later changes no wire format and no state machine. No signing key of a product is made here, and none is to be put in the repository.

## 1. What every option must satisfy

- The device verifies with a public key that the application supplies by key_id (platform-app.md section 2). The private key never reaches the device or the updater's host.
- The signature fits the manifest: at most 64 bytes in v1, so that OfferUpdateRequest stays under 256 bytes. RSA-3072 (384 bytes) does not fit and is not offered.
- The check is independent of the transport and of Link's own protection.
- It does not require eFuse, OTP, secure boot or a change of the partition table (the constraint of this design).

## 2. The options

| Option | What it is | For | Against | Cost on the device (qualitative; not measured) |
| --- | --- | --- | --- | --- |
| A. Ed25519 with a key in firmware | The manifest body is signed with Ed25519 (RFC 8032). The public key, 32 bytes, is in the firmware. | Deterministic signatures; a small, simple algorithm; published test vectors in RFC 8032 (section 7.1) that this design uses; the signature is 64 bytes. | Not in the Mbed TLS files of Link's test provider (its README lists no Ed25519 source); a library has to be added on each platform (not checked for ESP-IDF 6.1 or Zephyr 4.5). No MCU hardware accelerators that the author knows of. KMS support varies (not checked here). | A verification is a few hundred thousand to a few million cycles in software; the code is a few KiB. An estimate. |
| B. ECDSA P-256 with SHA-256, a key in firmware | The manifest body is hashed with SHA-256 and signed with ECDSA on P-256; the signature is r then s, 64 bytes. The algorithm MCUboot supports (the firmware design's list: RSA, ECDSA P-256, Ed25519, none, Zephyr bootloader/Kconfig). | In every maintained crypto library for these chips (Mbed TLS, PSA, TinyCrypt) and in hardware on several (ESP32-S3 has an ECC unit; nRF52840 a CC310, from the data sheets, not read here); supported by common key-management services; the same family of keys as MCUboot's. | The signature is not deterministic unless RFC 6979 is used (the verifier does not care). The vectors are not RFC 8032; tests need FIPS 186 or Wycheproof vectors, a download. Easy to implement wrongly: verify in a maintained library only. | Similar to A, less with hardware. |
| C. The vendor scheme of the platform | ESP-IDF: the signed-app check without secure boot (CONFIG_SECURE_SIGNED_APPS_NO_SECURE_BOOT; esp_image_verify reads the signature block, esp_image_format.c lines 1009 to 1030; esp_ota_set_boot_partition calls it, esp_ota_ops.c line 855). MCUboot: the signature TLV that the bootloader checks at every boot. | Already in the platform; the bootloader checks it too, so a flash write of a bad image is caught at boot. No new code. | Different on each platform, so the updater needs a different release for each, and the manifest signature would only repeat it; RSA-3072 on ESP-IDF is a 384-byte block; ESP-IDF's mode needs build options and, for the key, a build step; MCUboot's public key is in the bootloader, which is not changed by an update. Not a replacement for this design: it is a second layer, and the digest of the manifest covers the bytes with it. | None added. |
| D. A manifest signed by a key-management service | The same body as A or B, but the private key lives in a KMS or an HSM, and a signing job asks it to sign. | The private key never exists as a file; every signing is logged and can be limited by policy; a stolen build machine is not a stolen key. | The service must support the algorithm (P-256 is the common one; Ed25519 not checked here); it is a process and a service to run, outside this repository. | None: the device sees only the public key. |

D is how a key is kept, not a different format: it is combined with A or B.

## 3. Recommendation (for the owner to accept or change)

1. For a product: B (ECDSA P-256 with SHA-256), signed through D (a key in a key-management service or an offline module), with C turned on besides it where the platform allows it. Why: P-256 exists in every library and on several chips' hardware, in common key services, and is the family MCUboot uses; the one cost is that its test vectors are not RFC 8032.
2. For the tests of the first code: A (Ed25519, the keys of RFC 8032 section 7.1, which are public). They are test keys only. A product build must not contain them: the test key_ids are 4294967280 and above (0xFFFFFFF0 to 0xFFFFFFFF), the application's key lookup in a product has no such id, and a check of the product build fails when its key table holds one (plan.md, WP9).
3. Keep both algorithm numbers in the interface from the start, so that the move from tests to a product is a key and a provider, not a redesign. The C core never contains an algorithm; the provider of the application does.
4. If the owner prefers A for the product, nothing in the design changes except the provider on each platform (and the question of a library for ESP-IDF and Zephyr); B is recommended only because a library for it is already there.

## 4. Keys in the firmware, rotation and loss

- The public keys are a table in the firmware: key_id to a public key. A new release may carry a new table, and a release signed with an old key that carries a new table is how a key is replaced.
- A lost or stolen signing key cannot be revoked by this design without eFuse: devices that hold its public key still accept it. The remedy is a release signed with the old key, with a new table that no longer holds the old key: once a device confirms it, the old key is UNKNOWN_KEY to it. It works only for the devices that take it before the attacker pushes a release of their own. A device that has to be recovered after that needs a cable. The same key can also lock devices out: a signed manifest with a very high security_version raises the floor at CONFIRMED (journal.md section 6), and later honest releases are then refused as SECURITY_VERSION_LOW. That is one more reason for the custody of the key, and the reason that a release with a security_version far above the last one should need a second person to sign it.
- The private key's custody, the number of people who can use it, and the key ceremony are the owner's; this design makes no assumption about them beyond: not on the updater, not on the device, not in the repository.
- Link's pre-shared key (spec.md 10.4) is a different key with a different purpose and is supplied by the same application hook mechanism; it must not be the same value.
