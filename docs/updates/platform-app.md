# Updates: platform interfaces (crypto, clock, hooks, the core's calls)

Status: design, a sketch of C declarations, not a header. The same style and rules as [platform.md](platform.md) (struct head, `user`, `int32_t` results). The map to ESP-IDF and MCUboot is in [platform-map.md](platform-map.md).

## 1. Hooks of the application

The application supplies these; the core calls them from its poll and its service handlers only. A hook never calls the core or Link.

```c
/** The answer of the health hook. */
typedef enum tpp_updates_health {
    TPP_UPDATES_HEALTH_OK = 0,      /**< the new image works */
    TPP_UPDATES_HEALTH_NOT_YET = 1, /**< not known yet; ask again */
    TPP_UPDATES_HEALTH_FAILED = 2   /**< it does not work; roll back */
} tpp_updates_health;

/** The answer of the precheck hook. */
typedef enum tpp_updates_gate {
    TPP_UPDATES_GATE_OK = 0,          /**< an update may proceed */
    TPP_UPDATES_GATE_BUSY = 1,        /**< not now: the product is doing something that must not be cut */
    TPP_UPDATES_GATE_BATTERY_LOW = 2  /**< not now: the supply is too low for a flash write */
} tpp_updates_gate;

/** What the application decides. Every member is required. */
typedef struct tpp_updates_hooks {
    uint32_t struct_size, abi_version;  /**< the caller's sizeof and TPP_UPDATES_ABI_VERSION */
    void *user;                         /**< passed to every function */
    /** Called at an offer, at the first chunk of an upload call and at apply. Returns a tpp_updates_gate and sets *retry_after_s (0 when unknown). Must not block for more than a few ms. */
    int32_t (*precheck)(void *user, uint32_t *retry_after_s);
    /** Called in a trial, at most once a second. Returns a tpp_updates_health. The application puts here what "works" means, including whether its link opened again. */
    int32_t (*health)(void *user);
    /** on = 1 at the start of a trial and on = 0 at its end: the product must not enter a deep sleep or any state that resets the device while it is on. */
    void (*keep_awake)(void *user, int on);
    /** Called before every restart that the core asks for (apply, rollback): flush logs, close the radio. May block for up to one second. */
    void (*before_reboot)(void *user);
    /** Called for every record the core writes, for logs and for the application's own use. Must not block. */
    void (*on_record)(void *user, const uint8_t record[96]);
} tpp_updates_hooks;

/** The settings of the confirm (states.md section 5). */
typedef struct tpp_updates_confirm {
    uint32_t mode;             /**< 1 HOST, 2 SELF, 3 HOST_OR_SELF; 0 is INVALID_ARGUMENT */
    uint32_t healthy_ms;       /**< time the health hook must stay OK for SELF, 1000 to 3600000 */
    uint32_t trial_timeout_ms; /**< time from the start of a trial to a rollback, at least healthy_ms */
} tpp_updates_confirm;
```

## 2. Digest and signature, through the application's crypto

Link's crypto interface (security.h, `tpp_link_crypto`) has a one-shot SHA-256 of two parts and no signature, and a build without Link's security has no crypto at all. A 1 MiB image cannot be hashed in one call, so updates has its own small interface; an application may implement both over one library. Link section 10 sets the rule that this follows: the core writes no cryptography, and the key is the application's. No public key and no key table lives in the core.

```c
/** Algorithm numbers, those of the manifest (manifest.md section 1). */
enum { TPP_UPDATES_SIG_ED25519 = 1, TPP_UPDATES_SIG_ECDSA_P256 = 2, TPP_UPDATES_DIGEST_SHA256 = 1 };

/** The crypto the core uses. Every member is required. */
typedef struct tpp_updates_crypto_ops {
    uint32_t struct_size, abi_version;  /**< the caller's sizeof and TPP_UPDATES_ABI_VERSION */
    void *user;                         /**< passed to every function */
    uint32_t sig_algs;                  /**< bit n set: signature algorithm n (TPP_UPDATES_SIG_*) is available here; the core refuses a manifest of another with UNSUPPORTED_ALG (manifest.md section 3, step 3) before it asks verify, and builds bits 3 and 4 of DeviceInfo.capabilities from it */
    uint32_t reserved;                  /**< zero */
    /** Bytes of the context of the incremental SHA-256 (at most 256); the core keeps one in its own memory. */
    uint32_t (*sha256_ctx_size)(void *user);
    /** Starts a hash in ctx. */
    int32_t (*sha256_start)(void *user, void *ctx);
    /** Adds len bytes to the hash in ctx. May be called for 1 KiB at a time for 1 MiB. */
    int32_t (*sha256_update)(void *user, void *ctx, const uint8_t *data, uint32_t len);
    /** Ends the hash and writes the 32 bytes to out. */
    int32_t (*sha256_finish)(void *user, void *ctx, uint8_t out[32]);
    /** Verifies sig over msg with the public key of key_id for the algorithm alg. OK, BAD_SIGNATURE, UNKNOWN_KEY (the application has no key for key_id) or UNSUPPORTED (no such algorithm here). Any length of sig that the algorithm does not take is BAD_SIGNATURE. A key belongs to one algorithm: when the key of key_id is not a key of alg, the result is UNKNOWN_KEY, so key_id (which is not signed) cannot move a key to another algorithm. */
    int32_t (*verify)(void *user, uint32_t alg, uint32_t key_id, const uint8_t *msg, uint32_t msg_len, const uint8_t *sig, uint32_t sig_len);
    /** Constant-time comparison of len bytes: 1 when equal, 0 when not, negative for a failure of the library. Used for the digests. */
    int32_t (*equal)(void *user, const uint8_t *a, const uint8_t *b, uint32_t len);
} tpp_updates_crypto_ops;
```

