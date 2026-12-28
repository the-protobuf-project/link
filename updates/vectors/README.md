# Vectors of the updates capability

Test data for the three pure parts of the firmware update design, written before any code (docs/updates/plan.md, work packages 2, 3 and 8): the
checks of a device on an offered manifest, the rollout policy function, and the journal record. A codec or a function in any language reads a file and
compares its answer with the one after the arrow; the expected values are never recomputed in a test (docs/updates/manifest.md section 5).

| File | Cases | What it holds |
| --- | --- | --- |
| [`manifest.vec`](manifest.vec) | 269 | 263 offers of a manifest to a device (the valid one, one or more cases for every reason of manifest.md section 3 in the order of the checks, cases with two faults, a changed bit in every byte of the body and of the signature), 3 readings of a body by its fields, 3 Ed25519 verifications of RFC 8032 |
| [`rollout.vec`](rollout.vec) | 146 | 52 buckets (SHA-256) and 94 decisions of the policy function: every rule of rollout.md section 4, the percentage edges, the groups, pause and stop |
| [`journal.vec`](journal.vec) | 222 | 8 CRC-32 values (the check value first), 207 readings of a 96-byte record (every valid state, every byte changed, every cut length, cells with no record), 7 comparisons of seq |

The files are written by the generator in [`tools/`](tools) and checked by `tools/check_updates_vectors.sh` of this repository. Do not edit them by hand.

## The line format

ASCII, LF line ends, version 1. The first line that is not a comment is `updatevec 1 KIND` (KIND is manifest, rollout or journal). A line that begins with `#` is a comment, a blank line
means nothing. There is no limit of 120 columns: a line of manifest.vec has up to about 650. A line is words separated by one space.

- A case is one line: `VERB NAME key=value key=value ... -> RESULT`. NAME is lower case, digits and underscore, unique in the file. The keys of a case are
  given in the order of this document; the result is words after the arrow, and a result of several words is `key=value` pairs, in the order written below.
  The comment lines above a case say what it shows and which rule decides it (informative).
- A line with no name sets something for the cases below it: `pubkey`, `device` and `base` (below). A case lists only the keys that differ from the `device` or `base` line.
- A byte string is an even number of upper-case hex digits with no spaces; `-` is no bytes. A number is decimal. A version is `major.minor.revision.build`.
- A reason is the name of the enum value of the proto without its prefix (BAD_SIGNATURE is UPDATE_REASON_BAD_SIGNATURE of updates/proto/tpp/updates/v1/enums.proto).

## manifest.vec

`pubkey id=N alg=1 pub=HEX`: a public key of the device's table: the key_id, the algorithm (1 Ed25519) and the 32 bytes. Key 4294967280 (0xFFFFFFF0) is the pair of RFC 8032
section 7.1, TEST 1; key 4294967281 is a second pair made for this file, whose seed is the SHA-256 of the ASCII text `tpp updates vector key 2`. Both ids are in the range for test keys
(docs/updates/signing.md section 3). The seed of key 1 is 9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60: it is public, for tests only, and no product holds it.

`device KEY=VALUE ...`: what the device knows. The cases change only the keys they list.

| Key | Meaning |
| --- | --- |
| `product` | product_id of the device, 16 bytes (the ASCII text tpp-updates-test) |
| `hw_rev` | hardware revision of this board, 0..31 |
| `audience` | the device's audience id, 16 bytes, all zero for none |
| `slot_capacity` | the largest image the slot holds |
| `running`, `floor` | the running version and the security floor |
| `last_digest` | the image digest of the last confirmed attempt; no vector has an equal version with `-` here (see the left-out list) |
| `algs` | the signature algorithms of the device's crypto, joined by commas (1 Ed25519, 2 ECDSA P-256); the digest algorithm 1 is always there |
| `trial` | 1 when the platform can boot a slot once on trial |
| `attempt` | none, or active (an attempt that has not ended) |
| `confirmed` | 1 when the running image is confirmed |
| `failures` | failed attempts since the last restart (the limit is 5) |
| `precheck` | what the application's precheck hook says: OK, BUSY or BATTERY_LOW |

