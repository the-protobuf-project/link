# Official Noise test vector for Link's handshake

One vector of the cacophony test-vector file, for exactly the protocol name `Noise_NNpsk0_25519_ChaChaPoly_SHA256`
(revision 34 of the Noise Protocol Framework). It is the check that `vectors/tools/lk_noise_check.py` runs against the
reference in `vectors/tools/lk_noise.py`. Test data only; it never ships in a runtime. For test vectors only, never for a product: a runtime takes these primitives from a maintained library (spec 10.1).

| | |
|---|---|
| File | `cacophony_NNpsk0_25519_ChaChaPoly_SHA256.json`: the one entry whose `protocol_name` matches, re-indented as JSON, no value changed |
| Source | https://github.com/haskell-cryptography/cacophony, file `vectors/cacophony.txt` (944 entries; only this one has this protocol name) |
| Fetched | 2026-12-27 from `raw.githubusercontent.com/haskell-cryptography/cacophony/master/vectors/cacophony.txt` |
| Last commit of that file | `18b7348c54fd61fcd0c220298883de0d09c8364d`, 2018-12-16, "Add deferred pattern support" |
| SHA-256 of the whole downloaded file | `3bde7c09a6f349ee11c825c50fcc02649f8f02a47c857a459206b357f9386cae` |
| Licence | The Unlicense (public domain dedication), from the `LICENSE` of the repository; no conditions |

What the entry holds: the prologue, the pre-shared key, both ephemeral private keys, the handshake hash, and six
messages (payload and ciphertext). Messages 1 and 2 are the handshake; messages 3 to 6 are transport messages sent in
turn, the initiator first, with associated data empty and the counter of each direction counting from 0.

The entry was read as data only (`python3 -I`), never run. To refresh it, download the file again, compare the commit,
and replace the JSON; `lk_noise_check.py` then shows whether the reference still agrees.