The tests use Ed25519 with the published test keys of RFC 8032 section 7.1; no key of a product appears in the repository (signing.md). The host provider of Link's tests (Mbed TLS 3.6 files listed in its README) has no Ed25519 source, so the C tests need another provider: a question for the owner, since it is a download (plan.md, Q10).

## 2b. Inflate, for a deflated image (optional)

For manifest flags bit 1 (transfer.md section 9) the core inflates the stream as it writes the slot. It writes no decompression of its own: the application gives an inflater, as it gives the crypto (on the ESP32-S3 the miniz `tinfl` of the ROM, on a computer zlib). With none, `cfg.inflate` is NULL and a deflated image is refused with UNSUPPORTED_ALG.

```c
/** Answers of feed: the stream goes on, or its last block ended. */
enum { TPP_UPDATES_INFLATE_MORE = 0, TPP_UPDATES_INFLATE_END = 1 };

/** Where the inflater puts the bytes it made: in order, any number at a time. A negative return stops feed, which returns it. */
typedef int32_t (*tpp_updates_inflate_out)(void *out_user, const uint8_t *data, uint32_t len);

/** An inflater of raw deflate (RFC 1951). The application owns its state and its memory: the window (up to 32 KiB) and its tables. */
typedef struct tpp_updates_inflate_ops {
    void *user; /**< passed to each call */
    /** Starts a new stream and forgets any earlier one. */
    int32_t (*begin)(void *user);
    /** Inflates len bytes of the stream, calling out for what they make. MORE while the stream goes on; END when its last block ended within these bytes (any byte after it is a damaged stream); a negative error for a damaged stream or a failed out. */
    int32_t (*feed)(void *user, const uint8_t *in, uint32_t len, tpp_updates_inflate_out out, void *out_user);
} tpp_updates_inflate_ops;
```

## 3. The clock

```c
/** The clock of the core. */
typedef struct tpp_updates_clock_ops {
    uint32_t struct_size, abi_version;  /**< the caller's sizeof and TPP_UPDATES_ABI_VERSION */
    void *user;                         /**< passed to every function */
    /** Milliseconds from a monotonic clock that starts at boot and never goes back. It may be the clock that is given to Link (spec.md section 1). It is not a wall clock; the device has none. After a deep sleep that loses the RAM it starts again, which is a restart (api.md 7.1). */
    uint64_t (*now_ms)(void *user);
} tpp_updates_clock_ops;
```

## 4. The calls of the core

The core is created like Link: the application gives memory, ports and settings; the core allocates nothing.

```c
/** The device core; its content is private and sits in the memory the application gives. */
typedef struct tpp_updates tpp_updates;

/** Everything the core needs, in one struct. Every pointer must outlive the core; none is copied. */
typedef struct tpp_updates_config {
    uint32_t struct_size, abi_version;  /**< the caller's sizeof and TPP_UPDATES_ABI_VERSION */
    const tpp_updates_boot_ops *boot;   /**< section 3 of platform.md */
    const tpp_updates_slot_ops *slot;   /**< section 4 of platform.md */
    const tpp_updates_store_ops *store; /**< section 5 of platform.md */
    const tpp_updates_crypto_ops *crypto; /**< section 2 above */
    const tpp_updates_inflate_ops *inflate; /**< section 2b above, or NULL: no deflated image */
    const tpp_updates_clock_ops *clock; /**< section 3 above */
    const tpp_updates_hooks *hooks;     /**< section 1 above */
    uint8_t product_id[16];             /**< the build family; compared with the manifest */
    uint8_t audience_id[16];            /**< this device's audience id, or zeros */
    uint32_t hw_rev;                    /**< 0..31 */
    uint32_t staging_count;             /**< S, the staging buffers, at least the stream_window of the link */
    uint32_t max_chunk;                 /**< the chunk size, a multiple of 16 */
    tpp_updates_confirm confirm;        /**< the settings of the confirm */
} tpp_updates_config;

/** Bytes of memory that tpp_updates_init needs for cfg: the state, the staging buffers and the hash context. Returns a negative result for a bad cfg. */
int32_t tpp_updates_memory_size(const tpp_updates_config *cfg);
/** Builds the core in memory (aligned to TPP_LINK_ALIGN, memory_len at least the size above). Does not touch the platform. */
int32_t tpp_updates_init(void *memory, uint32_t memory_len, const tpp_updates_config *cfg, tpp_updates *out);
/** Reads the journal and the boot info and applies the table of states.md section 4. Call it once, before the first poll and before the link opens. May block. */
int32_t tpp_updates_start(tpp_updates *u);
/** Does at most one operation (a write, a verify block, a hook, a record) and returns the time at which it wants to run again (0 at once, UINT64_MAX never). */
uint64_t tpp_updates_poll(tpp_updates *u);
/** The service's item, call and event handlers of the generated updates service call these; they are not called by the application. */
int32_t tpp_updates_attach(tpp_updates *u, tpp_link_hub *hub);
```

The C++ face is a class over the same calls, with the ports as concepts and the hooks as callables; it adds no behaviour (generator.md 12.6 is the model). The state of the core, with S = 2 and a chunk of 192, is estimated at about 1 KiB: the staging 384 bytes, a hash context of 108 bytes, a record of 96, a manifest of 184, the attempt and the counters. It is estimated, not measured, and it has a budget when measured (plan.md, WP5).