`offer NAME body=HEX sig=HEX key_id=N sigcheck=OK|FAIL|- [device keys] -> ACCEPTED|REASON`: the body is what a SignedManifest carries (messages.md section 1: body,
key_id, signature). The answer is the first failing step of manifest.md section 3, or ACCEPTED. `sigcheck` is a fact about the data and not an answer: whether the signature
verifies over the body under the public key of key_id (OK or FAIL), or `-` when the table has no such key. A test can use it to see that its own verification agrees
before it looks at the answer. The signature is Ed25519 over exactly the body (RFC 8032 section 5.1), made with key 1 unless the case says otherwise.

`fields NAME body=HEX -> magic=HEX layout=N digest_alg=N sig_alg=N target=N image_size=N image_digest=HEX version=V min_current_version=V security_version=N hw_mask=N product_id=HEX audience=HEX flags=N`:
the 108 bytes read by the table of manifest.md section 1, whether or not step 2 would accept them. A version is read as the fields in the order of the table (major, minor,
revision of 2 bytes, build of 4 bytes), each little endian, which is also the layout of MCUboot's own version structure.

`verify NAME pub=HEX msg=HEX sig=HEX -> OK|FAIL`: an Ed25519 verification, with RFC 8032 section 7.1 TEST 1 (the empty message) and two changes of it.

### What a changed bit gives

The body is signed, and the device checks the cheap claims of the body before it checks the signature (manifest.md section 3: step 6 is after steps 2 to 5). So a
changed bit gives the signature reason only when no earlier step sees the change; otherwise it gives the reason of that earlier step, and the file says which. The cases
`flip_body_III_bK` change bit K = III mod 8 of byte III of the body (107 cases; byte 9 is left out), `flip_sig_JJ_bK` the same in the signature (64 cases, all BAD_SIGNATURE: R, bytes 0 to 31, or S, bytes 32 to 63, no longer fits the
body), `flip_image_size_*`, `flip_hw_mask_*` more bits of the two fields whose answer depends on the bit, and `flip_key_id_*` bits of the key_id, which is outside the signed bytes. The signature
is always the one of the unchanged body.

| Bytes of the body | Field | Answer, and why |
| --- | --- | --- |
| 0 to 7, 8 | magic, layout | BAD_MANIFEST: step 2 checks them |
| 10 | sig_alg | UNSUPPORTED_ALG: step 3; 1 changed by one bit is never 2, so the algorithm is one the device lacks |
| 11 | target | UNSUPPORTED_TARGET: step 3; 0 becomes a value other than 0 |
| 12 to 15 | image_size | TOO_LARGE (step 5) when the new size is above slot_capacity (bits 20 and up of 70000 against 1 MiB), else BAD_SIGNATURE; the size never becomes 0 |
| 16 to 67 | image_digest, version, min_current_version, security_version | BAD_SIGNATURE: steps 2 to 5 do not look at them, and step 7 comes after the signature |
| 68 to 71 | hw_mask | WRONG_HARDWARE (step 4) when the bit of this board's revision (3) is the one that changes, else BAD_SIGNATURE |
| 72 to 87 | product_id | WRONG_PRODUCT: step 4 |
| 88 to 103 | audience | WRONG_AUDIENCE: step 4; all zero becomes a value that is not this device's |
| 104 to 107 | flags | BAD_MANIFEST: step 2, a set flag bit |
| key_id | outside the body | UNKNOWN_KEY when the new id is in no table; BAD_SIGNATURE for bit 0, which gives key 2 |

## rollout.vec

`bucket NAME salt=HEX device=HEX -> hash8=HEX bucket=N`: the first 8 bytes of SHA-256(salt, a zero byte, device_id) and the number they make read big endian modulo 10000
(rollout.md section 5). Salt and device_id are the hex of their bytes here, so that any bytes can be given; the comment above a case shows them as text. The first five cases are
the five worked values of rollout.md section 5; the others have other salts and ids, one of 64 bytes, one of a salt of 32 bytes, and a device_id with a non-ASCII letter (UTF-8).

`base KEY=VALUE ...`: the inputs of the decision cases (rollout.md section 2), and `decide NAME KEY=VALUE ... -> offer=B reason=NAME bucket=N [next=N] [stop=B]`: one call of the function with the
base changed by the keys of the case. Here names are text of letters, digits, dot, underscore and hyphen, and `-` is none or the empty text.

