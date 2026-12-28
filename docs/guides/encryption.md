# Encryption

Protect a link with a key that both ends share. A protected link never opens a plain session.

> [!CAUTION]
> Link's encryption has had no independent security review. It is off by default. Do not rely on it in a product before a review. The checksum of a plain link finds accidents, not attackers.

Both ends need the same 32-byte key under the same key id. Link never stores or logs the key. Where it lives, and how it reaches the device, is your decision. This is the app in Go:

```go
p, _ := linkcrypto.New()   // link/crypto: X25519, ChaCha20-Poly1305, SHA-256, HMAC
key := make([]byte, 32)    // 32 bytes that both ends have; a placeholder, use random bytes
cfg := link.NewConfig(link.WithSecurity(&link.Security{
	Crypto: p, KeyID: 1,
	Keys: func(id uint8, out *[32]byte) bool { copy(out[:], key); return id == 1 },
}))
```

Two links with this configuration, over a memory wire, opened, and a publish of `sealed` arrived.

On the device, in C++, build with `-DTPP_LINK_SECURITY=ON` (Bazel: `--//link:security=true`). Then protect the `Limits` and give the `Config` a security record:

```cpp
constexpr Limits kLimits{/* ... */ .secure = true};
config.security = Security{.crypto = &my_crypto, .key_for = KeyFor, .key_id = 1};
```

`my_crypto` is a `tpp_link_crypto` table that you supply: X25519, ChaCha20-Poly1305, SHA-256, HMAC and random bytes. The core has none of its own. `KeyFor` writes the 32 bytes of a key id, or returns `TPP_LINK_E_NOT_FOUND`. The test provider in runtime-cpp uses Mbed TLS and is for computers only. A build without the option does not compile a link with `.secure = true`. Not tried: this C++ snippet, and any provider on a board.

The other runtimes:

- Kotlin: `JcaLinkCrypto` from `link/adapters/jca`.
- Swift: `config.security = .cryptoKit(keys: [1: key], keyID: 1)`, from the product `LinkSecurity`.
- Rust: the `provider` feature, then `connect_with` and `Options::security`.

## When the keys differ

A protected side that meets a peer with another key, or none, never opens. The session stays established and never becomes open, and the link says why. In Swift the events were `securityRefused(status: "auth")` and then `lost(cause: "setupTimeout")`. In Rust, `wait_open` timed out. Give `wait_open` a timeout, and read the events. Go reports `EventSecurityRefused` and `EventSecurityDiffers`.

> [!TIP]
> Give both ends the same key and the same key id. A wrong key looks like a peer that never answers.

Not tried: a device with a real provider, a protected link over MQTT or Bluetooth, and key rotation (not designed). The specification defines the handshake (Noise NNpsk0) in [section 10](../spec.md). The shared test vectors pass in C, Kotlin, Go, Rust and Swift.

See also: [Transports](transports.md), [Troubleshooting](troubleshooting.md).
