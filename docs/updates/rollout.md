# Updates: rollout to a test group or a share of devices

Status: design. Only the policy function and its tests are in the first code. The function runs on the updater side. It decides whether a release is OFFERED to one device now; it does not start anything, store anything or read anything.

## 1. What is pure and what is not

The function takes every input as an argument and returns a value: no clock (the time is an input), no random number, no network, no file, no state between calls. The same inputs give the same answer in Kotlin, Go and Rust (a shared vector file proves it, section 8). Whatever it needs to know about the fleet (how many attempts failed, which group a device is in) the caller reads from its own records and passes in.

## 2. Inputs

| Input | Field | Type, limit | Meaning |
| --- | --- | --- | --- |
| device | device_id | string, 1..64 bytes UTF-8 | The application's name for the device. It is the bucket key, so it must not change. |
| | product_id, hw_rev | 16 bytes, 0..31 | As the device reported them (InspectUpdateStatus). |
| | running_version, security_floor | Version, u32 | As reported. Facts from the device are used only to NOT offer; they never widen who gets an offer. |
| | audience_id | 16 bytes or zeros | For a release bound to devices (manifest.md section 1). |
| | groups | up to 8 names, 1..32 bytes each | Assigned by the updater's own registry, never by the device, because a device must not choose its own ring. |
| | failures, last_failure_s | u32, u64 | Attempts of this device for this release that ended FAILED or ROLLED_BACK, and the time of the last (UTC seconds). |
| release | release_id | string, 1..32 | The catalog name. |
| | version, security_version, min_current_version, hw_mask, product_id, audience | as the manifest | Copied from the signed body, so that the function and the device judge the same numbers. |
| | withdrawn | bool | The publisher took it back. |
| policy | salt | string, 0..32 | The bucket salt. Empty means release_id. |
| | test_groups, only_groups, deny_groups | up to 8 names each | See section 4. |
| | stages | up to 8 of (open_at_s, percent_bp) | open_at_s strictly rising (UTC seconds), percent_bp 0..10000 and not falling. |
| | paused | bool | The operator's pause. |
| | max_attempts, retry_backoff_s | 1..10, 0..2592000 | Failed attempts allowed per device, and the wait after each. |
| | pause_rule, stop_rule | (min_sample, max_failure_bp) each; min_sample 1..4294967295, max_failure_bp 0..10000 | See section 6. 10000 is a rule that is never met. |
| fleet | ended, failed | u32, u32; failed at most ended | For this release: attempts that ended, and how many of them FAILED or ROLLED_BACK. From the caller's records. |
| now | now_s | u64 | UTC seconds. |

Every limit of this table is tested, the device's and the release's as well as the policy's, and one that is broken is HOLD_INVALID_POLICY (section 4, row 1): the function cannot tell a wrong report from a wrong policy, and it must not offer on either (a shift of hw_mask by a hw_rev above 31 is not the same in every language, either). Lengths are counted in bytes. A policy may have no stage (0 stages): then only the test groups are ever offered, which is the safe reading of a policy that was left empty.

## 3. Output

| Field | Meaning |
| --- | --- |
| offer | true or false. |
| reason | One of the names of section 4. |
| bucket | The device's bucket, 0..9999, always computed (it is useful in a log whatever the answer). |
| next_eval_s | The time at which the answer can change by itself (a stage opens, a backoff ends), or 0. It is 0 in every row of section 4 except rows 9, 14 and 16: in any other row the answer changes only when an input changes. The caller may sleep until then. |
| suggest_stop | true when the stop rule is met by fleet.ended and fleet.failed, whichever row of section 4 decided, because it is a fact about the fleet and not about this device; false when it is not met, and false when row 1 decided (a limit is broken, so the numbers are not trusted). The function cannot latch it; an operator or a tool sets withdrawn. |

## 4. The rules, in order; the first that matches decides

| # | Rule | Answer |
| --- | --- | --- |
| 1 | A stage, a number, a text or a group list of any input is out of its limit of section 2, or stages do not rise | HOLD_INVALID_POLICY |
| 2 | release.withdrawn | HOLD_WITHDRAWN |
| 3 | product_id differs, the bit hw_rev of hw_mask is clear, audience is not zero and not the device's, or security_floor is above the release's security_version | HOLD_NOT_APPLICABLE |
| 4 | running_version is not below version | HOLD_ALREADY_CURRENT |
| 5 | running_version is below min_current_version | HOLD_NEEDS_INTERMEDIATE |
| 6 | The device is in a deny group | HOLD_DENIED_GROUP |
| 7 | only_groups is not empty and the device is in none of them | HOLD_NOT_IN_AUDIENCE |
| 8 | failures is at least max_attempts | HOLD_ATTEMPTS_EXHAUSTED |
| 9 | failures is at least 1, and now is before last_failure_s plus retry_backoff_s (with failures 0, last_failure_s is not read) | HOLD_BACKOFF, next_eval_s at the end of the wait |
| 10 | policy.paused | HOLD_PAUSED |
| 11 | The stop rule is met (section 6) | HOLD_STOPPED_BY_FAILURE_RATE, suggest_stop |
| 12 | The pause rule is met | HOLD_PAUSED_BY_FAILURE_RATE |
| 13 | The device is in a test group | OFFER_TEST_GROUP |
| 14 | No stage is open yet, or the policy has no stage | HOLD_NOT_OPEN, next_eval_s at the first open_at_s, or 0 with no stage |
| 15 | The last open stage has percent_bp above the bucket | OFFER_IN_STAGE |
| 16 | Otherwise | HOLD_NOT_IN_STAGE, next_eval_s at the next stage, or 0 |