| Key | Meaning |
| --- | --- |
| `dev_id`, `dev_groups` | device_id, and the device's groups joined by commas |
| `dev_product`, `dev_hw_rev`, `dev_audience` | as reported by the device (16 bytes, 0..31, 16 bytes) |
| `dev_running`, `dev_floor` | running_version, security_floor |
| `dev_failures`, `dev_last_failure_s` | failed attempts of this device for this release and the time of the last (UTC seconds) |
| `rel_id`, `rel_version`, `rel_security_version`, `rel_min_current` | release_id and the numbers copied from the signed body |
| `rel_hw_mask`, `rel_product`, `rel_audience`, `rel_withdrawn` | hw_mask (a number), product_id, audience, withdrawn (0 or 1) |
| `pol_salt` | the bucket salt; `-` is empty, which means the release_id (rollout.md section 2) |
| `pol_test_groups`, `pol_only_groups`, `pol_deny_groups` | lists of group names |
| `pol_stages` | stages as `open_at_s:percent_bp` joined by commas, in the order given |
| `pol_paused`, `pol_max_attempts`, `pol_retry_backoff_s` | paused (0 or 1), max_attempts, retry_backoff_s |
| `pol_pause_rule`, `pol_stop_rule` | `min_sample:max_failure_bp` |
| `fleet_ended`, `fleet_failed`, `now_s` | ended and failed attempts of this release, and the time (UTC seconds) |

The result: `offer` 1 or 0; `reason` one of the names of rollout.md section 4 (the rule that decided); `bucket`, always computed with the effective salt;
`next` (next_eval_s) only for the rows that give it, 9 (the end of the wait), 14 (the first stage) and 16 (the next stage, or 0); `stop` (suggest_stop) 1 for the stop rule's own answer, 0
when the numbers do not meet the stop rule, and absent when they do and an earlier rule decided. A key that is absent from the result is not checked.
A stage is open when now_s is at least its open_at_s.

## journal.vec

`crc NAME data=HEX -> HEX8`: CRC-32/ISO-HDLC (poly 0x04C11DB7, init and xorout 0xFFFFFFFF, reflected, spec.md 4.3) as 8 hex digits. The first case is the check value of
"123456789", 0xCBF43926.

`read NAME cell=HEX -> empty|torn|valid [fields]`: a cell of 96 bytes read as journal.md section 2 says. `empty`: the first four bytes are not the magic UPJR (an erased cell, any other value: "no
record here"). `torn`: the magic is right and the CRC-32 of bytes 0 to 91 is not the one in bytes 92 to 95 (little endian). `valid` is followed by the fields in the order of the table:
seq attempt_id layout state reason slot offset size image_digest to_version from_version security_version uptime_s flags security_floor image_tag (4 bytes as hex, in the order of the record).
A cut at length L is the first L bytes of a valid record and FF for the rest, as erased flash is. The flipped-byte cases change bit (byte number mod 8) of one byte of one valid record.

`newer NAME a=N b=N -> A|B`: which seq is the newer, compared modulo 2^32 with half the range as the window: a is newer when a - b modulo 2^32 is 1 to 2^31 - 1.

## Where the values come from, and what did what

- **The RFC 8032 key.** TEST 1 (seed 9d61b19d..., public key d75a9801..., the empty message, signature e5564300...) was found on this machine, not downloaded:
  the first line of `crypto/ed25519/testdata/sign.input.gz` of the Go distribution (go env GOROOT; gunzip it: the file is compressed, so grep of the plain tree does not find it) holds the seed,
  the public key and the signature, and `~/.cargo/registry/src/index.crates.io-*/aws-lc-rs-1.20.0/src/ed25519.rs` (test_from_pkcs8) holds the seed and the public key in plain text. The generator
  stops when its key does not give that public key or that signature.
- **Signatures.** Made by the Go standard library (crypto/ed25519). Checked by the OpenSSL 3 command line (`openssl dgst -verify`, every signature of 64 bytes of manifest.vec, with a key of the table, and the
  verdict must equal `sigcheck`); every good signature of key 1 is also made again by `openssl dgst -sign` and must be byte for byte the same (Ed25519 is deterministic). The three
  signatures of 63, 65 and 0 bytes are not sent to openssl: it takes a signature of 65 bytes (it ignores the extra byte), which RFC 8032 and the Go library do not.
- **SHA-256 of the buckets.** Computed by Go (crypto/sha256) and again by Python hashlib and by `openssl dgst -sha256`; the number is taken modulo 10000 from the 8 bytes by both Go and Python.
  The five worked values of rollout.md agree with the file (the check reads the table of rollout.md and looks each row up).
- **The decisions.** Written by hand in the generator as the expected answer of each case, and checked against a function of the generator that follows rollout.md section 4; the generator
  stops when they differ. Both are one author's reading: no second implementation of the function exists yet. The same holds for manifest.vec (a model of the checks of manifest.md section 3)
  and for the readings of journal.vec, which Python reads again with its own code.
- **CRC-32.** Computed by Go's hash/crc32 and by a bitwise function of the generator (they must agree), and again by Python's zlib.

## Run it

```sh
tools/check_updates_vectors.sh                  # from the root of this repository
cd updates/vectors/tools && GOPROXY=off go run . -out ..   # write the three files again
```

The script runs the generator into a temporary folder (Go standard library only, GOPROXY=off; it is skipped with a message when Go is not on PATH), compares the three files with
its output, then runs `tools/crosscheck.py` (skipped with a message when python3 or OpenSSL 3 is missing) and prints the number of cases of each file.

## Left out because a document is ambiguous

No case depends on any of these sentences. Each is a place where the design should say more.

- manifest.md section 1, digest_alg: "1 = SHA-256" says nothing of another value, and the fixed fields are checked in step 2 (BAD_MANIFEST) while step 3 names UNSUPPORTED_ALG for a digest algorithm the crypto lacks.
  No case has digest_alg other than 1, and byte 9 is left out of the changed-bit cases.
- manifest.md section 3: inside one step, the order in which the conditions are tested is not said (step 1: the five reasons; step 3: algorithm, target, platform; step 4: product, hardware, audience; step 7:
  the four reasons). Every case has one fault inside its step; the cases with two faults have them in different steps.
- manifest.md section 3, step 7: "equal is allowed when the digest differs from that of the last confirmed attempt" does not say what happens when there is no confirmed attempt. No case has an equal version and `last_digest=-`.
- manifest.md section 1: the 8-byte version is read as four fields in the order of the table (see `fields`), not as one u64; the text says "the layout of MCUboot's image version" and "little endian" and the vectors follow the fields.
- manifest.md section 3 and tests.md section 5 (changed bits): tests.md says each changed bit gives "BAD_SIGNATURE or BAD_MANIFEST (172 cases)"; this is not so, because the steps before the signature give their own reasons
  (the table above). The vectors follow manifest.md section 3.
- rollout.md section 4, row 9: "now is before last_failure_s plus retry_backoff_s" is true with no failure when last_failure_s is 0 and now is small. The text does not say that last_failure_s is ignored while failures is 0. The base has
  retry_backoff_s 0, and the cases with a wait give failures of 1 or more.
- rollout.md section 3, next_eval_s and suggest_stop: next_eval_s is given for rows 9, 14 and 16 only, and suggest_stop only says "true when the stop rule is met", not whether it is set when an earlier row decided.
  Results have `next` for those rows only and `stop` as described above.
- rollout.md section 4, row 1: whether the limits of the device's own inputs (more than 8 groups of the device, the length of device_id, hw_rev above 31, the ranges of min_sample and max_failure_bp) are a HOLD_INVALID_POLICY, and whether a policy with
  no stage is valid and what it answers. No case has them.
- rollout.md, group names: whether a name is compared by bytes or without case is not said; no case has two names that differ only in case.
- journal.md section 2: seq is compared "modulo 2^32 with half the range as the window", which does not say what two equal numbers or a difference of exactly 2^31 are. No `newer` case has them.
- journal.md section 2, evolution: a cell with the right magic and CRC and a layout other than 1, or a state number the reader does not know, is "read as an end state with reason STORE_ERROR" or "by the fields above"; whether the cell reading calls it valid
  is not said. No case has one.