The device decides again by its own rules when it gets the offer (manifest.md section 3): this function only avoids offers that would be refused or that the operator does not want yet. A device that is not offered is not told anything.

## 5. The bucket: a standard hash, not an invented one

bucket = the first 8 bytes of SHA-256(salt, a zero byte, device_id), read as an unsigned 64-bit number in big-endian order, modulo 10000. SHA-256 comes from the platform of the updater (the JCA MessageDigest on the JVM, crypto/sha256 in Go, a maintained crate in Rust); the function has no hash of its own. A device is included by a stage when bucket is below percent_bp, so a larger percentage only adds devices (a device that had the release stays inside), 0 includes none and 10000 includes all. With the default salt (the release_id) each release has a different first group; with a fixed salt the same devices are always first.

Worked values (computed with SHA-256 of the python3 standard library on this machine; these are the first vector cases):

| salt | device_id | first 8 bytes of the hash | bucket |
| --- | --- | --- | --- |
| rel-1 | dev-0001 | 9be143ffcb97a4a7 | 2087 |
| rel-1 | dev-0002 | 33aca99a3ab8b24c | 8092 |
| rel-2 | dev-0001 | e90d8f57ecad76c0 | 5440 |
| (empty) | a | 022a6979e6dab7aa | 6266 |
| fw-2.0.0 | board-7f3a | 545a0ebbce5beccf | 9775 |

## 6. Staged rollout, pause and stop

An example policy: a test group first, then 1 percent, 10 percent and everything: stages (day 0, 0), (day 1, 100), (day 3, 1000), (day 7, 10000) with test_groups of the office devices. Day 0 offers only the test group; day 1 the devices with a bucket below 100; and so on. Moving to the next stage is by the clock only: the operator changes the policy to advance or to hold earlier, as no service decides it.

- Pause is reversible and carries no state: paused set by the operator, or the pause rule (for example min_sample 20, max_failure_bp 500) which is met while fleet.failed times 10000 is above max_failure_bp times fleet.ended once fleet.ended reaches min_sample. When the numbers improve, the answer flips back; nothing latches.
- Stop is the release being withdrawn, by the operator, or advised by the stop rule (for example min_sample 20, max_failure_bp 2000) through suggest_stop. A stop does not touch devices that already have the release: those that confirmed keep it, and those mid-attempt are cancelled by the operator's tool with CancelUpdate. There is no automatic mass rollback; a fix is a new release at a higher version (manifest.md section 4).
- Attempts: a device that fails or rolls back is tried again after the backoff until max_attempts, then it is left for the operator. A rollback caused by TRIAL_RESET counts as a failure like any other.

## 7. What is not built in the first code

No fleet service, no storage back end, no registry of devices or groups, no scheduler that moves a stage, no collection of fleet numbers, no console. The first code is the function with its validation, the vector file and the tests, in Kotlin first (the Android and backend host), then Go and Rust. The caller supplies the facts, the policy and the numbers, and acts on the answer. The pull model (tracking.md section 6) calls the same function at each CheckUpdate.

## 8. Tests

| Test | Checks |
| --- | --- |
| Vector file | One case per rule of section 4 and the five buckets above; one line for each case, as the function cases of the .linkvec files (vectors.md); each runtime must give the same answer. Written: `updates/vectors/rollout.vec`, 52 buckets and 142 decisions; no runtime has passed it yet. |
| Determinism | The same input twice gives the same output. |
| Monotone | For percent_bp p to q with q above p, the devices offered at p are offered at q (checked over 10000 generated ids). |
| Edges | percent_bp 0 offers nobody and 10000 offers everybody; bucket 9999 is excluded at 9999 and included at 10000. |
| Spread | For 100000 ids dev-0 to dev-99999 and percent 1000, the offered count is within 5 standard deviations (about 475) of 10000; the same ids give the same count in every language. |
| Invalid | Each limit of section 2 and rising stages. |
