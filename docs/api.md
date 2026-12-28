# Link v1: API design

Status: draft. A C core with a C++20 API over it (runtime-cpp) and a Kotlin runtime (runtime-kotlin) exist, and a Go runtime (runtime-go, folder link); the C
core with its C++ layer and the Kotlin runtime pass the same conformance vectors, and the Go runtime passes all but the 189 cases that need security. Section 1.4 (Connect and Use) is
written in all three: UDP, serial, memory and Bluetooth (the peripheral) in C and C++; UDP, memory and Bluetooth (the central)
in Kotlin. It follows the code, and says where the three differ. Section 7.1 says what is built for boards. Nothing has run
on hardware: no board and no phone. Nothing is released or published.
Sections 2 and 2.1 sketch the header; the header that is built is link/include/tpp/link.h of runtime-cpp. Names are
provisional (section 11). The
wire format is in spec.md and is referred to by section number and title (for example section 3, The packet; section 4,
Transports; section 7, Messages and calls). Four runtimes read one spec: a C core with a stable ABI (no I/O, heap,
threads or globals), a C++20 header layer over it, and a Kotlin and a Go implementation each written again from the spec.

## 1. What the user writes
The example is a thermometer. The device publishes a reading (topic, best effort, channel 1, id 32) and serves
SetInterval (call, acknowledged, channel 2, id 33). The phone subscribes to the reading and calls SetInterval. Ids are
the hand-assigned table positions 1 and 2 (id = position + 31). Payloads are protobuf; the codec functions are written
by hand or come from nanopb, and Link never looks inside them. No generator is used.

<p align="center">
  <img src="assets/call.svg" alt="A call is four packets: the phone sends a REQUEST, the device acknowledges it, runs the handler once and sends a REPLY, which the phone acknowledges." width="900">
</p>

Every example opens its link with the Connect function of its language (section 1.4), over UDP. The UDP driver of C and
C++ is one source over a sockets port (POSIX sockets on a computer, lwIP on a board, section 7.1), and no example has run on
a board. Over Bluetooth the phone changes one line (Bluetooth.connect, section 1.3). A device that is itself a BLE
peripheral has a factory in C and C++ (bluetooth::Connect, section 7.1) over the BLE stack of its board.

### 1.1 C (the device)
~~~c
#include "tpp/link.h"
#include "thermo_codec.h"   /* thermo_enc_reading(), thermo_enc_interval(), thermo_dec_interval() */
#include "link/drivers/udp/connect.h"   /* tpp_link_udp_connect; link/drivers/conn/conn.h comes with it */
#include "link/platforms/os/os.h"       /* tpp_os_now_ms: the clock of the loop, on every board */

#define ID_READING 32u      /* table position 1, channel 1 */
#define ID_SET_INTERVAL 33u /* table position 2, channel 2 */
static _Alignas(8) uint8_t g_mem[4096];   /* link, buffers: at least tpp_link_conn_memory_size(&cfg) (2248 here) */
static uint32_t g_interval_ms = 2000;
static const uint8_t g_codecs[1] = { TPP_LINK_CODEC_PROTOBUF };

static int32_t on_request(void *user, const tpp_link_request *rq) {
    uint8_t out[8]; uint32_t ms, n;
    (void)user;
    if (rq->id != ID_SET_INTERVAL) return TPP_LINK_E_UNKNOWN_ID;
    if (thermo_dec_interval(rq->payload, rq->payload_len, &ms) != 0) return TPP_LINK_E_INVALID_ARGUMENT;
    n = thermo_enc_interval(out, sizeof out, ms);
    if (tpp_link_reply(rq->link, rq->call_id, 0, out, n, tpp_os_now_ms()) != TPP_LINK_OK)
        return TPP_LINK_E_BUSY;           /* nothing done yet: the caller sends it again */
    g_interval_ms = ms;
    return TPP_LINK_OK;
}

static tpp_link_conn g_conn;                        /* caller storage for the connection; the link is in g_mem */

int main(void) {
    tpp_link_config cfg = { TPP_LINK_HEAD(tpp_link_config),   /* no transport_flags: nothing is required of UDP */
        .max_packet = 244, .mtu = 244, .channels = 3, .max_message = 256, .rx_slots = 1, .tx_slots = 1, .max_calls = 2,
        .names_count = 2, .names_digest = THERMO_NAMES_DIGEST, .schema_digest = THERMO_SCHEMA_DIGEST,
        .codecs = g_codecs, .codecs_len = 1, .on_request = on_request };
    tpp_link_udp_options udp = { TPP_LINK_HEAD(tpp_link_udp_options), .bind_port = 4000 };
    uint64_t next_reading = 0, next_ms;
    /* the peer's address; the device binds the port that the phone sends to, on every local address (the default) */
    if (tpp_link_udp_connect(&g_conn, "192.0.2.9:4001", &udp, &cfg, g_mem, sizeof g_mem) != TPP_LINK_OK)
        board_halt();                                   /* nothing is open */
    tpp_link *link = tpp_link_conn_link(&g_conn);       /* the contract: every tpp_link_* call of section 2 */
    for (;;) {
        uint64_t now = tpp_os_now_ms();
        if (now >= next_reading) {
            uint8_t body[8];
            tpp_link_publish_args pa = { TPP_LINK_HEAD(tpp_link_publish_args), .channel = 1, .id = ID_READING,
                .payload = body, .payload_len = thermo_enc_reading(body, sizeof body, 2150, board_uptime_s()) };
            int sent = tpp_link_publish(link, &pa, now) == TPP_LINK_OK;   /* NOT_OPEN, WOULD_BLOCK: retry soon */
            next_reading = now + (sent ? g_interval_ms : 50u);
        }
        if (tpp_link_conn_step(&g_conn, now, &next_ms) != TPP_LINK_OK) break;   /* the same line for every transport */
        tpp_link_conn_wait(&g_conn, min_u64(next_ms, next_reading));   /* sleeps until bytes may be there or that time */
    }
    tpp_link_conn_close(&g_conn);                       /* offers a CLOSE, then closes the socket: connect opened it */
    board_halt();
}
~~~

### 1.2 C++20 (the same device)
~~~cpp
#include <tpp/link.hpp>
#include "thermo_codec.hpp"   // Reading{centi_c, uptime_s}, Interval{ms}, their CodecFor<> specialisations
#include "link/drivers/udp/udp.hpp"   // tpp::link::udp::Connect; link/drivers/conn/conn.hpp comes with it
#include "link/platforms/os/os.h"     // tpp_os_now_ms

using namespace tpp::link;
constexpr Topic<Reading> kReading{.id = 32, .channel = 1};
constexpr Method<Interval, Interval> kSetInterval{.id = 33, .channel = 2};
constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .channels = 3, .max_message = 256,
                         .rx_slots = 1, .tx_slots = 1, .max_calls = 2, .handlers = 2};
static constinit Storage<kLimits> storage;             // the memory is yours; its destructor closes what Connect opened

int main() {
    Config config{.names = {.count = 2, .digest = kNamesDigest},
                  .schema_digest = kSchemaDigest, .codecs = {Codec::Protobuf}};   // no facts, no mtu: the driver sets them
    auto made = udp::Connect(storage, "192.0.2.9:4001", config,    // the peer's address; owns the socket
                             {.bind_port = 4000});   // the port where the phone finds this device
    if (!made) board::halt();                          // made.status(): nothing is open
    Connection link = made.value();                    // the same type for every transport
    std::uint32_t interval_ms = 2000;
    link->serve(kSetInterval, [&](const Interval& req, Reply<Interval> reply) -> Status {
        if (!reply.ok(req)) return Status::Busy;       // nothing done yet: the caller sends it again
        interval_ms = req.ms;
        return Status::Ok;
    });
    std::uint64_t next_reading = 0;
    for (;;) {
        auto now = tpp_os_now_ms();
        if (now >= next_reading)                       // an error (NOT_OPEN, WOULD_BLOCK): retry soon
            next_reading = now + (link->publish(kReading, Reading{.centi_c = 2150, .uptime_s = board::uptime_s()}, now)
                                  ? interval_ms : 50);
        // pump: receive, tick, poll_send, send; keeps a refused unit; the same line for every transport
        link.wait(std::min(link.pump(now), next_reading));   // sleeps until bytes may be there or that time
    }
}
~~~

### 1.3 Kotlin with coroutines (the phone)
~~~kotlin
import dev.tpp.link.*                      // Link, LinkState, CallFailed, Topic, Method and the typed functions
import dev.tpp.link.core.LinkConfig
import dev.tpp.link.udp.Udp
import dev.tpp.link.udp.UdpOptions
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import java.net.InetSocketAddress
import kotlin.time.Duration.Companion.seconds

// ReadingCodec: Codec<Reading> and IntervalCodec: Codec<Interval>, written by the caller (protobuf-kotlin or by hand)
val reading = Topic(id = 32, channel = 1, codec = ReadingCodec)
val setInterval = Method(id = 33, channel = 2, request = IntervalCodec, reply = IntervalCodec)
val config = LinkConfig(maxPacket = 244, namesCount = 2, namesDigests = NAMES_DIGESTS,   // d(0)..d(2), List<UInt>
                        schemaDigest = SCHEMA_DIGEST, codecs = listOf(1))                // 1 = protobuf

suspend fun phone(scope: CoroutineScope) {
    val link = Udp.connect("192.0.2.7:4000", config, scope,        // the device; owns the socket
                           UdpOptions(local = InetSocketAddress(4001)))    // the port that the device names as its peer
    // over Bluetooth only this call changes: Bluetooth.connect(context, device, config, scope)
    try {
        link.state.first { it is LinkState.Open }
        scope.launch { link.subscribe(reading).collect { println("%.2f C".format(it.centiC / 100.0)) } }
        val echoed = link.call(setInterval, Interval(ms = 2000), timeout = 5.seconds)
        println("interval is now ${echoed.ms} ms")
    } catch (e: CallFailed) { println("failed: ${e.status}") }   // e.status is a LinkStatus (google.rpc.Code)
    finally { link.close() }                                     // closes the socket: connect opened it
}                                                                // cancelling this coroutine sends CANCEL
~~~

What the example takes from the caller: the codecs (Link has no codec of its own: a Codec<T> encodes and decodes one
message type, and the wire codec id in LinkConfig.codecs is a plain Int) and the digests of the table. The clock and the
nonce source are the defaults of LinkOptions, which UdpOptions carries as link (a monotonic clock, random nonces; section
1.4). The flag acknowledged is a parameter of publish (link.publish(reading, value, acknowledged = true)), not part of
the Topic. With a generator the Topic and Method values and the LinkConfig come from generated code over the same codecs
(generator.md section 7.4). Over Bluetooth the call is Bluetooth.connect(context, device, config, scope), an extension of
the object Bluetooth: import dev.tpp.android.bluetooth.link.connect. BluetoothOptions.link is null by default, which
means the defaults of LinkOptions with the clock of the GATT client.

### 1.4 Connecting: Connect and Use
This section says what the code does. The signatures and the short usages are copied from the drivers of runtime-cpp
(link/drivers/conn, shared, udp, serial, memory and bluetooth, with their tests and link/examples/thermometer.cc) and of
runtime-kotlin (link/src, link/drivers/udp, link/drivers/memory and android/bluetooth/link). The model is the Connect and Use of
runtime-go (streams/README.md, section Usage).

The rule, in four sentences:
1. Connect dials and owns: what it opened is closed with the link; Use borrows what the caller already has (a socket, a
   channel, a GATT client, an end of a wire) and never closes it.
2. Both return the same contract type for every transport, so changing the transport changes one line.
3. A failure comes back as a status or an exception and leaves nothing open.
4. A capability that the caller requires and the transport lacks is refused by name (UNSUPPORTED), never ignored or
   downgraded. Framing and the checksum are not required of a transport: Link adds them (spec.md section 4.2).

The core gets nothing new. The factories live in the drivers, and the Link constructor stays for a transport of your own
(section 7). The drivers that exist:

| Transport | C (runtime-cpp, link/drivers/) | C++ | Kotlin |
|---|---|---|---|
| UDP | udp: tpp_link_udp_connect, _use | udp::Connect, Use | Udp.connect, use |
| Serial (a tty) | serial: tpp_link_serial_connect, _use | serial::Connect, Use | none |
| Memory (an end of a wire) | memory: tpp_link_memory_connect, _use | memory::Connect, Use | Memory.connect, use |
| Bluetooth, central (the phone) | none | none | Bluetooth.connect, use |
| Bluetooth, peripheral (the device) | bluetooth: tpp_link_bluetooth_connect, _use, _register (section 7.1) | bluetooth::Connect, Use, Register | none |

The facts that a driver states are its own: UDP states BOUNDARIES, a serial line ORDERED, a memory wire what it was made
with (BOUNDARIES by default in C++), Bluetooth BOUNDARIES, INTEGRITY, ORDERED and RELIABLE. The caller states only what
it requires. Only ORDERED and RELIABLE can be required, and a required bit that the driver lacks is UNSUPPORTED; the
options can name the missing bits. BOUNDARIES and INTEGRITY are never refused for being absent: Link adds framing and
the checksum.

C (link/drivers/conn/conn.h, and link/drivers/<name>/connect.h for each driver):
~~~c
typedef struct tpp_link_conn tpp_link_conn;   /* caller storage, written by the factories only: struct_size and
                                                 abi_version first, 328 bytes on 64 bits (264 on 32); zeroed is empty */
uint32_t  tpp_link_conn_memory_size(const tpp_link_config *config);   /* link, receive, send and line buffer: an upper
                                                                         bound for every driver; 0 for a bad config */
tpp_link *tpp_link_conn_link(const tpp_link_conn *conn);      /* the contract: every tpp_link_* call; NULL if empty */
int32_t   tpp_link_conn_step(tpp_link_conn *conn, uint64_t now_ms, uint64_t *next_ms);   /* any transport */
int32_t   tpp_link_conn_wait(tpp_link_conn *conn, uint64_t until_ms);   /* sleep until bytes may be there or until_ms; section 7.1 */
int32_t   tpp_link_conn_wake(tpp_link_conn *conn);   /* ends a wait from outside, any task or interrupt (ABI 1.3); section 7.2 */
void      tpp_link_conn_close(tpp_link_conn *conn);    /* closes what connect opened, never what use was given */

typedef struct tpp_link_udp_options {     /* TPP_LINK_HEAD(tpp_link_udp_options) first; NULL options are defaults */
    uint32_t struct_size, abi_version;
    const char *bind_ip;       /* connect: IPv4 text to bind, NULL = 0.0.0.0 (every address); use ignores it */
    uint32_t bind_port, mtu;   /* connect: local port, 0 = any; the unit size stated, 24..1400, 0 = 1400 */
    uint32_t *missing;         /* NULL, or receives the TPP_LINK_T_* bits that were required and are missing */
    int *os_error;             /* NULL, or receives errno when the result is TPP_LINK_E_IO */
} tpp_link_udp_options;
int32_t tpp_link_udp_connect(tpp_link_conn *conn, const char *address, const tpp_link_udp_options *options,
                             const tpp_link_config *config, void *memory, uint32_t memory_len);
int32_t tpp_link_udp_use(tpp_link_conn *conn, int socket, const tpp_link_udp_options *options,
                         const tpp_link_config *config, void *memory, uint32_t memory_len);
/* serial: tpp_link_serial_options { head, mtu (0 = 128), reserved, missing, os_error };
           tpp_link_serial_connect(conn, path, ...) and tpp_link_serial_use(conn, fd, ...), the same tail
   memory: tpp_link_memory_options { head, missing }; tpp_link_memory_connect(conn, pair, end, ...) and
           tpp_link_memory_use(conn, pair, end, ...): the end is (pair, end), a tpp_host_pair and 0 or 1
   bluetooth: tpp_link_bluetooth_options, _connect, _use, _register and _attach are in section 7.1 */
~~~
From link/drivers/udp/connect_test.cc and the example of section 1.1:
~~~c
static tpp_link_conn conn;
int32_t rc = tpp_link_udp_connect(&conn, "127.0.0.1:4000", NULL, &config, memory, sizeof memory);
if (rc != TPP_LINK_OK) return rc;                       /* nothing is open, and conn is zeroed */
tpp_link_conn_step(&conn, now_ms, &next_ms);            /* the same line for every transport */
tpp_link_conn_wait(&conn, next_ms);                     /* sleeps until bytes may be there or that time (section 7.1) */
tpp_link_conn_close(&conn);                             /* closes the socket, because connect opened it */

uint32_t missing; int os_error;
tpp_link_udp_options o = { TPP_LINK_HEAD(tpp_link_udp_options), .missing = &missing, .os_error = &os_error };
config.transport_flags = TPP_LINK_T_RELIABLE;           /* required: UDP has no such fact */
rc = tpp_link_udp_connect(&conn, "127.0.0.1:4000", &o, &config, memory, sizeof memory);  /* UNSUPPORTED; missing */
~~~
What the C factories do:
- config.transport_flags is what the caller requires, not what the transport is. Only its ORDERED and RELIABLE bits
  count. The link is started with the facts of the driver instead.
- config.mtu is required: the unit size at the start, at least 20 (24 where the CRC trailer is on, section 2). Without
  it the result is INVALID_ARGUMENT. Above the unit size that the driver states (options->mtu, else UDP 1400, serial
  128, memory the wire's) it is UNSUPPORTED with no bit missing. For UDP, options->mtu itself must be 24..1400
  (TPP_LINK_UDP_MIN_UNIT is 24; spec.md section 4.5), or the result is UNSUPPORTED.
- Results: OK; INVALID_ARGUMENT (null, address, option, configuration, memory not aligned to TPP_LINK_ALIGN, a
  descriptor that use cannot take); ABI_MISMATCH (struct_size too small); BUFFER_TOO_SMALL (memory_len below
  tpp_link_conn_memory_size); UNSUPPORTED; IO (the operating system refused, UDP and serial: options->os_error gets
  errno); BAD_STATE (memory: the end is closed). On any failure everything that connect opened is closed again and conn
  is zeroed. options->missing is 0 unless UNSUPPORTED names bits. Bluetooth (section 7.1) answers the same way: IO gives the
  stack's own code to options->os_error, BAD_STATE means a stack that is not registered or is taken by another conn, and
  UNSUPPORTED also means a build with no Bluetooth stack (a computer has none).
- A factory zeroes conn without looking at it: close a conn before you connect it again.
- UDP connect opens a socket, binds it and fixes the peer. With NULL options, or a NULL bind_ip, it binds the wildcard
  address 0.0.0.0 and any port; the route to the peer picks the local address. So a peer that is not on this machine
  works with the default options. A device that a peer must find gives bind_port, as sections 1.1 to 1.3 do, and
  bind_ip when one address must be used. The address is IPv4 text, "a.b.c.d:port".
- Serial connect opens a UART of the UART port of its board (section 7.1), raw and non-blocking: a tty by its path on a
  computer, "uart<N>" of the board's table on a board. Link frames the byte stream.
- Memory connect takes the end over: closing the conn closes the end, and its send and receive then answer
  BAD_STATE. Use leaves the end open, as it was.
- Use needs a descriptor that is already non-blocking and never changes its flags, address or modes; else
  INVALID_ARGUMENT. A UDP socket must also be connected, and of the datagram type; a serial descriptor must be a tty (on a
  board, a serial Use takes the number of a UART that the application has set up, as tpp_uart_adopt says in section 7.1).
- The first tpp_link_conn_step starts the handshake (tpp_link_transport_up; a driver with the events hook of section 7.1 is up
  when it reports up), then it receives, ticks and sends. It
  returns OK or the first negative result. *next_ms (may be NULL) is when to come back: now + 1 while a unit is held
  back. tpp_link_conn_wait(conn, until_ms) sleeps until bytes may be there or until_ms (a time of tpp_os_now_ms()); UDP,
  serial and Bluetooth have a wait; memory has one only when the application gives a wake_signal (otherwise UNSUPPORTED). A wake from outside, tpp_link_conn_wake, ends a
  wait from a task or an interrupt (ABI 1.3, section 7.2): built, and tested on the host for UDP, serial, memory and Bluetooth; the QEMU and board parts are written, not run.
- Closing asks the link to close (tpp_link_close, reason 0, at the time of the latest step) and offers the units it then
  hands out, the CLOSE first, to the transport once each. A refusal ends it. Nothing waits. In state HELLO there is no
  CLOSE to send (spec.md section 8.5). Closing an empty conn, or twice, does nothing.
- The nonce source is config.nonce when it is given, and it is used as it is. Without it, the conn uses the default
  source of its driver, which the driver hands to tpp_link_conn_begin as the parameter fallback; the conn layer knows
  no board. Every factory of the drivers (udp, serial, memory, bluetooth) hands in TPP_BOARD_NONCE of the board.h of the
  build (the C++ factories detail::BoardNonce of link/drivers/shared/board_nonce.hpp, which calls it): on a computer the
  operating system's generator, read from /dev/urandom, never 0; on a board its own source (section 7.1, Entropy). The same
  source serves the first handshake and every restart. A conn with neither a source of the configuration nor one of its
  driver is refused at its first step with INVALID_ARGUMENT, and a source that returns 0 with IO; in both the handshake is
  not started and the next step asks again. Nothing is made up. Where the platform has no such generator, give config.nonce
  a counter that survives a restart (spec.md section 8.1).

For drivers, not for applications: tpp_link_conn_begin (zero conn, check the facts and the unit size against the
configuration, take the nonce source of the configuration or else the driver's fallback, cut the memory, start the
link), tpp_link_conn_bind (the conn takes the transport's operations, its close and whether it owns it),
tpp_link_conn_finish (start the pump) and tpp_link_conn_fail (close what was bound, zero conn, store the missing bits
and errno). tpp_link_udp_attach, tpp_link_serial_attach, tpp_link_memory_attach and tpp_link_bluetooth_attach are the
transport half of each driver: they fill the 64-byte slot of the conn and leave the link alone. A C factory is begin,
attach and finish; a C++ factory calls attach. A driver of your own is made of the same parts (section 7).

C++ (link/drivers/conn/conn.hpp, and link/drivers/<name>/<name>.hpp; Link<L> and LinkBase stay as they are):
~~~cpp
namespace tpp::link {
template <Limits L> class Storage;  // raw aligned bytes for a Link<L> and a tpp_link_conn; constant-initialised (may
                                    // be a constinit static); in_use(), release(); its destructor ends the link and
                                    // closes only what Connect opened
class Connection;                    // the same type for every transport: a copyable handle with operator->() to
                                     // LinkBase (publish, call, serve, on), pump(now), wait(until), open(), status(), close()
namespace udp {
struct Options { const char* bind_address = nullptr; std::uint16_t bind_port = 0; std::uint32_t mtu = 0;
                 std::uint32_t require = 0; std::uint32_t* missing = nullptr; int* os_error = nullptr; };
template <Limits L> Result<Connection> Connect(Storage<L>& storage, const char* address, const Config& config,
                                               const Options& options = {});
template <Limits L> Result<Connection> Use(Storage<L>& storage, int socket, const Config& config,
                                           const Options& options = {});
}
namespace serial { /* Options {mtu, require, missing, os_error}; Connect(storage, path, ...); Use(storage, fd, ...) */ }
namespace memory {                   // Options { require, missing }
struct End { tpp_host_pair* pair; std::uint32_t index; };               // index 0 or 1
template <std::uint32_t Mtu, std::uint32_t Slots = 8> class Wire;   // two ends, a() and b(); Wire(flags = BOUNDARIES)
/* Connect(storage, End, config, options = {}) and Use(storage, End, config, options = {}) */
}
}
~~~
From link/examples/thermometer.cc and link/tests/factories/factories_test.cc:
~~~cpp
static constinit tpp::link::Storage<kLimits> storage;                           // the memory is yours
auto made = tpp::link::udp::Connect(storage, "127.0.0.1:4000", config, {.bind_port = 4001});   // owns the socket
if (!made) return made.status();                                                // nothing is open
tpp::link::Connection link = made.value();
link->publish(kReading, Reading{2150}, now);  link.pump(now);                    // any transport

memory::Wire<TPP_HOST_UDP_MTU> wire;                                // two ends in memory
auto a = memory::Connect(storage_a, wire.a(), config);              // takes end 0: closing closes it
auto b = memory::Use(storage_b, wire.b(), config);                  // borrows end 1: closing leaves it as it was

std::uint32_t missing = 0;
udp::Connect(storage, "127.0.0.1:9", config, {.require = TPP_LINK_T_RELIABLE, .missing = &missing});   // Unsupported
~~~
What the C++ factories do (they call the C attach functions, so the rules above hold unless this says otherwise):
- Options::require is what the caller requires. Config has no facts and no mtu. The link gets the facts of the driver
  and a unit size that is the smaller of the driver's (Options::mtu, else its default) and Limits::mtu.
- The statuses are those of C, by name: Unsupported, InvalidArgument, Io (Options::os_error gets errno), BadState.
- Limits::stream must be true for a byte-stream transport (serial). Without it there is no frame buffer, and Connect
  returns Unsupported with BOUNDARIES in missing.
- A Storage holds one link. A failed factory leaves it empty and usable again. A factory given a Storage that is in use
  returns BadState and touches nothing. release(), and the destructor, end the link and close what Connect opened.
- Connection::pump(now) returns when to come back, as tpp_link_conn_step does. Connection::wait(until) is
  tpp_link_conn_wait: Ok, also when it returns early; Unsupported without a wait hook (memory without a wake_signal); BadState once closed. Connection::wake() ends a wait from outside, from a task or an interrupt (ABI 1.3, section 7.2): built, tested on the host for UDP, serial, memory and Bluetooth; the QEMU and board parts are written, not run.
- Connection::close() ends the link for every copy of the handle: open() is false, status() is BadState, pump() returns
  UINT64_MAX and operator-> is null. Closing twice does nothing. The CLOSE is offered once and nothing waits.
- Without Config::nonce the factories use detail::BoardNonce (link/drivers/shared/board_nonce.hpp), which is the
  TPP_BOARD_NONCE of the board as in C, for the first handshake and the restarts; detail::Make hands it to the conn as
  the driver's fallback. A source of the caller is used as it is, and one that returns 0 is refused as in C. No weak fallback is
  left: nothing in the C++ core makes a nonce up. The pump of the C++ core (link/include/tpp/link/cpp/pump.hpp) asks Config::nonce
  when it sees the transport's connected() rise, once per start, and uses the value as it is. A Link<L> that an application drives by hand
  without Config::nonce, or on a board whose TPP_BOARD_NONCE is NULL (none of the four is), starts no handshake: LinkBase::
  nonce_status() is InvalidArgument, the link stays Closed and untouched, and pump asks again after 100 ms (detail::kNonceRetryMs;
  the time pump returns is at most 100 ms away). A source that returns 0 gives Io in nonce_status() and is asked again after 100 ms the
  same way. This meets spec.md section 8.1 (unpredictable, never 0) as the C conn layer does; an application that has no board
  source gives its own.

Kotlin (link/src, link/drivers/udp, link/drivers/memory, android/bluetooth/link of runtime-kotlin):
~~~kotlin
package dev.tpp.link
public class LinkOptions(public val clock: LinkClock = /* monotonic, from System.nanoTime, 0 at the start */,
                         public val nonces: NonceSource = /* SecureRandom, never 0 */,
                         public val subscriptionBuffer: Int = 16)    // at least 1
public sealed class LinkException : Exception     // the base of every error of a Link
public class InvalidArgument : LinkException      // also: an address that is not host:port
public class LinkUnsupported : LinkException      // a capability or a setting the transport lacks, named in the message
public class ConnectFailed : LinkException        // the transport could not be opened; the cause is kept
public enum class Ownership { OWNED, BORROWED }
public fun startLink(scope: CoroutineScope, config: LinkConfig, transport: Transport, ownership: Ownership,
                     options: LinkOptions = LinkOptions()): Link

package dev.tpp.link.udp
public class UdpOptions(public val local: InetSocketAddress = InetSocketAddress(0), public val unitSize: Int = 1200,
                        public val link: LinkOptions = LinkOptions())
public object Udp {
    public suspend fun connect(address: String, config: LinkConfig, scope: CoroutineScope,
                               options: UdpOptions = UdpOptions()): Link
    public fun use(channel: DatagramChannel, config: LinkConfig, scope: CoroutineScope,
                   options: UdpOptions = UdpOptions()): Link
}
package dev.tpp.link.memory
public object Memory {
    public fun connect(end: MemoryPair.End, config: LinkConfig, scope: CoroutineScope,
                       options: LinkOptions = LinkOptions()): Link
    public fun use(end: MemoryPair.End, config: LinkConfig, scope: CoroutineScope,
                   options: LinkOptions = LinkOptions()): Link
}
package dev.tpp.android.bluetooth.link
public class BluetoothOptions(public val gatt: GattConfig = GattConfig(), public val link: LinkOptions? = null,
                              public val connectTimeout: Duration = 30.seconds)
public object Bluetooth {
    public fun use(client: GattClient, config: LinkConfig, scope: CoroutineScope,
                   options: BluetoothOptions = BluetoothOptions()): Link
}
public suspend fun Bluetooth.connect(context: Context, device: BluetoothDevice, config: LinkConfig,   // an extension
                                     scope: CoroutineScope, options: BluetoothOptions = BluetoothOptions()): Link
~~~
From the tests of the UDP and memory drivers and the examples:
~~~kotlin
val link = Udp.connect("192.0.2.7:4000", ThermometerLink.config(), scope)    // owns the socket
link.state.first { it is LinkState.Open }                                   // connect returned long before this
link.publish(codecs.reading, Reading(2150, 7))
val reply = link.call(codecs.setInterval, Interval(2000), timeout)
link.close()                                   // closes the socket; after Udp.use(channel, ...) it would not

val channel = DatagramChannel.open().bind(local).connect(peer)      // yours: blocking and connected
Udp.use(channel, config, scope).close()                             // the channel is still open, bound and connected
val a = Memory.connect(pair.a, config, scope);  val b = Memory.use(pair.b, config, scope)
~~~
What the Kotlin factories do:
- connect returns when the transport can carry bytes: the UDP socket is bound; the GATT client is connected, discovered
  and subscribed. It does not wait for the session: the handshake runs in the link, and Link.state shows it. use
  returns at once, and the link is connecting until the transport is up.
- Udp.connect throws InvalidArgument for an address that is not host:port (a host name, an IPv4 address or an IPv6
  address in brackets; port 1..65535), LinkUnsupported for a unit size outside 24..1400, and ConnectFailed, with the
  cause, for a host that cannot be resolved or a local address that cannot be bound. Nothing stays open. Cancelling it
  closes what it had opened.
- A used UDP channel must be open, connected and blocking, which is its default: LinkUnsupported for a channel with no
  peer or in non-blocking mode, ConnectFailed for a closed one. The link reads it with a short socket timeout and gives
  the old timeout back when it stops, by close or by cancelling the scope. Link.close() returns once the reader is gone
  (at most a second), so the channel can be used again at once. Nothing else may read it while the link runs.
- Bluetooth.connect(context, device, ...) is an extension in the Android library: import
  dev.tpp.android.bluetooth.link.connect. It throws ConnectFailed when BLUETOOTH_CONNECT is missing or
  BluetoothOptions.connectTimeout runs out, and closes the client. After the first connection the client reconnects by
  itself and the link follows its state. The member Bluetooth.connect(client, ...) is behind the opt-in marker
  AndroidLibraryApi, and a call without @OptIn does not compile: it is not application API. An application has
  connect(context, device, ...) and use(client, ...). Bluetooth.use ignores BluetoothOptions.gatt and connectTimeout,
  and nothing else may collect GattClient.events.
- BluetoothOptions.link is null by default: the defaults of LinkOptions, with the clock of the GATT client
  (SystemClock.elapsedRealtime on Android). A caller who gives a LinkOptions chooses the clock too, and passes
  AndroidLinkClock there; the clock of a LinkOptions made without one is System.nanoTime.
- Link.close() waits until the CLOSE has been handed to the transport, closes the transport of a connected link, and
  leaves a used one exactly as it was: the channel, the GATT client, the end. Memory.connect takes its end down.
- startLink and Ownership are the public parts that a driver in another module is made of: startLink is the Link
  constructor plus who closes the transport. A BORROWED transport is never closed. When the link cannot be started (a
  configuration that the core refuses: IllegalArgumentException), an OWNED transport is closed again.
- FreshNonces applies spec.md section 8.1 to the first nonce of every attempt, the one that the core takes as it is. It
  does not predict the previous nonce: it reads latestNonce, a read-only property of the core's endpoint (Ports.kt),
  which is the own nonce of the latest attempt, whoever picked it (the caller, a restart, or the replacement in state
  HELLO). A value of the source that is 0 or equals latestNonce becomes latestNonce plus 1, and plus 1 again while it
  is forbidden. No peer nonce is held at that moment, so there is none to compare with. The core applies the whole
  rule to the nonces that it picks itself. No case is left that FreshNonces cannot know.

Where the languages differ, one sentence each:
- Requiring facts: C has config.transport_flags and C++ has Options::require; Kotlin has no way to require one, and
  refuses only a unit size, a channel or an end that cannot work.
- Unit size: C and C++ state 1400 for UDP unless told, and config.mtu or Limits::mtu caps it; Kotlin sends 1200 unless
  UdpOptions.unitSize says. The range is 24..1400 in all three; outside it C and C++ return UNSUPPORTED and Kotlin
  throws LinkUnsupported.
- Local address of UDP connect: all three bind every address of the host by default; C and C++ take IPv4 text for one
  address (bind_ip, Options::bind_address), Kotlin takes host names and IPv6 (UdpOptions.local).
- A used socket: C and C++ need a non-blocking descriptor; Kotlin needs a DatagramChannel in blocking mode.
- Closing: C and C++ offer the CLOSE once and never wait; Kotlin's close suspends until the transport has taken it.
- Errors: C returns codes, C++ returns Status (BadState for a Storage in use), Kotlin throws exceptions.
- Byte streams: C++ needs Limits::stream = true for serial, while C sizes its memory for a stream every time.
- First nonce without a source: the C and C++ factories use the source of the board (on a computer the operating system's
  generator) and refuse a source that gives 0; Kotlin uses SecureRandom and FreshNonces replaces a 0 (section 5.2).
- Waiting: C has tpp_link_conn_wait and C++ Connection::wait, which sleep until bytes may be there or a time; Kotlin suspends.
- Drivers: serial exists in C and C++ only. Bluetooth is the central in Kotlin and the peripheral in C and C++ (section 7.1).

## 2. The C contract (tpp/link.h, sketch)
Every public name is here. All times are uint64_t milliseconds from a monotonic caller clock. The time given to the core
must not go back (spec.md section 1 says what a core does when it does). No function of this header allocates, blocks,
or calls the operating system (the drivers of section 1.4 are outside it). Build option TPP_LINK_COUNTERS (default 1):
with 0, tpp_link_get_counters returns TPP_LINK_E_UNSUPPORTED and fills out with zeros, and the state is smaller
(spec.md section 13, Limits and size budget). A conformance run needs the counters.

~~~c
#ifndef TPP_LINK_H
#define TPP_LINK_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* ---- version ---- */
#define TPP_LINK_ABI_VERSION 0x00010003u /* (major << 16) | minor, of this header; 1.1 added streaming calls (below), 1.2 tpp_link_now_ms, 1.3 tpp_link_conn_wake */
#define TPP_LINK_ALIGN 8u                /* the memory given to init must be aligned to this */
#define TPP_LINK_HEAD(T) .struct_size = sizeof(T), .abi_version = TPP_LINK_ABI_VERSION
uint32_t tpp_link_abi_version(void);     /* The library's ABI number, same encoding. */
/* ---- results: int32_t, never change value; callbacks return the same codes ---- */
#define TPP_LINK_OK                   0  /* Done (as a callback result: accepted). */
#define TPP_LINK_E_WOULD_BLOCK       -1  /* No free slot or entry, or an acknowledged message already in flight (one
                                            waiting for a BUSY resend, or a cancelled call until its CANCEL has its
                                            final ACK or the entry is freed, counts); retry after
                                            TPP_LINK_EV_CAN_SEND. */
#define TPP_LINK_E_INVALID_ARGUMENT  -2  /* Null, bad length, bad channel, unknown flag, deadline out of range. */
#define TPP_LINK_E_BUFFER_TOO_SMALL  -3  /* init memory, or the poll_send buffer, is smaller than needed. */
#define TPP_LINK_E_ABI_MISMATCH      -4  /* struct_size too small or another major version. */
#define TPP_LINK_E_BAD_STATE         -5  /* Not allowed now: called inside a callback, or wrong state. */
#define TPP_LINK_E_NOT_OPEN          -6  /* The session is not OPEN (channel 0 needs only ESTABLISHED). */
#define TPP_LINK_E_UNKNOWN_ID        -7  /* Id not usable: above the agreed count, reserved, or names differ. A retired
                                            id is a local mark outside the core (spec.md sections 6.7 and 9.3):
                                            generated or application code rejects a send of one with this code, and the
                                            handler returns it for one that arrives. */
#define TPP_LINK_E_TOO_LARGE         -8  /* Payload above the peer's max_message or the own slot size. */
#define TPP_LINK_E_NO_CODEC          -9  /* No codec in common with the peer (a message with a non-empty payload
                                            only). */
#define TPP_LINK_E_NOT_FOUND        -10  /* No such call (never issued, finished, expired, freed by a CANCEL, already
                                            answered, or the session was lost). */
#define TPP_LINK_E_BUSY             -11  /* As a handler result: refused now; the peer may send it again. */
#define TPP_LINK_E_NO_HANDLER       -12  /* As a handler result: nobody handles this id. */
#define TPP_LINK_E_UNSUPPORTED      -13  /* As a handler result: kind or feature not supported. As the result of a
                                            driver's connect or use: a fact that the configuration requires and the
                                            transport lacks (ORDERED, RELIABLE), or a unit size that the transport
                                            cannot carry (section 1.4). Also the counters call of a build with
                                            TPP_LINK_COUNTERS 0. */
#define TPP_LINK_E_IO               -14  /* Returned by a driver's connect or use (the operating system refused;
                                            options->os_error gets errno); the core never returns it (section 1.4). */
/* ---- constants ---- */
#define TPP_LINK_T_BOUNDARIES 0x1u  /* Transport fact: units arrive whole or not at all. */
#define TPP_LINK_T_INTEGRITY  0x2u  /* Transport fact: corrupt units are not delivered. */
#define TPP_LINK_T_ORDERED    0x4u  /* Transport fact: never delivers a unit after a later one. */
#define TPP_LINK_T_RELIABLE   0x8u  /* Transport fact: while connected, every unit arrives. */
#define TPP_LINK_PUB_ACK      0x1u  /* Publish flag: acknowledged (default is best effort). */
#define TPP_LINK_STATE_CLOSED 0 /* Session states returned by tpp_link_get_state: closed, */
#define TPP_LINK_STATE_HELLO 1  /* handshake running, */
#define TPP_LINK_STATE_ESTABLISHED 2 /* alive but control only, */
#define TPP_LINK_STATE_OPEN 3   /* application channels work. */
#define TPP_LINK_CODEC_RAW 0    /* Codec ids (spec.md section 9, Payload, codec ids, names and schema): raw bytes;
                                   128..255 are private. */
#define TPP_LINK_CODEC_PROTOBUF 1 /* Protocol Buffers. */
#define TPP_LINK_CODEC_FLATBUFFERS 2 /* FlatBuffers. */
#define TPP_LINK_CODEC_CAPNP 3  /* Cap'n Proto. */
#define TPP_LINK_CODEC_CBOR 4   /* CBOR. */
#define TPP_LINK_CODEC_JSON 5   /* JSON. */
#define TPP_LINK_FIRST_ID 32 /* First static id (table position 1). */
#define TPP_LINK_MAX_CHANNELS 16 /* Hard upper bound of the channels setting. */
#define TPP_LINK_NO_DEADLINE UINT64_MAX /* next_deadline result: no timer is running. */
/* Statuses are google.rpc.Code numbers 0..16; these are the ones Link itself produces. */
#define TPP_LINK_STATUS_CANCELLED 1 /* The caller cancelled. */
#define TPP_LINK_STATUS_UNKNOWN 2 /* A REPLY carried a status of 17..255 (reserved). */
#define TPP_LINK_STATUS_INVALID_ARGUMENT 3 /* Peer: too large or malformed. */
#define TPP_LINK_STATUS_DEADLINE_EXCEEDED 4 /* No reply before the deadline. */
#define TPP_LINK_STATUS_RESOURCE_EXHAUSTED 8 /* Peer stayed BUSY. */
#define TPP_LINK_STATUS_FAILED_PRECONDITION 9 /* Peer answered NOT_OPEN. */
#define TPP_LINK_STATUS_UNIMPLEMENTED 12 /* Peer: unknown id, no handler or unsupported. */
#define TPP_LINK_STATUS_INTERNAL 13 /* The peer's final ACK status was 8..15 (reserved). */
#define TPP_LINK_STATUS_UNAVAILABLE 14 /* Session lost. */
/* Event codes (tpp_link_event.code) and what arg means. */
#define TPP_LINK_EV_OPEN 1          /* Session is OPEN; arg = agreed id count. */
#define TPP_LINK_EV_LOST 2          /* Session lost; arg = a TPP_LINK_LOST_* reason; everything in flight failed. Not
                                       raised by tpp_link_close. */
#define TPP_LINK_EV_CAN_SEND 3      /* A tx slot, a channel position or a call-table entry is free again after a send
                                       returned WOULD_BLOCK; arg is 0 (spec.md section 6.7). */
#define TPP_LINK_EV_NAMES_DIFFER 4  /* Tables differ: no application id is usable. Not raised when a table is empty
                                       (nothing to compare). */
#define TPP_LINK_EV_SCHEMAS_DIFFER 5 /* Schema digests differ; Link continues, the application decides. */
#define TPP_LINK_EV_INCOMPATIBLE 6  /* No common link version (once per peer nonce); Link stays in HELLO. */
#define TPP_LINK_EV_NO_CODEC 7      /* No common codec (NO_COMMON_CODEC); one event; arg is 0; peer_info tx_codec and
                                       rx_codec are both -1. */
#define TPP_LINK_EV_NOT_OPEN 8      /* ESTABLISHED, never OPEN: a SETUP was refused; arg = the final status (2, 4 or 7).
                                       The application decides. */
#define TPP_LINK_EV_CALL_CANCELLED 9 /* The caller cancelled a call being served; arg = call_id. */
#define TPP_LINK_EV_CALL_EXPIRED 10 /* The deadline of a call being served passed; arg = call_id; the entry is freed. */
#define TPP_LINK_EV_REQUEST_END 11  /* ABI 1.1: the caller closed the request stream of a call being served with its END;
                                       arg = call_id (spec.md section 7.3). */
#define TPP_LINK_EV_STREAM_FAILED 12 /* ABI 1.1: an RITEM or a GRANT of a call being served ended with a final status other
                                        than OK (a BUSY after its 9th send); arg = call_id, arg2 = the status of spec.md
                                        section 7.5. The entry stays; the application decides, normally with
                                        tpp_link_reply (spec.md section 7.7). */
/* ---- streaming calls (ABI 1.1, spec.md section 7.7): the side argument of tpp_link_consume ---- */
#define TPP_LINK_SIDE_CALLER 0u  /* The calls this side issued: it consumes their RITEMs. */
#define TPP_LINK_SIDE_CALLEE 1u  /* The calls this side serves: it consumes their ITEMs. */
#define TPP_LINK_STREAM_WINDOW_MAX 15 /* The largest stream_window; a build without streaming (TPP_LINK_STREAMING 0) has 0. */
#define TPP_LINK_LOST_RETRIES 1     /* RETRIES: retries exhausted. */
#define TPP_LINK_LOST_CLOSE 2       /* CLOSE_RECEIVED: the peer sent CLOSE. */
#define TPP_LINK_LOST_PEER_RESTART 3 /* PEER_RESTART: the peer's nonce changed. */
#define TPP_LINK_LOST_TRANSPORT_DOWN 4 /* TRANSPORT_DOWN: tpp_link_transport_down was called. */
#define TPP_LINK_LOST_SETUP_TIMEOUT 5 /* SETUP_TIMEOUT: ESTABLISHED but not OPEN after setup_timeout_ms. LOCAL_CLOSE has
                                         no code (no EV_LOST). */
#define TPP_LINK_LOST_MTU 6 /* The unit became smaller than a message that uses the old size. */
/* ---- opaque state ---- */
typedef struct tpp_link tpp_link;   /* Lives in caller memory; only its address is meaningful. */
/* ---- structs the caller fills (every one starts with struct_size, abi_version) ---- */
typedef struct tpp_link_message tpp_link_message; typedef struct tpp_link_request tpp_link_request;
typedef struct tpp_link_result  tpp_link_result;  typedef struct tpp_link_event   tpp_link_event;
typedef struct tpp_link_item    tpp_link_item;
typedef struct tpp_link_config {
    uint32_t struct_size, abi_version;   /* sizeof of this struct and TPP_LINK_ABI_VERSION, written by the caller */
    const uint32_t *names_prefix_digests;/* NULL, or n+1 const entries d(0)..d(n); must outlive the link. */
    const uint8_t *codecs;               /* Codec ids this side decodes and encodes, most preferred first; copied. */
    void *user;                          /* Passed to every callback below. */
    int32_t (*on_message)(void *user, const tpp_link_message *m);  /* A publish arrived; result becomes the ACK
                                                                      status. */
    int32_t (*on_request)(void *user, const tpp_link_request *r);  /* A call arrived; reply now or later with
                                                                      tpp_link_reply. If a reply was accepted before it
                                                                      returns, the result is ignored (spec.md section
                                                                      7.3). */
    void    (*on_event)(void *user, const tpp_link_event *e);      /* Session and flow events (TPP_LINK_EV_*). */
    uint32_t (*nonce)(void *user);       /* NULL (a source that gives 0: section 6.3 of this document; the driver
                                            factories then use their board's source, section 1.4), or a fresh non-zero
                                            nonce for each restart of the handshake. */
    uint32_t transport_flags;            /* TPP_LINK_T_* facts of the transport binding. For a driver's connect or use:
                                            the ORDERED and RELIABLE bits the caller requires; the facts of the driver
                                            replace them (section 1.4). */
    uint32_t max_packet;                 /* Largest packet this side can receive, >= 20; advertised in HELLO; sizes the
                                            buffers. */
    uint32_t mtu;                        /* Transport unit at start. Datagram binding with the CRC trailer: the whole
                                            unit, trailer included, >= 24 (spec.md section 4.2); other datagram binding:
                                            the unit, >= 20. Stream binding: packet bytes only, >= 20, and the frame
                                            buffer is part of the init block. At most 65535, else INVALID_ARGUMENT. See
                                            tpp_link_set_mtu. A driver's connect or use also refuses a value above the
                                            unit size of its transport: UNSUPPORTED (section 1.4). */
    uint32_t channels;                   /* Channels 0..channels-1 exist; 1..16, default 4. */
    uint32_t max_message;                /* Largest payload received and sent, 1..65535, default 1024. */
    uint32_t rx_slots, tx_slots;         /* Reassembly and transmit slots, each max_message bytes; 0 = default 2; at
                                            most 255 (a link with no pool slot cannot be configured). */
    uint32_t max_calls;                  /* Entries in each of two tables: calls issued, calls served; 0 = default 4; at
                                            most 255. */
    uint32_t frag_window;                /* Fragments the peer may have outstanding, 1..255; 0 = default 8. */
    uint32_t ack_timeout_ms, retries, reassembly_timeout_ms;  /* 0 = default (spec.md section 6.5, Timers and who owns
                                                                 them): 400 ms and 5, or 2000 ms and 2 when both are
                                                                 RELIABLE; 3000 ms. ack_timeout_ms and
                                                                 reassembly_timeout_ms at most 65535; retries at most
                                                                 255. */
    uint32_t setup_timeout_ms;           /* 0 = default 10000: ESTABLISHED, not OPEN after this:
                                            TPP_LINK_LOST_SETUP_TIMEOUT (spec.md section 8.6); below 2^31; not used once
                                            a SETUP was refused. */
    uint32_t names_count;                /* Entries in this side's table (n), 0..12256. */
    uint32_t names_digest;               /* Digest of the whole table, d(n) (k = names_count). HELLO does not carry it:
                                            the digest travels in the NAMES entry of SETUP (spec.md sections 8.5 and
                                            9.3), and HELLO carries only names_count. With names_prefix_digests it is
                                            d(n), the last of the n + 1 prefix digests, and the caller gives the same
                                            value in both places (generated code does); without a table it is any
                                            constant both sides share. When the agreed count is 0 the core sends k = 0
                                            with digest 0. */
    uint32_t schema_digest;              /* Digest of this side's payload schemas. */
    uint32_t codecs_len;                 /* 1..8. */
    uint32_t reserved;                   /* Zero; keeps the count of uint32_t members even. */
    /* appended in ABI 1.1; a caller whose struct_size ends before a field gets its default */
    uint32_t stream_window;              /* W of spec.md section 3.4: 0 (default) = no streaming, else 1..15 (cut to
                                            TPP_LINK_STREAM_WINDOW_MAX): the items of one stream this side accepts
                                            beyond those it has consumed. Fixed at init. */
    uint32_t reserved2;                  /* Zero; keeps the count of uint32_t members even. */
    int32_t (*on_item)(void *user, const tpp_link_item *it);   /* An ITEM arrived (callee); the result becomes the ACK
                                                                  status, as on_message's. */
    int32_t (*on_ritem)(void *user, const tpp_link_item *it);  /* An RITEM arrived (caller); the result becomes the ACK
                                                                  status. */
} tpp_link_config;
struct tpp_link_message { uint32_t struct_size, abi_version; tpp_link *link; const uint8_t *payload;
    uint32_t channel, id, acknowledged, payload_len; };
    /* A publish arrived. payload is valid until on_message returns. */
struct tpp_link_request { uint32_t struct_size, abi_version; tpp_link *link; const uint8_t *payload;
    uint32_t channel, id, call_id, deadline_ms, payload_len, reserved; };
    /* A call arrived. deadline_ms is what is left. payload is valid until on_request returns. */
struct tpp_link_result { uint32_t struct_size, abi_version; tpp_link *link; const uint8_t *payload;
    uint32_t call_id, status, payload_len, reserved; };
    /* End of a call or acknowledged publish. payload is present when the REPLY carried bytes, also with a non-zero
       status (optional error detail, spec.md section 7.1); call_id is 0 for a publish. */
struct tpp_link_event { uint32_t struct_size, abi_version; tpp_link *link; uint32_t code; int32_t arg;
    int32_t arg2; uint32_t reserved; };   /* arg2 and reserved: appended in ABI 1.1 */
    /* TPP_LINK_EV_* with its argument; arg2 is 0 unless the code says (TPP_LINK_EV_STREAM_FAILED). */
struct tpp_link_item { uint32_t struct_size, abi_version; tpp_link *link; const uint8_t *payload;
    uint32_t channel, call_id, payload_len, reserved; };
    /* ABI 1.1. An ITEM (at the callee, on_item) or an RITEM (at the caller, on_ritem) of a streaming call arrived.
       payload is valid until the handler returns. The item counts as received only when the handler answers OK
       (anything else is the ACK status, as for on_message) and as consumed only by tpp_link_consume. */
typedef struct tpp_link_publish_args {
    uint32_t struct_size, abi_version;
    const uint8_t *payload;              /* Copied before the call returns. */
    void *user;  void (*on_result)(void *user, const tpp_link_result *r);
        /* on_result may be NULL; it gets the final result of an acknowledged publish. user is kept until then. */
    uint32_t channel, id, flags;         /* channel 1..channels-1; id 32..; TPP_LINK_PUB_ACK or 0 */
    uint32_t payload_len;
} tpp_link_publish_args;
typedef struct tpp_link_call_args {
    uint32_t struct_size, abi_version;
    const uint8_t *payload;              /* Copied before the call returns. */
    void *user;  void (*on_result)(void *user, const tpp_link_result *r);
        /* on_result runs exactly once, also when the call is cancelled (status CANCELLED, inside tpp_link_cancel). user
           is kept until then. */
    uint32_t channel, id;                /* channel 1..channels-1 */
    uint32_t deadline_ms;                /* 1..2097151, mandatory, counted from this call. */
    uint32_t payload_len;
} tpp_link_call_args;
typedef struct tpp_link_peer_info {
    uint32_t struct_size, abi_version;
    uint32_t state, version;             /* TPP_LINK_STATE_*; agreed link version (0 if none). */
    uint32_t peer_max_packet, peer_max_message, peer_frag_window;
    uint32_t agreed_names;               /* Usable ids are 32..31+agreed_names; 0 when names differ. */
    uint32_t schemas_equal;              /* 1 when the schema digests are equal. */
    int32_t tx_codec, rx_codec;          /* Codec id used in each direction, -1 for none. */
    uint32_t reserved;                   /* Zero; keeps the count of uint32_t members even. */
    /* appended in ABI 1.1; a caller whose struct_size ends before a field does not get it */
    uint32_t stream_window;              /* The peer's W (spec.md section 3.4), 0 = it has no streaming; 0 until its HELLO
                                            was seen, and always 0 in a build without streaming. A typed layer reads it
                                            to refuse a streaming method before it sends the REQUEST (section 7.7). */
    uint32_t reserved2;                  /* Zero; keeps the count of uint32_t members even. */
} tpp_link_peer_info;
typedef struct tpp_link_counters {       /* Event counts; uint32_t, wrap around, never reset by Link. */
    uint32_t struct_size, abi_version;
    uint32_t packets_in, packets_out, retransmits, sessions_opened, sessions_lost;
    uint32_t would_block, calls_expired, handler_bad_result;
    /* One counter per drop reason of spec.md section 3.6, Drop reasons, in that order (drop_bad_format: BAD_FORMAT,
       ...): */
    uint32_t drop_bad_format, drop_bad_type, drop_reserved_flag, drop_truncated, drop_bad_varint, drop_bad_fragment;
    uint32_t drop_bad_hello, drop_crc, drop_cobs, drop_frame_too_long, drop_empty_frame, drop_oversize,
             drop_not_established;
    uint32_t drop_stale_seq, drop_gap, drop_no_slot, drop_no_channel, drop_unsolicited_ack, drop_bad_ack, drop_protocol;
    /* A refused message, counted whether or not an ACK was sent (the status it would have been answered with): */
    uint32_t refused_not_open, refused_unknown_id, refused_unsupported, refused_no_handler;
    uint32_t refused_malformed, refused_too_large, refused_busy;
    uint32_t reserved;                   /* Zero; keeps the count of uint32_t members even. */
} tpp_link_counters;
/* ---- lifecycle ---- */
uint32_t tpp_link_state_size(const tpp_link_config *cfg);  /* Bytes init needs (state and all slots); 0 if cfg is
                                                              invalid. */
uint32_t tpp_link_wire_unit_size(const tpp_link_config *cfg); /* Bytes the poll_send buffer must have (framing
                                                                 included), for cfg.mtu. On a stream binding it is 1 +
                                                                 Fmax + 1: the extra 00 in front, the COBS frame of at
                                                                 most Fmax bytes, the 00 delimiter (spec.md section 4.4;
                                                                 Fmax = n + ceil(n/254), n = mtu, plus 4 with the CRC
                                                                 trailer). */
int32_t tpp_link_init(void *memory, uint32_t memory_len, const tpp_link_config *cfg, tpp_link **out);
    /* Take the memory; check size, alignment and ABI. On failure the memory stays the caller's. */
int32_t tpp_link_deinit(tpp_link *l);   /* Give the memory back. Runs no callback; open calls are dropped. The handle is
                                           stale afterwards: every entry point called with it returns BAD_STATE and
                                           writes nothing into the block; tpp_link_get_state reads CLOSED and
                                           tpp_link_next_deadline returns TPP_LINK_NO_DEADLINE. The block may be reused
                                           or freed. */
int32_t tpp_link_transport_up(tpp_link *l, uint32_t nonce, uint64_t now_ms);
    /* Start the handshake from CLOSED (else ignored, returns OK: spec.md section 8.3). nonce is the caller's first
       nonce (spec.md section 8.1): nonce 0 returns TPP_LINK_E_INVALID_ARGUMENT (after the due timers ran: section 4,
       rule 5, of this document). That it differs from the nonce of this side's previous attempt is the caller's duty;
       the core does not check it. */
int32_t tpp_link_transport_down(tpp_link *l, uint64_t now_ms);  /* Lose the session; every open call ends UNAVAILABLE;
                                                                   state CLOSED. From state HELLO no session existed: no
                                                                   EV_LOST (spec.md section 8.7). */
int32_t tpp_link_close(tpp_link *l, uint32_t reason, uint64_t now_ms);
    /* Local close (spec.md section 8.5). reason 0..255 (0 normal, 1 protocol error, 2 incompatible, others reserved but
       accepted; above 255 INVALID_ARGUMENT). Every open call and acknowledged publish ends UNAVAILABLE at once
       (on_result runs; no EV_LOST) and other pending packets are discarded. From ESTABLISHED or OPEN the CLOSE is
       queued: the next poll_send hands it out before anything else, the state is CLOSED at once (spec.md section 8.5),
       and until the CLOSE is taken everything received is dropped. From HELLO the state is CLOSED at once and nothing
       is sent. A CLOSED link drops all packets and sends nothing until transport_up. BAD_STATE in a callback. */
int32_t tpp_link_set_mtu(tpp_link *l, uint32_t mtu, uint64_t now_ms);
    /* The transport reports a new unit size; the limits are those of tpp_link_config.mtu, else INVALID_ARGUMENT. What a
       larger and a smaller size do is spec.md section 4.2: a larger size is used by messages started afterwards, one
       already started keeps its size; a size below the packet size kept for a message that uses the old size loses the
       session at once, inside the call, with TPP_LINK_LOST_MTU: the completions and EV_LOST are reported before it
       returns. It first runs the timers that are due (spec.md section 1). poll_send's buffer must hold the new size.
       Callbacks can run inside it; called inside a callback it returns BAD_STATE, like the other entry points that are
       not publish, call, cancel, reply or ping (BAD_STATE after deinit too). */
/* ---- the three entry points ---- */
int32_t tpp_link_receive(tpp_link *l, const uint8_t *data, uint32_t len, uint64_t now_ms);
    /* Bytes arrived: one unit (boundaries) or any chunk of a stream. Never keeps data. May run callbacks. */
int32_t tpp_link_tick(tpp_link *l, uint64_t now_ms);   /* Time is now: run due timers. May run callbacks. */
uint64_t tpp_link_next_deadline(const tpp_link *l);    /* When tick must run next, or TPP_LINK_NO_DEADLINE. */
int32_t tpp_link_poll_send(tpp_link *l, uint8_t *out, uint32_t cap, uint32_t *out_len, uint64_t now_ms);
    /* Write the next unit to send, or set *out_len = 0. Call until 0 after every other call. cap >= wire_unit_size. A
       unit returned here is taken (spec.md section 1, Conventions): the core never offers it again, so the caller sends
       it, and keeps it if the transport refuses it (section 7). Ask only when a unit can be sent. */
/* ---- messages and calls ---- */
int32_t tpp_link_publish(tpp_link *l, const tpp_link_publish_args *a, uint64_t now_ms);  /* Queue a publish. */
int32_t tpp_link_call(tpp_link *l, const tpp_link_call_args *a, uint32_t *call_id, uint64_t now_ms);
    /* Start a call. *call_id is the id on OK, 0 when the result is not OK. */
int32_t tpp_link_cancel(tpp_link *l, uint32_t call_id, uint64_t now_ms);
    /* Complete the call at once: on_result runs inside tpp_link_cancel with status CANCELLED (spec.md section 7.4). The
       CANCEL needs no tx slot and is sent only after the REQUEST got final ACK OK; until its CANCEL has its final ACK
       or the entry is freed, acknowledged sends on that channel return WOULD_BLOCK (spec.md section 7.4). A REQUEST not
       yet sent, or waiting for a BUSY resend, is dropped and no CANCEL is sent. OK with no effect when the call is
       already Cancelling (its deadline passed after the REQUEST was acknowledged). NOT_FOUND: the call never existed,
       was completed by a reply (a REPLY already received included), or was freed. */
int32_t tpp_link_reply(tpp_link *l, uint32_t call_id, int32_t status, const uint8_t *payload, uint32_t len,
                       uint64_t now_ms);
    /* Answer a served call; status 0..16 (else INVALID_ARGUMENT); payload is the response when 0, else optional detail.
       NOT_FOUND: no such call (freed by a CANCEL or the deadline, or already answered; one result for all three, as in
       the spec). WOULD_BLOCK (an acknowledged message in flight on the channel, or no tx slot), TOO_LARGE as for
       publish. NOT_OPEN: this side is receive-ready but not yet OPEN; the call stays served and the application calls
       again after TPP_LINK_EV_OPEN (spec.md section 7.3; section 6.1 of this document). */
int32_t tpp_link_ping(tpp_link *l, void *user, void (*on_result)(void *user, const tpp_link_result *r),
                      uint64_t now_ms);
    /* PING on channel 0 (spec.md section 8.5), empty payload; allowed in ESTABLISHED and OPEN (else NOT_OPEN).
       on_result (may be NULL) runs once: status 0 at its final ACK OK, another final status mapped as in spec.md
       section 7.5, UNAVAILABLE when the session is lost or closed; call_id is 0. WOULD_BLOCK while another channel 0
       message (SETUP, an earlier PING) is in flight. PING has no timer of its own: a dead peer is found by retry
       exhaustion. */
/* ---- streaming calls (ABI 1.1, spec.md section 7.7; UNSUPPORTED in a build with TPP_LINK_STREAMING 0) ---- */
int32_t tpp_link_send_item(tpp_link *l, uint32_t call_id, const uint8_t *payload, uint32_t len, uint64_t now_ms);
    /* Send the next ITEM of the request stream of an issued call; the payload is copied. Local results, in this order:
       INVALID_ARGUMENT (NULL payload with a length, or an item after the call's END), NOT_FOUND (the call is not open
       at this side), NOT_OPEN, UNSUPPORTED (stream_window of either side is 0), TOO_LARGE, NO_CODEC, WOULD_BLOCK (no
       credit, the channel's position is held, or no tx slot; TPP_LINK_EV_CAN_SEND follows). */
int32_t tpp_link_end(tpp_link *l, uint32_t call_id, uint64_t now_ms);
    /* Close the request stream with an END; OK means accepted: it goes behind the last item, once. A second END is
       INVALID_ARGUMENT; the other results are those of tpp_link_send_item. */
int32_t tpp_link_send_ritem(tpp_link *l, uint32_t call_id, const uint8_t *payload, uint32_t len, uint64_t now_ms);
    /* Send the next RITEM of the reply stream of a served call. The results are those of tpp_link_send_item; NOT_FOUND
       for a call that is not being handled (a call that is open only as an issued call included). The callee ends the
       stream with tpp_link_reply (status 0, no payload). */
int32_t tpp_link_consume(tpp_link *l, uint32_t side, uint32_t call_id, uint32_t n, uint64_t now_ms);
    /* The application has taken n items of the incoming stream of a call: the RITEMs at the caller (side
       TPP_LINK_SIDE_CALLER), the ITEMs at the callee (TPP_LINK_SIDE_CALLEE). Delivery never consumes. INVALID_ARGUMENT
       for n 0 or for n above the items delivered and not yet consumed; NOT_FOUND when the call is not open at that side;
       else OK, and a GRANT (RGRANT) is built when enough credit is free. */
/* ---- inspection ---- */
uint32_t tpp_link_get_state(const tpp_link *l);                     /* TPP_LINK_STATE_*. */
uint64_t tpp_link_now_ms(const tpp_link *l);                        /* ABI 1.2: the now_ms of the entry point in progress (the last one when none is): receive, tick,
                                                                       poll_send, publish, call, cancel, reply, send_item, end, send_ritem, consume, ping, close, set_mtu,
                                                                       transport_up and transport_down record the time they were given, and the callbacks that run inside
                                                                       them read it here. It never goes back (a smaller time reads as the last one, spec.md section 1).
                                                                       0 for a NULL link, a link never entered, or a stale handle. It reads one field and runs nothing:
                                                                       a callback may call it. The generated C service layer (generator.md 12.7) hands it to its handlers. */
int32_t tpp_link_get_peer_info(const tpp_link *l, tpp_link_peer_info *out);  /* Fill out (caller sets struct_size). */
int32_t tpp_link_get_counters(const tpp_link *l, tpp_link_counters *out);    /* Fill out (caller sets struct_size). */
#ifdef __cplusplus
}
#endif
#endif
~~~

tpp_link_peer_info: state is always the current state. version and the three peer sizes are those of the compatible
HELLO recorded for the current attempt, from that HELLO on (also in state HELLO, where a later HELLO may replace them).
agreed_names, schemas_equal and the codecs come from the SETUP exchange; before it they are 0, 0, -1 and -1. Everything
but state is cleared (codecs to -1) at a session loss, at a close and at a new entry into state HELLO.

How the entry points are used: after every call into the link (receive, tick, publish, call, cancel, reply, ping,
transport_up, transport_down, close, set_mtu), call poll_send until it reports 0 bytes, then sleep until
tpp_link_next_deadline or the next event. A callback may call publish, call, cancel, reply and ping (they run no
timers); the unit is sent by the loop afterwards. Units come out in the order of spec.md section 5.5, Which packet is
sent next. On entering ESTABLISHED the core queues one HELLO (E = 1, spec.md section 8.2) besides its SETUP, so the
first poll_send after the receive that completed the handshake returns that HELLO.

### 2.1 Typed helpers for C
Optional, outside the core and its ABI (the no-inline rule of section 3 does not reach it); included after tpp/link.h by
generated code and by hand. A helper encodes into scratch (at least codec->max_size bytes, else BUFFER_TOO_SMALL), then
makes the plain call; the result is the encoder's negative code or the call's. The core copies the payload, so scratch
is free on return. publish_msg has no result callback (use tpp_link_publish for one); decode is for the receiving side;
reply_msg answers a served call (rep NULL: empty payload, codec may be NULL). tpp_link_codec has no padding on 32-bit
and 64-bit targets: the two function pointers, then max_size and reserved (zero). Initialise it with designated
initialisers (.encode, .decode, .max_size, in this order, which C++20 also requires).

~~~c
/* tpp/link_typed.h: optional; static inline helpers over tpp/link.h. Not part of the core or its ABI; the core never
   includes it. */
typedef struct tpp_link_codec {
    int32_t (*encode)(const void *msg, uint8_t *out, uint32_t cap, uint32_t *len); /* TPP_LINK_OK or a negative code. */
    int32_t (*decode)(const uint8_t *in, uint32_t len, void *msg);                 /* TPP_LINK_OK or a negative code. */
    uint32_t max_size;                                                             /* Largest encoded size in bytes. */
    uint32_t reserved;                                                             /* Zero. */
} tpp_link_codec;
int32_t tpp_link_publish_msg(tpp_link *l, uint32_t channel, uint32_t id, uint32_t flags, const tpp_link_codec *codec,
                             const void *msg, uint8_t *scratch, uint32_t scratch_cap, uint64_t now_ms);
int32_t tpp_link_call_msg(tpp_link *l, uint32_t channel, uint32_t id, uint32_t deadline_ms, const tpp_link_codec *codec,
                          const void *req, uint8_t *scratch, uint32_t scratch_cap,
                          void (*on_result)(void *user, const tpp_link_result *r), void *user,
                          uint32_t *call_id, uint64_t now_ms);
int32_t tpp_link_reply_msg(tpp_link *l, uint32_t call_id, int32_t status, const tpp_link_codec *codec, const void *rep,
                           uint8_t *scratch, uint32_t scratch_cap, uint64_t now_ms);
~~~

The thermometer publish of section 1.1 by hand with it, in 6 lines (thermo_reading{centi_c, uptime_s} is in
thermo_codec.h; thermo_enc_reading returns the length, or 0 when cap is too small):

~~~c
static int32_t reading_enc(const void *m, uint8_t *out, uint32_t cap, uint32_t *len) {
    const thermo_reading *r = m; *len = thermo_enc_reading(out, cap, r->centi_c, r->uptime_s);
    return *len ? TPP_LINK_OK : TPP_LINK_E_BUFFER_TOO_SMALL; }
static const tpp_link_codec k_reading = { .encode = reading_enc, .max_size = 8 };   /* publish only: no decode */
uint8_t scratch[8]; thermo_reading r = { 2150, board_uptime_s() };
int32_t rc = tpp_link_publish_msg(link, 1, ID_READING, 0, &k_reading, &r, scratch, sizeof scratch, now);
~~~

### 2.2 The hub: several generated services on one link
Optional, like 2.1: tpp/link_hub.h (link/include/tpp/link_hub.h) and the library link/hub/hub.c (Bazel target //link/hub). It lets several generated services share one `tpp_link`: the generated service API of C (`api=service`, generator.md 12.7 and 12.13.3) calls it, and an application that uses that API only holds the hub and fills the config with it. The core is not changed and does not know the hub; the hub is the `user` and the callbacks of the config. No heap, no capacity constant: the hub is caller storage (40 bytes on a 64-bit machine, 24 on a 32-bit one, all zero is the start state), and each service object holds a `tpp_link_hub_node` of two pointers as its first member.

~~~c
/* The numbers of one table; the table unit writes it, the hub compares it by value. Write struct_size first. */
typedef struct tpp_link_table {
    uint32_t struct_size;                /* sizeof(tpp_link_table) */
    uint32_t names_count, names_digest, schema_digest;
    uint32_t channels_needed, stream_window_needed;
    const uint32_t *prefix_digests;      /* names_count + 1 entries */
    const uint8_t *codecs;               /* the codec ids, most preferred first */
    uint32_t codecs_len;                 /* 1..8 */
    uint32_t reserved;                   /* zero */
} tpp_link_table;
int32_t tpp_link_hub_attach(tpp_link_hub *hub, tpp_link_hub_node *node, const tpp_link_table *table,
                            const tpp_link_hub_ops *ops, uint32_t stream_window_needed);   /* called by the generated X_attach */
int32_t tpp_link_hub_on_event(tpp_link_hub *hub, void (*fn)(void *user, const tpp_link_event *e), void *user);
int32_t tpp_link_hub_fill(tpp_link_hub *hub, tpp_link_config *cfg);
int32_t tpp_link_hub_poll(tpp_link_hub *hub, uint64_t now_ms);
~~~

The order of the steps of the application: `X_attach(&hub, &service)` for each service, `tpp_link_hub_on_event` when it wants its events, `tpp_link_hub_fill(&hub, &cfg)`, `tpp_link_connect` (or a driver's connect), `X_use(&service, link, &codecs)` for each service, and then, in the loop, `tpp_link_conn_step` followed by `tpp_link_hub_poll` while that returns 1.
- `attach` puts the service in the list; the order does not matter, because an id belongs to one service. The first service fixes the table, and the others must have the same: equal `names_count`, `names_digest` and `schema_digest`, else INVALID_ARGUMENT. It also refuses a NULL, a service that is attached already, a frozen hub (after `fill`) and a table whose `struct_size` is too short. The hub keeps the address of the table, so the table must outlive the link.
- `fill` writes the names (count, digest and prefix digests), the schema digest, the codec list, the five callbacks (`on_message`, `on_request`, `on_item`, `on_ritem`, `on_event`) and `user = hub`, raises `stream_window` to what the services need (never lowers it) and freezes the hub. Every other field stays the caller's. It refuses with INVALID_ARGUMENT, and leaves the config untouched, for a NULL, a hub with no service, and a config that has one of those callbacks or `user` already; it answers ABI_MISMATCH, also untouched, for a config of another major version or a `struct_size` too short for the fields it writes. It may run again (for another config), and writes the same. In a build with `--//link:streaming=false` it leaves the item callbacks and the window alone.
- Routing: a message or a request goes to the service that owns the id; an id that no attached service owns, and a removed id, is answered UNKNOWN_ID. An item goes to the service whose slot holds the call (by the side and the call id); an item that no service holds is answered NO_HANDLER. A session event goes to every service, a call event to the service that owns the call.
- `tpp_link_hub_on_event` keeps the application's own hook, because the config's `on_event` is the hub's: the hub calls it last, once for every event. Call it before `fill`.
- `poll` runs the poll of every service, in the order of attach, and returns 1 when any consumed or retried something, when the core took a kept reply, or when it ran a `ready` step (step the link again), else 0. A `ready` step is the signal to a sender that was told WOULD_BLOCK (a served stream's send, a caller's put or end) that it can try again; it runs once after CAN_SEND and never when no send was refused. The steps and the callbacks of the generated service are given `now_ms`, the time `tpp_link_now_ms` returns for the call into the core that led to them (the poll's own `now_ms` for a step that the poll runs); a call function takes a deadline in milliseconds (0: the default of the method) and gives the call id, and every method has a generated cancel function (generator.md 12.7).
- Kept replies (generator.md 12.7; a slot grows from 40 to 80 bytes on a 64-bit machine, 8 slots by default, so the starter device object grows from 384 to 712 bytes; `PREFIX_SLOTS` lowers it): when the core refuses a reply of a served call with WOULD_BLOCK, the generated `PREFIX_reply_METHOD` (and `finish_` and `fail_` of a served stream) keeps the encoded reply in a slot of the service and returns OK; the poll sends it after `TPP_LINK_EV_CAN_SEND`, oldest first, and a call that ends first drops it. With no slot free the function returns WOULD_BLOCK and nothing was kept: the handler keeps the reply itself.

Cost: a message costs at most one dispatch call for each service, with nothing decoded until the owner is reached; no allocation, no lock. The tests are runtime-cpp link/tests/hub (attach, fill, route, events and an end-to-end run over a wire in memory).

## 3. Stable ABI
The rules, exactly:

1. Public structs and signatures use only uint8_t, uint16_t, uint32_t, int32_t, uint64_t, pointers and function
   pointers. No enum, bool, bit-field, long, size_t, float, double or union. Lengths are uint32_t, result codes
   int32_t, times uint64_t. No variadic function. No struct is passed or returned by value.
2. Function pointers take a void *user first. Every public name starts with tpp_link_ or TPP_LINK_. The library
   exports nothing else, has no global state and no inline function; the header is wrapped in extern "C".
3. Constants are macros with integer values. A value never changes and is never reused. Result codes are negative. A
   new code gets a new number.
4. The state is opaque and lives in caller memory; tpp_link_state_size says how large it is.
5. Every public struct starts with uint32_t struct_size and uint32_t abi_version. The caller writes sizeof and
   TPP_LINK_ABI_VERSION of the header it compiled against (TPP_LINK_HEAD does it). The library reads only the fields
   inside struct_size; the rest is zero, which means default.
6. Fields are only appended. A field never moves, changes type or changes meaning. No struct has implicit padding on a
   32-bit or a 64-bit target: after struct_size and abi_version come the pointers (and any 64-bit member), then the
   uint32_t members in an even number, with an explicit reserved field where the count would be odd. A release appends
   uint32_t fields in pairs and adds a static assertion that the first new field starts at or after the sizeof of the
   previous release.
7. A reserved field or flag is written as 0. The library returns INVALID_ARGUMENT for a non-zero reserved field of
   tpp_link_config and for a flag bit it does not know, so
   a new feature never becomes a silent no-op in an old library.
8. abi_version is (major << 16) | minor. A new field, function or constant raises minor. Anything else raises major.
   init and every call that takes a struct return ABI_MISMATCH for another major, or a struct_size below that of
   version 1.0. A major version has its own symbol prefix.
9. Structs the library fills (message, request, result, event, peer_info, counters) carry the library's struct_size.
   The application reads a field only if struct_size covers it. get_peer_info and get_counters fill min(caller
   struct_size, library size) bytes and write that number into struct_size. For structs the caller fills, the library
   accepts any struct_size from the 1.0 size of that struct upwards and ignores bytes it does not know. The library
   keeps the 1.0 size of each such struct as a named constant (TPP_LINK_<STRUCT>_SIZE_1_0 in the core, not the current
   sizeof) and accepts every struct_size from there upwards.
10. The ABI version and the link version of the wire (HELLO, spec.md section 8, Session) are independent.

How a struct grows. On a 64-bit target release 1.0 has tpp_link_config of 136 bytes (108 on a 32-bit target). The real
release 1.1 appended streaming (section 2: stream_window and reserved2, the two item handlers, arg2 and reserved of the
event, stream_window and reserved2 of peer_info, the struct tpp_link_item, the four functions and the two events); release 1.2 added one
function, tpp_link_now_ms, and no field (rule 8: a new function raises the minor number; 0x00010002); release 1.3 (0x00010003, the number of
this header) added tpp_link_conn_wake, the wake member of tpp_link_conn_hooks and the wake_signal member of the options of the UDP, serial and memory
drivers, with the constants TPP_LINK_UDP_OPTIONS_SIZE_1_2, TPP_LINK_SERIAL_OPTIONS_SIZE_1_2 and TPP_LINK_MEMORY_OPTIONS_SIZE_1_2 (section 7.2);
the sketch below is only an illustration of the rule, with a field that does not exist. A release that appends two
fields after the old end:

~~~c
    uint32_t reserved;       /* 1.0: last field; the struct ends at 136 (108 on 32 bits) */
    uint32_t max_idle_ms;    /* 1.1: new, at offset 136 (108); 0 = default */
    uint32_t reserved1;      /* 1.1: reserved, keeps the pair; the struct ends at 144 (116) */
~~~

Old caller, new library: the caller wrote struct_size = 136. The library reads a field only when its end is <=
struct_size (internal macro TPP_LINK_HAS), so max_idle_ms takes its default. No recompile. New caller, old library: the
caller wrote 144. The old library reads the 136 bytes it knows and ignores the rest. A caller that needs max_idle_ms
first checks that tpp_link_abi_version() has minor >= 1. A flag bit the old library does not know is refused (rule 7).

Sizes in bytes, taken from _Static_assert on the header sketch of section 2 (64-bit target / 32-bit target):
config 160 / 124 (1.0: 136 / 108), message 40 / 32, request 48 / 40, result 40 / 32, event 32 / 28 (1.0: 24 / 20), item 40 /
32, publish_args 48 / 36, call_args 48 / 36, peer_info 56 / 56 (1.0: 48 / 48), counters 152 / 152, transport_ops (section 7) 40 / 28; tpp_link_codec of section 2.1 (not ABI) 24
/ 16. The two columns differ only by the pointers.

## 4. Memory ownership
Nothing is allocated by Link. Every byte of state is in the block given to init. The core keeps no pointer to a caller
buffer except the ones named in the table.

| Buffer | Owner | From | To | Notes |
|---|---|---|---|---|
| State block (memory of init) | the core | init returns OK | deinit returns | State, rx slots, tx slots, two call tables (issued, served), stream frame buffer, two 64-byte channel 0 buffers (receive and transmit). Aligned to 8. Size from tpp_link_state_size. A NULL block or one not aligned to 8 is INVALID_ARGUMENT. On a failed init it stays the caller's and *out is set to NULL. The caller must not read or write it. |
| tpp_link_config and the codecs list | caller | before init | init returns | Copied (codecs: at most 8 bytes). The function pointers and user are kept in the state until deinit. |
| names_prefix_digests (const array) | caller | before init | deinit returns | The one array not copied (it can have 12257 entries). Const and unchanged; normally generated flash data. |
| Bytes given to receive | caller | the call | the call returns | Parsed in place. A fragment is copied into an rx slot; nothing else is kept. |
| Payload given to a callback | the core | callback starts | callback returns | Points into the packet being parsed or into an rx slot. Copy it to keep it. |
| Payload given to publish, call, reply | caller | the call | the call returns | Copied into a tx slot. The caller may reuse it at once. |
| publish and call args structs | caller | the call | the call returns | Not kept. on_result and user inside them are kept until on_result runs (a cancel and a session loss run it too). |
| tx slot | the core | publish, call or reply accepted | final ACK, or the last packet taken for a best-effort message | Holds the message for retransmission, and while it waits for a BUSY resend. Freed slot raises CAN_SEND. |
| rx slot | the core | first fragment accepted | delivery, or 3000 ms with no fragment of its message (silent drop; a duplicate or a gap restarts the timer) | Buffer for one message of at most max_message. |
| Struct given to a callback | the core | callback starts | callback returns | On the stack of the entry point. Not to be kept. |
| poll_send buffer, peer_info and counters out structs | caller | the call | the call returns | The core writes into them and keeps no copy. A retransmission is rebuilt from the tx slot. |
| user pointers | caller | given | last callback or deinit | Never dereferenced by Link. The caller keeps what they point to alive. |

The six rules:

1. Memory given to init belongs to the core until deinit returns. The caller does not touch it. After deinit the block
   may be reused or freed, and the handle is stale: every entry point called with it returns BAD_STATE and writes
   nothing into the block; get_state reads CLOSED and next_deadline returns no deadline.
2. Bytes passed in (receive, publish, call, reply) are read during the call; payloads are copied into a tx slot. The
   only pointers kept are those in the table: the state block, the const names table, and function and user pointers.
3. Bytes passed out in a callback are valid until the callback returns. The application copies what it needs.
4. poll_send writes into the caller's buffer and keeps nothing. The unit it returns is taken (spec.md section 1) and is
   not offered again.
5. Callbacks and timers.
   - Every entry point that takes now_ms first runs the timers that are due (spec.md section 1), so a callback can run
     inside any of them (receive, tick, poll_send, transport_up, transport_down, publish, call, cancel, reply, ping,
     close, set_mtu), on the thread of that call; never inside init, deinit, state_size, wire_unit_size, next_deadline
     or the get_ functions. set_mtu can lose the session, cause MTU, inside the call (see its comment).
   - Inside a callback the application may call publish, call, cancel, reply and ping. For a call made inside a callback
     the timer step does not exist: these five run no timers. The other entry points (receive, tick, poll_send, set_mtu,
     deinit, transport_up, transport_down, close) return BAD_STATE there.
   - When the completions and SESSION_LOST are reported, the state has already changed (HELLO or CLOSED) and the tables
     are cleared first (spec.md section 8.7): a publish, call or ping made from such a callback is refused with
     NOT_OPEN, and reply with NOT_FOUND.
   - The order at every entry point: (1) the handle checks and TPP_LINK_E_BAD_STATE (dead handle, or inside a callback
     for an entry point that is not allowed there); (2) the due timers run (this step does not exist for the five entry
     points inside a callback); (3) the arguments are checked, and an INVALID_ARGUMENT leaves everything else unchanged.
   - tpp_link_get_peer_info and tpp_link_get_counters run no timers: their dead-handle check (BAD_STATE) comes before
     the check of the out pointer (INVALID_ARGUMENT). The order of local rejections of publish and call is that of
     spec.md section 6.7; it is what step (3) and the later steps do.
   - One link has one owner thread; no locking.
6. Every length read from the wire is checked before use (list below). A bad value drops the packet or answers it with a
   status, and raises a counter. It never causes a write outside a buffer, an allocation, or a loop longer than the
   packet.

Wire lengths and counts that are checked (values are in spec.md section 3, The packet, with 3.5 and 3.6; section 4,
Transports; section 5, Channels, sequence numbers and sending order, with 5.4; section 6, Fragments, acknowledgements,
reliability, with 6.2 and 6.3; section 8, Session; and section 13, Limits and size budget; the names in capitals are the
drop reasons of section 3.6, Drop reasons):

| Where | Check | If it fails |
|---|---|---|
| Transport unit | not empty; with the CRC trailer at least 5 bytes and the CRC equal; stream frame: at most Fmax bytes (spec.md section 4.4), COBS decodes | drop: EMPTY_FRAME, CRC, FRAME_TOO_LONG, COBS; a stream resyncs at the next 0x00 |
| Packet | at most own max_packet after framing and CRC removal, on every binding; DATA and ACK at least 3 bytes, HELLO at least 18 | drop: OVERSIZE, TRUNCATED |
| Control byte | format is 0; type is not 3; reserved flag bits are 0 (HELLO: ignored); status bits of a progress ACK are 0 | drop: BAD_FORMAT, BAD_TYPE, RESERVED_FLAG |
| Packet varints | offset, total_len and the ACK offset: at most 3 bytes, minimal; offset 0..65534 (a progress ACK's offset 1..65534), total_len 1..65535; a progress ACK has its offset varint | drop: BAD_VARINT, TRUNCATED |
| Fragment | a first fragment's payload length at most total_len; a continuation has at least 1 payload byte, offset + len at most total_len, offset equal to the slot's next_offset | drop: BAD_FRAGMENT (a first fragment touches no sequence state); a duplicate (offset below) STALE_SEQ, a gap (above) GAP, each with a progress ACK when those are in use; a best-effort gap frees the slot |
| Slot | a fragmented message finds a free slot; an acknowledged continuation fragment finds its slot | ACK BUSY, the seq consumed (best effort: the message is lost, counted refused_busy; a continuation with no slot: drop NO_SLOT) |
| Channel | channel < channels | DATA with ACKREQ: ACK UNSUPPORTED, no state kept, no seq consumed; else drop: NO_CHANNEL (also for an ACK) |
| ACKREQ rules | REQUEST, REPLY, CANCEL, SETUP, PING have ACKREQ; CLOSE has none; no best-effort fragment on channel 0 | drop: PROTOCOL |
| Message header | complete in the first fragment; id varint 1..2 bytes, 1..16383; call_id not 0; deadline 1..3 bytes, 1..2097151; CANCEL has no payload; a first fragment has a payload byte after its header | ACK MALFORMED |
| Size, id | payload or total_len at most own max_message (channel 0: at most 64, never max_message); id in 32..31+agreed count, outside the reserved ranges | ACK TOO_LARGE (a CLOSE has no ACK: counted refused_too_large); ACK UNKNOWN_ID, never handed to the application |
| Call | call_id not already open at the callee; a free callee entry | ACK MALFORMED; ACK BUSY |
| HELLO | versions 1 <= lowest <= highest; nonce not 0 and not own; max_packet >= 20; max_message >= 1; frag_window >= 1; names_count <= 12256 | drop: BAD_HELLO |
| SETUP, PING | each TLV has 2 bytes left for its header and its length <= bytes left; NAMES 6, SCHEMA 4, CODECS 1..8, once each, in this order, none missing (first failure decides); a critical TLV (0x80 up) is refused; PING <= 8 bytes | ACK MALFORMED; ACK UNSUPPORTED |
| ACK | seq is the message in flight; a progress ACK only for a fragmented message and not when both sides are RELIABLE; its offset <= the highest end offset sent and < total_len | drop: UNSOLICITED_ACK, BAD_ACK |
| REPLY | call_id is open at the caller, not cancelled, not Replied; status 0..16 | not open: dropped, ACK OK; 17..255: status UNKNOWN |
| Configuration (init and tpp_link_state_size; not wire data) | ack_timeout_ms and reassembly_timeout_ms at most 65535; retries, rx_slots, tx_slots, max_calls and frag_window at most 255; setup_timeout_ms below 2^31; the other limits are in the comments of tpp_link_config (section 2); rx_slots and tx_slots 0 mean the default 2 | INVALID_ARGUMENT (state_size returns 0) |

## 5. What C++ adds, what Kotlin does differently
### 5.1 C++20 (tpp/link.hpp, header only)
C++ adds no behaviour. It makes the C contract hard to misuse. No exceptions, no RTTI, no heap.

- std::span<const std::byte> for every buffer, instead of pointer and length.
- Link<Limits> is non-copyable and non-movable. It owns its storage in member arrays sized from Limits at compile time
  (a structural class as template argument: max_packet, mtu, channels, max_message, rx_slots, tx_slots, max_calls,
  handlers, stream and scratch) and calls deinit in its destructor. Limits::stream reserves the frame buffer of a
  byte-stream transport; Limits::scratch is the size of the encode buffer (0 = max_message). Config has names,
  schema_digest, codecs, timers and nonce (a plain function, std::uint32_t (*)(), returning a 32-bit value); Facts is
  {mtu, boundaries, integrity, ordered, reliable}.
- Result<T> and Status replace exceptions: a value holding a T or a negative code, with explicit operator bool.
  WOULD_BLOCK is a normal Status.
- Call is a scoped handle; an explicit Call::cancel() cancels the call if it has not completed and runs the done
  callback with CANCELLED, as in C. Only the destructor cancels without running the done callback, because what the
  callback captured may be gone by then; move assignment over a Call that is still open does the same for the old call.
- Topic<T> carries id, channel and acknowledged; Method<Req, Rep> carries id and channel (a call is always
  acknowledged). A Codec concept: CodecFor<T>::encode(const T&, std::span<std::byte>) -> Result<std::size_t> and
  CodecFor<T>::decode(std::span<const std::byte>) -> Result<T>. Generated code instantiates exactly this; hand-written
  code specialises CodecFor.
- link.on(topic, fn) and link.serve(method, fn) fill a fixed handler table (Limits::handlers). Every stored callable (a
  handler of on or serve, the event handler, and the done callables of publish, call and ping alike) must be trivially
  copyable, trivially destructible, aligned no more strictly than a pointer and at most four pointers in size, checked
  at compile time. An id with no entry is answered NO_HANDLER. link.retire(id) marks an id retired, a local mark
  (spec.md section 9.3): a send of it returns UNKNOWN_ID and an arriving one is answered UNKNOWN_ID.
- link.pump(transport, now): receive, tick, poll_send and send in one call, returning when to come back. It asks
  poll_send only when the transport can send, and keeps a unit the transport refuses (spec.md section 1). Optional; the
  three entry points stay public. up, down and mtu_changed(mtu, now) are methods of Link: pump calls up and down only
  (never mtu_changed), and only when the transport has connected(), when its value changes; any other transport calls
  them (and mtu_changed) itself. The wrapper links the C core, it does not copy it.
- link.close(reason, now) and link.ping(fn, now) wrap tpp_link_close and tpp_link_ping, with the same results; fn gets
  the final status.
- Storage<Limits> and Connection (section 1.4) sit over Link<Limits>: Storage is the aligned memory of one link and of
  one tpp_link_conn, constant-initialised so that it may be a constinit static; Connection is a copyable handle that is
  the same type for every transport, with operator-> to LinkBase. Link<Limits> and LinkBase stay as described here. The
  factories are Connect and Use of udp::, serial:: and memory::, each with an Options struct (require and missing; also
  os_error, mtu, bind_address and bind_port where the driver has them). They return Result<Connection>: Unsupported,
  InvalidArgument, Io, or BadState for a Storage in use. Config has no transport facts and no mtu: they come from the
  driver and from Limits::mtu. A byte-stream transport (serial) needs Limits::stream = true.

#### Streaming calls in C++ (ABI 1.1, spec.md section 7.7)

A streaming call is a call in which items also travel: the ITEMs of the caller, closed by one END, and the RITEMs of the callee. The core knows no
method classes; the typed layer does, with one descriptor for each of the three shapes beside `Method`, and follows the MUST table of spec.md section 7.7:
the REQUEST of a request stream has no payload, the END comes after the last ITEM, a reply stream has no END and ends with a REPLY of status Ok and no payload.

| Method | Descriptor | Handler of `serve` | Handle `call` returns |
| --- | --- | --- | --- |
| request stream, one reply | `RequestStreamMethod<Item, Rep>{.id, .channel}` | `f(Incoming<Item>&, Reply<Rep>)` | `Result<RequestStreamCall<Item>>`, with `done(const Outcome<Rep>&)` |
| one request, reply stream | `ReplyStreamMethod<Req, Item>{.id, .channel}` | `f(Incoming<Req>&, StreamReply<Item>)` | `Result<Call>`, with `items(Incoming<Item>&)` and `done(Rpc)` |
| both streams | `BothStreamsMethod<ReqItem, RepItem>{.id, .channel}` | `f(Incoming<ReqItem>&, StreamReply<RepItem>)` | `Result<RequestStreamCall<ReqItem>>`, with `items(Incoming<RepItem>&)` and `done(Rpc)` |

`link.call(m, deadline_ms, done, now)` starts a request stream, `link.call(m, req, deadline_ms, items, done, now)` a reply stream and
`link.call(m, deadline_ms, items, done, now)` both. Every callable is stored as in section 5.1 (trivially copyable, at most four pointers).

- `Limits::stream_window` (`std::uint32_t`, default 4, 0..15) is the window W of this side. It is cut to `TPP_LINK_STREAM_WINDOW_MAX` (`Limits::window()`); 0 turns
  streaming off for this link; in a build without streaming (`--//link:streaming=false`) it is 0 whatever is written, the link has no slot table and no byte more.
  HELLO byte 15 carries it, so a C++ link says W = 4 where it said 0 before. `serve` of a streaming method and every streaming send answer `Unsupported` when
  this side or, for `call`, the peer (`tpp_link_peer_info.stream_window`) has no window: nothing is sent.
- `Incoming<T>` is what a handler of a served method or the item handler of a call is told: `step` (`Step::Start` the REQUEST arrived, `Step::Item`, `Step::End` the caller
  closed its stream (`Ev::RequestEnd`), `Step::Failed` a reply item or a grant ended with a status other than Ok (`Ev::StreamFailed`; `status` says which), `Step::Ended` the call
  ended without the handler (below), `Step::Ready` a refused send can be tried again (below)), `call_id`, and
  `value`, the decoded item (the request itself at `Step::Start` of a reply stream). A handler that returns Ok for an item has taken it, and the layer consumes it
  (`link.consume`) as soon as the core has counted it; `in.keep()` says "not yet", and the application consumes later with `link.consume(Side::Callee, id, n, now)`
  (`Side::Caller` for reply items). `Step::End` and `Step::Failed` are events: a reply that finds no room is answered `WouldBlock` or `Busy`, and the layer runs the step
  again at the next `Ev::CanSend`. A handler that answers an item `Busy` makes the caller send it again.
- `Step::Ended` is the last step of a served call, for all three shapes: the call ended and the handler did not end it, and `status` says how: `Rpc::Cancelled` (the caller cancelled,
  `Ev::CallCancelled`), `Rpc::DeadlineExceeded` (the deadline passed, `Ev::CallExpired`) or `Rpc::Unavailable` (the session was lost, `Ev::Lost`, or closed or taken down by `close` or `down`). It is run
  once for each such call, and never after the handler's own answer that was accepted (`finish()`, `fail()`, a reply: that is the end it knows). The handler frees what it kept for the call
  there: the `StreamReply`, a flag such as "a reply stream is active", an item held with `keep()`. After it, `send`, `finish` and `fail` of the `StreamReply` (and `ok`, `fail` of a `Reply`) return
  `NotFound`, and a handler treats `NotFound` from any of them as the end of the call too (the second signal, for a copy that lives outside its state). Its return value is ignored. The `Link`
  does not run it when it is destroyed. The caller side needs no step: `done` runs once with the status that ended the call (`Cancelled` for its own `cancel()`, `DeadlineExceeded`,
  `Unavailable` for a session lost or closed, or the callee's own status), and the slot of the call is free when it runs.
- `Step::Ready` tells a sender that was refused that it can try again (generator.md 12.8: the `ready` step of the C service layer). A send, a `finish()` or a `fail()` of a `StreamReply` that answers `WouldBlock` marks its
  call (one mark for each call, however many were refused; for a finish or fail that is the case when no `Limits::parked` entry was free, runtime-cpp commit 260f40b), and at the next `Ev::CanSend`, after the parked replies and the retried End and Failed steps, the handler of a reply stream or of both streams
  is run once with `Step::Ready` (`value` is null, `status` is Ok, its result is ignored). It is never run for a call whose send was not refused, nor after `Step::Ended`, nor after the handler's own `finish()`
  or `fail()` was accepted, nor for one that was kept (the call has ended for the handler; a mark that an earlier refused send left is dropped). A handler that ends its call from `Start` and `Ready` must try the finish again in `Ready`. It is a signal to try again and not a promise: the send in it can answer `WouldBlock` again, and `Step::Ready` follows the next `Ev::CanSend`. The handler of a request
  stream with one reply sends no items and gets none.
- `RequestStreamCall<Item>` is a `Call` with `send(const Item&)`, `send(const Item&, now)`, `end()`, `end(now)` and `bool ready()`. `ready()` is the caller's side of `Step::Ready`: true once after a `send` or `end`
  of this call answered `WouldBlock` and an `Ev::CanSend` has come since; reading it clears it; false for a call that is over, an empty handle, and a call none of whose sends was refused. It is a poll and not a
  callable on purpose: a stored callable would cost every entry of the table of results awaited another function pointer and closure (40 bytes on a 64-bit machine, in every build, streaming or not);
  the two flags are padding bytes of the entry, so no size changed. `StreamReply<Item>` is what the callee keeps: `send(const Item&)`,
  `finish()` (the REPLY, status Ok, no payload; kept and answered Ok when the core refuses it and a `parked` entry is free, else `WouldBlock` and `Step::Ready` follows), `fail(Rpc)` (the same) and `call_id()`. `fail(Rpc::Ok)` of a `StreamReply`, and `Reply::fail(Rpc::Ok)`, send nothing and return `InvalidArgument` (a failure with Ok would be a
  finish; the call stays open). A send returns `WouldBlock` when there is no credit or the channel's position is held (a long
  stream should have a channel of its own, spec.md section 7.7); `Ev::CanSend` says when to try again for the link, `Step::Ready` and `ready()` for the sender that was refused, and the loop below just tries on every turn.
- On `LinkBase` the four sends of the C core, with the time kept like the other entry points: `Status send_item(call_id, std::span<const std::byte>, now)`,
  `Status end(call_id, now)`, `Status send_ritem(call_id, std::span<const std::byte>, now)` and `Status consume(Side, call_id, n, now)`, where `Side` is `Side::Caller` or `Side::Callee`.
- `Link<Limits>` holds two slots (`StreamSlot`) for each entry of `max_calls`, none without a window; no heap. `Ev::RequestEnd` and `Ev::StreamFailed` are
  events for `on_event` too (`Event::arg2` is the status of `Ev::StreamFailed`).

One complete program: the app sends the numbers 1 to 100 as items, then ends the stream, and the device answers with their sum. Two links over a wire in memory, on a clock that
the program moves. The same program, and one for each of the other two shapes, are in `link/examples/streams` of runtime-cpp, where a test compiles and runs them.

~~~cpp
#include <cstdio>
#include <cstring>

#include "link/drivers/memory/memory.hpp"

using namespace tpp::link;

struct Number { std::uint32_t value; };  // one item, one request or one reply: four bytes copied as they are

template <>
struct tpp::link::CodecFor<Number> {
  static Result<std::size_t> encode(const Number& v, std::span<std::byte> out) {
    if (out.size() < sizeof v) return Status::BufferTooSmall;
    std::memcpy(out.data(), &v, sizeof v);
    return sizeof v;
  }
  static Result<Number> decode(std::span<const std::byte> in) {
    Number v{};
    if (in.size() != sizeof v) return Status::InvalidArgument;
    std::memcpy(&v, in.data(), sizeof v);
    return v;
  }
};

constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .max_message = 64};  // stream_window is 4 unless you say otherwise
constexpr Config kConfig{.names = {.count = 1, .digest = 0x57E4}, .codecs = {Codec::Raw}};
constexpr RequestStreamMethod<Number, Number> kSum{.id = 32, .channel = 1};  // what protoc-gen-link would write
constinit Storage<kLimits> g_device, g_app;

int main() {
  memory::Wire<244> wire;
  Connection device = memory::Connect(g_device, wire.a(), kConfig).value();
  Connection app = memory::Connect(g_app, wire.b(), kConfig).value();

  std::uint32_t total = 0;  // the device adds every item and answers when the stream is closed
  device->serve(kSum, [&total](Incoming<Number>& in, Reply<Number> reply) -> Status {
    if (in.step == Step::Start || in.step == Step::Ended) total = 0;  // the sum belongs to one call: Ended is a call that ended without a reply
    if (in.step == Step::Item) total += in.value->value;  // Ok = taken: the layer consumes it, and the credit flows back
    return in.step == Step::End ? reply.ok(Number{total}) : Status(Status::Ok);
  });

  std::uint64_t now = 1000;
  std::uint32_t answer = 0, next = 1;
  bool done = false, ended = false;
  RequestStreamCall<Number> call;
  bool started = false;
  for (; now < 21000 && !done; ++now) {  // the clock moves a millisecond at a time; a board pumps with its own
    device.pump(now);
    app.pump(now);
    if (!started && app->state() == State::Open) {
      auto r = app->call(kSum, 5000, [&answer, &done](const Outcome<Number>& o) { answer = o.value.value, done = true; }, now);
      if (r) call = std::move(r.value()), started = true;
    }
    if (!started) continue;
    if (next <= 100 && call.send(Number{next}, now)) ++next;  // WouldBlock: no credit yet; try again
    if (next > 100 && !ended) ended = call.end(now).ok();
  }
  std::printf("sum of 1..100: %u\n", static_cast<unsigned>(answer));
  app.close();  // before the wire goes
  device.close();
  return answer == 5050 ? 0 : 1;
}
~~~

#### Generated services in C++
With `api=service` the generator writes, for each service, a header `NAME.service.hpp` whose class holds the members of the service: one port for each topic and method (`TopicPublisher<T>`, `TopicSubscriber<T>`, `UnaryCaller<Req, Rep>`, `ServerStreamCallee<Req, Item>`, and the others of tpp/link/cpp/ports.hpp), the codecs, and the static members `kMaxMessage`, `kStreamWindowNeeded`, `kHandlersNeeded` and `Fits(limits)`. A program makes it with `Use`, on a `LinkBase&` (a `Link<Limits>`, or `*connection`) or on a handle that has `operator->` (a `Connection`; the concept `LinkHandle` of tpp/link/cpp/service.hpp). `Use` checks that the link was made with the table of the service (the count, the names digest and the schema digest, from `LinkBase::names_count()`, `names_digest()` and `schema_digest()`), then reserves the handlers of the service with `LinkBase::reserve(ids, retired)`; the result is in `status()`: Ok, InvalidArgument (another table, a second `Use` of the service, an id claimed already), BufferTooSmall (`Limits::handlers` too small) or BadState (a closed Connection). Any number of services can use one link. A second `Serve` of an id that has a handler is InvalidArgument and keeps the first; a second `Subscribe` of a topic replaces the first. The numbers of the whole link are in the table unit `NAME.table.hpp` (`kNames`, `kSchemaDigest`, `kHandlersNeeded`, `Fits`). A call that answers `WouldBlock` is asked again at the next turn; generator.md 12.8 has the two rules that tests found for calls in one turn and for replies inside a handler (twoway_test.cc). A reply that the core refuses with `WouldBlock` is kept by the Link, in one of the `Limits::parked` entries (1 by default, cut to `max_calls`, 0 for none; each is 12 bytes plus `min(scratch, max_message)` rounded up to 4), and is sent at the next `Ev::CanSend`, oldest first: `Reply::ok` returns `Ok` for a kept reply and `WouldBlock` only when no entry is free (the same for `StreamReply::finish` and `fail`, which are then followed by `Step::Ready`, section 5.1), and a call that ends drops its kept reply (parked.hpp, and the section "Generated services (C++)" of the README of runtime-cpp). The files, the members and a complete device and host program are in generator.md 12.4, 12.6, 12.11 and 12.13; the programs run in runtime-cpp link/tests/service.

### 5.2 Kotlin (pure second implementation, no NDK)
Kotlin is written from spec.md and tested with the same vectors. It does not wrap the C core: no JNI, no .so per ABI,
no native crash, no native packaging. Two layers:

- LinkCore: the same three entry points on ByteArray (receive, tick and nextDeadline, pollSend) with a Long clock. No
  coroutines, no I/O. The vectors run against it.
- LinkConfig (of LinkCore) takes the list d(0)..d(n) of the name digests (n + 1 values, or an empty list when there is
  no table). HELLO carries only names_count; k and the digest d(k) travel in the NAMES entry of SETUP (spec.md sections
  8.5 and 9.3), where k = 0 has digest 0.
- The LinkCore constructor validates its configuration and transport facts and throws IllegalArgumentException for what
  the C init refuses with INVALID_ARGUMENT, and it copies the lists it is given (namesDigests, codecs). setMtu returns
  INVALID_ARGUMENT where tpp_link_set_mtu does.
- transportUp returns INVALID_ARGUMENT for the nonce 0, as tpp_link_transport_up does. It does not compare the first
  nonce with earlier ones: that is the caller's duty (spec.md section 8.1).
- peerInfo follows tpp_link_peer_info (section 2).
- A call that returns a result that is not OK returns the id 0, as tpp_link_call does.
- nextDeadline returns Long.MAX_VALUE for "no deadline". The clock is a non-negative Long in milliseconds. A deadline
  that would pass Long.MAX_VALUE - 1 is cut to Long.MAX_VALUE - 1 (never to Long.MAX_VALUE, which means no deadline);
  the cut is the defined behaviour, so a clock near the end of the Long range does not overflow a timer.
- LinkCore has one listener. A completion carries the call id (0 for a publish and a ping) and the channel (0 for a
  ping), which is enough because one acknowledged message is in flight per channel. The channel of a call is the channel
  of its REQUEST, for every end of the call (a REPLY may come on another channel, and a call that ends without a REPLY
  has none).
- A listener must not throw. If one does:
  - the core goes on as if it had returned: a throwing onMessage or onRequest is a handler result outside the list, so
    the answer is MALFORMED and handler_bad_result counts it;
  - the core completes the entry point and then throws the first exception to the caller of the entry point; later ones
    are attached to it as suppressed. Every Throwable is contained, an Error too; with nested entry points (a call from
    inside a callback) only the outermost one throws;
  - the result of the entry point is then not returned: a unit that pollSend had written is lost to the caller, like a
    unit that the transport fails to send (see "Loss of a unit" below).
- The nonce source is asked, at the restart after a session loss, before any state changes; if it throws, the exception
  reaches the caller of the entry point and the session is as it was.
- Loss of a unit. A unit that the core made and the caller did not send (the transport failed to send it, or a throwing
  listener lost the result of pollSend) is a lost unit like any other; the core is never asked for the same packet twice
  (spec.md section 1). How the protocol recovers, by packet type:
  - DATA of an acknowledged message (acknowledged publish, REQUEST, REPLY, CANCEL, SETUP, PING): by retransmission, when
    the ACK timer expires (spec.md section 6.4); a best-effort message is not repeated;
  - HELLO: by its own schedule (spec.md section 8.2);
  - ACK: by the sender's retransmission of the message it would have acknowledged;
  - CLOSE: not at all (it has no ACK and is sent once); the peer finds the loss by retries.
- Link: coroutines over LinkCore and a Transport. For a transport of your own the constructor is Link(scope, config,
  transport, clock, nonces, subscriptionBuffer = 16); for the transports of the runtime use Connect or Use (section
  1.4), which take the last three as LinkOptions. A driver in another module starts its link with startLink and
  Ownership (section 1.4). One internal coroutine owns the core (so "one owner per link" holds
  for every caller), reads the transport, runs timers at nextDeadline and sends what pollSend returns.

| Topic | C and C++ | Kotlin |
|---|---|---|
| Memory | the caller gives all of it | JVM heap, ByteArray copies; the same max_message applies |
| Send when full | WOULD_BLOCK | the suspend function waits for a slot, in order (Link: behaviour, order of sends) |
| Acknowledged publish | on_result later | suspend publish returns after the final ACK |
| Topic | C++ Topic<T> carries id, channel and acknowledged | Topic(id, channel, codec): the flag is the parameter acknowledged of publish (default false), so one constant serves both kinds of publish |
| Call | args and on_result | suspend call with a kotlin.time.Duration; cancelling the coroutine sends CANCEL |
| Errors | result codes and statuses | CallFailed(status) and LinkException subclasses (InvalidArgument, LinkUnsupported and ConnectFailed from connect); coroutine cancellation is not an error |
| Open | tpp_link_<name>_connect or _use; C++ <name>::Connect or Use (section 1.4) | Udp.connect, Memory.connect, Bluetooth.connect (an extension: import dev.tpp.android.bluetooth.link.connect), and use for each |
| Subscribe | on_message, switch on id | subscribe(topic): Flow<T>, local only (v1 has no subscribe message); no collector means NO_HANDLER |
| State | tpp_link_get_state, on_event | state: StateFlow<LinkState> |
| Close, ping | tpp_link_close, tpp_link_ping | close(reason); suspend ping() returns after the final ACK, throws CallFailed(UNAVAILABLE) when the session is lost |
| Threads | one owner | any coroutine may call |

Link (coroutines): behaviour
- Transport fault: a send that throws, an event stream that ends or throws, or a refused size (below) is transport down
  and ends the session at once, and the application gets a notice; the next Up starts a new session. WOULD_BLOCK does
  not exist for a Kotlin transport: send suspends.
- Up while up is an implied Down followed by the Up: the session is lost with TRANSPORT_DOWN and a new one starts.
- Received or UnitSize outside an Up .. Down is passed to the core in stream order (a CLOSED core drops packets); Link
  does not police the transport.
- A unit the core made for an earlier connection is dropped by Link and never written into a later connection.
- The reason of a Down is the transport's own (for BLE a BluetoothDown that holds a GattFailure); Link does not report
  it; the application reads it from its transport.
- A transport emits Down only for a connection for which it emitted Up.
- Unit size. The core is built with the mtu of the facts, the unit size at the start. Link keeps the size it last gave
  the core, and an Up or a UnitSize with that size changes nothing. Otherwise:
  - at an Up with another size, Link calls setMtu before transportUp: the core is CLOSED, so no session can be lost, and
    the HELLO is made for the new size;
  - at a UnitSize while the connection is up, Link calls setMtu at once, in the order of the stream, with the effect of
    spec.md section 4.2: a larger size is used by the messages started afterwards; a smaller size, below the packet size
    kept for a message that uses the old size, loses the session inside that call with the cause MTU (state HELLO, a new
    session at the new size, the transport stays up);
  - a size that the core refuses is a transport fault.
- Link's queue. A send that the core answered WOULD_BLOCK waits in Link's queue as a suspended call, and a suspended
  call must end: at a session loss, at a local close and at a transport fault it fails with UNAVAILABLE, a best-effort
  publish too. Nothing is kept for the next session. This differs from the core, which reports nothing for a best-effort
  publish it had already accepted (spec.md section 8.7): that publish has returned and nothing waits for it.
- Order of sends. Link keeps one lane for each channel, for the publishes, calls and replies on it (a reply is on the
  channel of its call), and one lane for the pings. The rules:
  - A send never passes an earlier waiting send of its lane, whatever the earlier one waits for: a tx slot, a call
    entry, a free acknowledgement or OPEN. A waiting send does not hold up the other lanes. The exception to this
    is stream credit (spec.md section 7.7): an ITEM or an RITEM that waits for credit holds only the later sends of
    its own call (its ITEMs and END, or its RITEMs and REPLY), and a send of another call of the lane passes it.
  - Pings have their own order: they are one lane, they wait behind no channel and no channel waits behind them.
  - A reply may pass a waiting call of its lane. This is the second exception: without it two links that both wait for
    call entries block each other, because the entries are held by calls that wait for the peer's replies, and the
    peer's replies wait behind its own calls. A reply is still held by a waiting publish, by a waiting reply and by a
    reply that waits for OPEN.
  - A waiter that is cancelled or whose time ran out leaves its lane, and the sends behind it move up at once. A CANCEL
    is not a waiter: the core takes it without WOULD_BLOCK, so it is in no lane. A call that is passed over keeps its
    deadline.
  - A send behind a reply that waits for OPEN (the core refused it as NOT_OPEN, see serve below) waits for OPEN too,
    and ends UNAVAILABLE at a session loss; it does not fail with NOT_OPEN at once.
  - Best-effort publishes are not ordered against acknowledged ones: Link takes a best-effort publish while an
    acknowledged message is in flight, and on the wire it may arrive before it (spec.md section 1: the order between
    the two sequence spaces of a channel is not promised). The order that holds is among the acknowledged publishes,
    calls and replies of a channel.
- State and events. state is always current: it is the state of the core after the last step of the owner, and a slow
  collector sees the latest value. events keeps 64 events for a slow collector and drops the oldest, so an OPEN or a
  SESSION_LOST can be missed: read state for facts and events for notices. Link's own logic never reads either flow.
- The timeout of call counts from the call to Link, also while it waits for a slot. With none left it ends
  DEADLINE_EXCEEDED and nothing is sent.
- subscribe: one bounded queue per collector (default 16). The result is OK when at least one queue took the message,
  BUSY when all are full, NO_HANDLER with no collector. The owner never waits for a collector.
- serve:
  - a returned payload is a REPLY with status 0; CallFailed(status, detail) is that status and detail; any other
    exception is INTERNAL (13) with no detail; cancellation sends nothing;
  - a reply refused as TOO_LARGE is sent once more as INTERNAL with no payload;
  - a reply refused as NOT_OPEN is kept and sent at the event OPEN (section 6.1).
- Typed layer: the functions publish, subscribe, call and serve that take a Topic or a Method (extension functions of
  Link, in package dev.tpp.link). Codec<T> is the typed codec of that package; a wire codec id stays an Int in
  LinkConfig.codecs (1 = protobuf), and the codecs themselves are written or generated by the caller. A codec's encode
  failure reaches the caller of publish and call unchanged. A decode failure is a DecodeFailed thrown by decode (any
  other exception of decode, an Error excepted, counts as one):
  - a PUBLISH that a subscribe(topic) collector cannot decode:
    - the decoding runs on the owner, once for each collector, before the message is queued; the collector skips the
      message and its flow goes on (no exception, no null, no LinkNotice: one bad peer message must not end a
      subscription);
    - the answer is OK when a collector took the message (a raw subscribe of the same topic, which cannot fail, counts);
      else BUSY when one could decode it but its queue was full; else, when every collector failed to decode, ACK
      MALFORMED (the handler result INVALID_ARGUMENT);
    - the sender of an acknowledged publish gets CallFailed(INVALID_ARGUMENT) (spec.md section 7.5); a best-effort
      publish is dropped and counted as refused; the failure is visible only there;
  - a REQUEST that serve(method) cannot decode: the request is acknowledged OK and the REPLY has the status
    INVALID_ARGUMENT (3) with no detail, so the caller sees CallFailed(INVALID_ARGUMENT); the decoding runs in the
    handler coroutine, not on the owner, and the user's handler does not run. A reply that cannot be encoded (an
    exception of encode) is INTERNAL (13), as for any other exception of a handler;
  - a REPLY with status 0 that call(method) cannot decode: call throws DecodeFailed, a LinkException that is not a
    CallFailed. The call is complete (the handler ran once; no CANCEL is sent). A REPLY with a non-zero status is a
    CallFailed as before, and its detail bytes are not decoded.
- The first nonce of every transport up comes from the NonceSource and is corrected by the rule of spec.md section 8.1:
  a value that is 0 or equals this side's previous nonce, of any attempt (a restart nonce too), becomes the previous
  nonce plus 1, and 1 is added again while the value is still forbidden; FFFFFFFF + 1 wraps to 0, which is forbidden, so
  the result is 1. FreshNonces does not predict the previous nonce; it reads latestNonce, the read-only property of the
  core's endpoint that holds the own nonce of the latest attempt, so a restart nonce that the core changed because it
  equalled the peer nonce is known too (section 1.4).
- close(reason) closes the Link for good: it waits until the CLOSE has been handed to the transport, later calls throw
  LinkClosed, and the transport is closed when the link was made by connect; a link made by use leaves what it was
  given (the channel, the GATT client, the end) as it was (section 1.4). A session-only close is not offered in v1.
- The would_block counter also counts Link's own retries.

Android BLE is three packages of runtime-kotlin, under android/bluetooth:
- dev.tpp.android.bluetooth.gatt: a GATT client that knows nothing of Link and has no Android class (GattClient,
  GattConfig, GattClock, GattProfile, GattClientEvent, GattFailure, and the Gatt interface it runs over).
- dev.tpp.android.bluetooth.platform: the binding of that client to android.bluetooth (AndroidGatt and the scanner
  GattScanner).
- dev.tpp.android.bluetooth.link: Link over the GATT client (BleLinkTransport, LinkProfile, LinkScanner, BluetoothOptions,
  and the object Bluetooth with use and, as an extension function, connect: section 1.4).

Only platform and link use Android classes. Kotlin 2.5.0 and kotlinx.coroutines 1.11.0 are the versions chosen in the
research notes.

- minSdk 33, targetSdk 37. The platform package uses only the API 33 forms of the GATT calls:
  writeCharacteristic(characteristic, value, writeType), writeDescriptor(descriptor, value) and
  onCharacteristicChanged(gatt, characteristic, value). They do not exist on API 31 and 32, so a minSdk of 31 would
  need a second code path with deprecated calls. The permission names are those of API 31 (BLUETOOTH_CONNECT, and
  BLUETOOTH_SCAN with neverForLocation for the scanner).
- connectGatt, by API level: from API 37 the form that takes a BluetoothGattConnectionSettings and an Executor
  (transport LE, no autoConnect, the automatic MTU exchange off because the transport has its own MTU step); on API 33
  to 36 connectGatt(context, false, callback, TRANSPORT_LE). In the SDK of API 37 every form that takes a Context is
  deprecated, but below API 37 it is the only one: it is the one deprecated call of the package (one function, with a
  suppression and a comment). Every other call is the API 33 form and not deprecated.

#### Generated services in Kotlin
With `api=service` the generator writes, for each service, an object (for example `ThermometerLink`) whose `use(link, codecs)` gives a class with one port for each topic and method: `TopicPublisher`, `TopicSubscriber`, `TopicPort`, and `UnaryCaller`, `UnaryCallee`, `ClientStreamCaller`, `ServerStreamCaller`, `BidiStreamCaller` and the matching callees and ports of the package `dev.tpp.link.ports`. A port is a small class over a `Link` and a descriptor (`UnaryCaller(link, method, deadline)`, `TopicPublisher(link, topic, acknowledged)`); a caller or a publisher is called as the member itself (`thermometer.configureReporting(request)`), a callee is installed with `serve { ... }`, a subscriber gives a `Flow` with `subscribe()`. The constants of the service (ids, channels, deadlines, sizes, `STREAM_WINDOW_NEEDED`) are in its object; the numbers of the whole link are in the table object (`LinkTable`, or `AcmeTable` for `table: {name: acme}`), whose `config(base)` gives the `LinkConfig` for `Udp.connect` or another `connect`, and whose `check(link)` throws IllegalArgumentException when `Link.config` is of another table. `Link.config` is a public `val config: LinkConfig`. `use` may be called any number of times on one link, for any number of services, and each checks the table; a second `serve` of an id on one link throws IllegalArgumentException. The program must wait for the link to open before its first publish (`link.state.first { it is LinkState.Open }`); a publish before that is rejected with NotOpen. A call suspends when the link has no room instead of returning WouldBlock. The files, the members and complete device and host programs are in generator.md 12.5, 12.11 and 12.13; the programs run in runtime-kotlin link/tests/services.

## 6. Errors and what the user sees
### 6.1 Result codes and statuses
A result code (negative) comes back from a function: that call did not do its job. A status (0..16, google.rpc.Code)
ends a call or an acknowledged publish (delivered to on_result), or is sent in a REPLY.

| What happened | Function result | Status delivered later |
|---|---|---|
| Accepted | OK | 0 (REPLY status 0, or final ACK OK) |
| Bad argument, no slot or entry, session not OPEN, id not usable, payload too large | INVALID_ARGUMENT, WOULD_BLOCK, NOT_OPEN, UNKNOWN_ID, TOO_LARGE | none: nothing was queued |
| A driver's connect or use cannot finish (section 1.4) | INVALID_ARGUMENT, ABI_MISMATCH, BUFFER_TOO_SMALL, UNSUPPORTED, IO (-14), BAD_STATE (a closed memory end; C++ also a Storage in use). Kotlin throws InvalidArgument, LinkUnsupported or ConnectFailed | none: everything it opened is closed again |
| Peer answered UNKNOWN_ID, NO_HANDLER or UNSUPPORTED | OK | UNIMPLEMENTED (12) |
| Peer answered BUSY to the 9th send (the first send and 8 resends); TOO_LARGE or MALFORMED; NOT_OPEN; a reserved status 8..15 | OK | RESOURCE_EXHAUSTED (8); INVALID_ARGUMENT (3); FAILED_PRECONDITION (9); INTERNAL (13) |
| Deadline passed (Link sends CANCEL once the REQUEST has final ACK OK); session lost | OK | DEADLINE_EXCEEDED (4); UNAVAILABLE (14) |
| tpp_link_cancel | OK (also for a call already Cancelling); NOT_FOUND for a call that never existed, was completed by a reply, or was freed | CANCELLED (1), delivered to on_result inside tpp_link_cancel |
| Callee replies with its own status | OK | that status (17..255 arrives as UNKNOWN, 2); payload is present when the REPLY carried bytes, also with a non-zero status (optional error detail, spec.md section 7.1) |
| tpp_link_ping, tpp_link_close | OK | ping: 0 at its final ACK OK (another final status as above, spec.md section 7.5); UNAVAILABLE when the session is lost or closed |

A REPLY that arrives while the REQUEST is still in flight completes the call at once (on_result runs); the entry stays
as Replied (spec.md section 7.4), so tpp_link_cancel returns NOT_FOUND.
DEADLINE_EXCEEDED, CANCELLED and UNAVAILABLE mean the handler ran zero or one time; Link cannot say which (spec.md
section 7, Messages and calls). Retrying after UNAVAILABLE is the application's decision.

Handler results: on_message and on_request return OK, BUSY (final ACK BUSY: refused now, the peer sends it again),
NO_HANDLER, UNKNOWN_ID, UNSUPPORTED or INVALID_ARGUMENT (ACK MALFORMED). Any other value is a bug: the answer is
MALFORMED and handler_bad_result counts it. A NULL callback answers NO_HANDLER. (The typed subscribe of Kotlin answers
INVALID_ARGUMENT for a payload that no collector can decode: section 5.2.) A reply accepted before on_request returns
makes the result ignored (spec.md section 7.3, Delivery of each kind). A retired id is a local mark outside the core
(spec.md section 9, Payload, codec ids, names and schema): the handler, in generated dispatch code, returns UNKNOWN_ID
for one, and the sending code rejects it the same way (spec.md section 6.7, Backpressure). tpp_link_reply returns
TPP_LINK_E_NOT_FOUND ("no such call") for each of the three causes of spec.md section 7.4. A request can reach
on_request while this side is receive-ready and not yet OPEN; a tpp_link_reply made then returns TPP_LINK_E_NOT_OPEN,
the call stays served with its deadline running, and the application calls it again after TPP_LINK_EV_OPEN (spec.md
section 7.3). The handler can stop work on EV_CALL_EXPIRED or EV_CALL_CANCELLED.

### 6.2 Backpressure (WOULD_BLOCK)
An acknowledged send (acknowledged publish, call, reply, ping) returns WOULD_BLOCK when the channel already has an
acknowledged message in flight (spec.md sections 6.7 and 7.4; a call holds it until the final ACK of its request, not
until the reply). Any send returns it when no tx slot
is free, and call when the table of calls issued is full. Nothing is queued or lost. The application keeps the data and
retries after TPP_LINK_EV_CAN_SEND (arg is 0) or the next tick. A best-effort message also holds a tx slot until
the transport takes it, so a slow transport shows as WOULD_BLOCK, not as memory growth. Strict priority can starve a low
channel (spec.md section 5, Channels, sequence numbers and sending order); the would_block counter shows it. Kotlin
suspends instead. The core never keeps a refused reply: the generated service layers do (Link's queue in Kotlin; `Limits::parked` in C++, section 5.1; a slot of the service in C, section 2.2).

Best effort: a copy inside the staleness window of 16 is dropped (drop_stale_seq, spec.md section 5.2). A fragment above
the slot's next_offset is a gap (drop_gap) and later fragments find no slot (drop_no_slot, spec.md section 6.2).

### 6.3 Session lost, names differ, schemas differ
| Situation | C and C++ | Kotlin |
|---|---|---|
| Session lost (retries, CLOSE, peer restart, setup timeout, unit smaller than the packet size of a message that uses the old size (MTU), transport down) | EV_LOST with the reason; each open call, acknowledged publish and ping gets on_result UNAVAILABLE; slots and tables are cleared; the state is then HELLO with a new nonce while the transport is still up, or CLOSED after tpp_link_close (the CLOSE still to be taken) and on transport down; from state HELLO no EV_LOST (no session existed), and tpp_link_close raises none in any state (spec.md sections 8.5 and 8.7) | LinkState leaves Open for Connecting; waiting calls throw CallFailed(UNAVAILABLE) |
| Link version incompatible | EV_INCOMPATIBLE; state stays HELLO | LinkState.Incompatible |
| Names differ (if one table is only a prefix of the other, or one is empty, no event: agreed_names is the shorter count) | EV_NAMES_DIFFER; peer_info.agreed_names = 0; publish and call return UNKNOWN_ID; an incoming id is answered UNKNOWN_ID and no handler runs; control still works | LinkState.Open(namesAgreed = 0); calls throw UnknownId (a LinkException) |
| Schemas differ | EV_SCHEMAS_DIFFER; peer_info.schemas_equal = 0; Link continues and the application decides | LinkState.Open(schemasEqual = false) |
| No common codec, or established but not open (a SETUP was refused; the application decides, for example tpp_link_close with reason 2) | EV_NO_CODEC or EV_NOT_OPEN; publish with a payload returns NO_CODEC, or NOT_OPEN (an empty payload and a CANCEL are exempt); the session still opens when only a codec is missing | CodecMismatch; LinkState.Established |

Nonce on restart: transport_up takes the first nonce. For each later handshake on the same transport connection the
core asks config.nonce and applies the rule of spec.md section 8.1 to the value. In the core, a NULL nonce source counts as a source
that gives 0, so that rule yields the previous own nonce plus 1, skipping the values the rule forbids. Use the callback
where the platform has a random source, and where it has none, give nonce a counter that survives a restart, as the spec
requires. The factories of the drivers never leave the source NULL on the four boards: without config.nonce they hand
TPP_BOARD_NONCE, the nonce source of the board of the build (link/platforms/boards/<board>/board.h; on a computer the
operating system's generator), to tpp_link_conn_begin as the fallback (section 1.4 and, for each board, section 7.1). The
first nonce of a driver's link comes from the same source.

## 7. The transport interface
A transport is everything under Link: BLE GATT, a serial port, UDP, a test pair. Link never calls it; the application
(or pump) moves bytes between the two. A transport states six facts and offers four operations.

<p align="center">
  <img src="assets/api-transport.svg" alt="Link never calls the transport: a pump moves units from the transport into the core with receive, and from the core to the transport with poll_send and send." width="900">
</p>

| Item | Meaning |
|---|---|
| mtu | Largest unit in bytes, at the start; the limits are those of tpp_link_config.mtu (spec.md section 4.2), and tpp_link_init and tpp_link_set_mtu return INVALID_ARGUMENT outside them. A driver's connect or use refuses a config.mtu above the unit size that it states (UNSUPPORTED, section 1.4). When it changes (a larger ATT MTU agreed later) the transport calls tpp_link_set_mtu; what a larger or a smaller unit does is spec.md section 4.2. |
| boundaries | Units arrive whole or not at all. If false, Link adds the stream frame. |
| integrity | Corrupt units are not delivered. If false (or ordered is false), Link adds the CRC trailer. |
| ordered | Never delivers a unit after one sent later. |
| reliable | While connected, every unit arrives; a binding that sets it never loses a taken unit (see send). What the RELIABLE bit of HELLO is, and what a clear bit on either side turns on: spec.md sections 3.4 and 4.2. |
| connected | Has the events up and down; nothing is sent on the wire for it. |
| send(unit) | Hand over one unit: OK, WOULD_BLOCK (the stack refused it) or a negative error. A unit that poll_send returned is taken (spec.md section 1): the driver keeps a unit its stack refuses and sends it later, before it asks the core for another (spec.md section 4.1). |
| receive | Pass units (or stream chunks) to tpp_link_receive. |
| up | Connected (BLE: the central enabled notifications): call tpp_link_transport_up(nonce). |
| down | Disconnected: call tpp_link_transport_down. |

The spec counts six facts. The sixth, connected, is the pair of events up and down (spec.md section 4.2), not a flag.
The facts are promises: claiming integrity that the medium does not give lets a corrupt unit reach the decoder, so claim
less when unsure. Both ends of one binding are configured alike.

C devices use one small header outside the core, tpp/link_transport.h:

~~~c
typedef struct tpp_link_transport_ops {
    uint32_t struct_size, abi_version;
    void *user;
    int32_t (*send)(void *user, const uint8_t *unit, uint32_t len);               /* OK or WOULD_BLOCK: the driver keeps
                                                                                     a refused unit */
    int32_t (*receive)(void *user, uint8_t *buf, uint32_t cap, uint32_t *len);    /* *len = 0: nothing now */
    uint32_t mtu, flags;      /* the facts; flags are TPP_LINK_T_*. A driver's factory starts the link with them; for a
                                 transport of your own they go into cfg.transport_flags and mtu into cfg.mtu */
} tpp_link_transport_ops;
~~~

C++: concept Transport { facts(); send(span) -> Status; receive(span) -> Result<size_t>; }, with up, down and a changed
mtu as the methods up, down and mtu_changed(mtu, now) of Link (pump calls up and down when the transport has
connected()). Kotlin: interface Transport with val facts, suspend fun send(unit: ByteArray), val events:
Flow<TransportEvent> and close(). A Kotlin Transport gives Link ONE ordered stream of events, because separate flows
(connected, mtu, incoming) cannot keep their order on a real dispatcher: Up(unitSize), UnitSize(size), Received(bytes)
and Down(reason). A unit is delivered only between an Up and the next Down; the unit size of an Up or UnitSize holds for
every unit sent after it. send(unit) suspends until the transport took the unit; it returns normally when the connection
ended meanwhile (the Down event tells Link); it throws only for a fault of the transport object itself. The stream ends
only at close().

Adding a transport:

1. Decide the six facts from the medium's own documentation. When unsure, claim less.
2. Write send, receive, up, down and, where the unit size can change, the mtu report: about a screen of code; keep a
   unit the stack refuses. The core and the spec do not change.
3. Add it as link/drivers/<name>/ of the runtime repository, its own build target, with Connect and Use as section 1.4
   says (C: connect.h; C++: <name>.hpp; Kotlin: an object with connect and use). Build them from the parts for drivers
   (C: tpp_link_conn_begin, _bind, _finish, _fail and tpp_link_<name>_attach; C++: that attach function and
   detail::Make of link/drivers/conn/make.hpp; Kotlin: startLink and Ownership). The conn layer knows no host: a driver
   hands TPP_BOARD_NONCE of the board of the build to tpp_link_conn_begin as the fallback, so that the layer builds for a
   device. Nothing is linked unless the application picks it.
4. Add a binding row to spec.md section 4, Transports (facts, framing, mtu rule, service ids or topic layout).
5. Run the conformance vectors over it with the memory pair and the bad link (they take the facts as settings),
   then add the binding's own test.

BLE central: behaviour (BleLinkTransport over the GattClient of dev.tpp.android.bluetooth.gatt)
- A notification that arrives between the CCCD write and its completion is held and delivered after the transport is up.
- Transport down also at a CCCD write that disables notifications and at a service change.
- Unit size: min(ATT_MTU - 3, GattConfig.maxUnit), at least 20. The cap maxUnit (20..514, default 244) is "what the
  stack allows"; spec.md section 4.6 lets a transport report a smaller size than ATT_MTU - 3, never below 20.
  - Every connection starts at 20, whatever the one before it had. The transport then asks for the ATT MTU maxUnit + 3
    (the MTU step, between the discovery and the CCCD write); a refused or unanswered request is not a failure, and the
    size stays.
  - An ATT MTU reported with success at any time from the discovery step until the connection ends sets the size again,
    for a growth and for a shrink alike. Before the transport is up the size is held for the Up, which carries the size
    at that moment. Once the transport is up each change is the event UnitSize(size) in the one stream, emitted before
    the transport writes a unit of that size.
  - Link calls setMtu for each (section 5.2, Link: behaviour): a growth is used by messages started afterwards; a shrink
    below the packet size kept for a message that uses the old size loses the session with the cause MTU, and the next
    session uses the new size. A new connection is never a shrink inside a session, because Link gives the size of its
    Up to a CLOSED core.
  - A unit that is longer than the unit size when it is handed to the stack (one made for the old size, after a shrink)
    is not written: the connection is dropped (failure UnitTooLarge, a Down), and the next connection starts at 20.

BLE central: the stacks and the completion report of a write (spec.md section 4.6). Status on 2026-12-28, in the words of the legend of section 7.1 where one is claimed:

| Central stack | Completion report of a write without response | RELIABLE | Runtime and state |
|---|---|---|---|
| Android (android.bluetooth.BluetoothGatt) | onCharacteristicWrite, one write open at a time; it is "taken" (the Writer of the gatt package) | set | Kotlin, android/bluetooth: built, with tests over a fake stack (not run again for this section; no word of the legend is claimed for it here) |
| iOS (CoreBluetooth) | none; the stack says only when it can accept the next write (canSendWriteWithoutResponse, peripheralIsReady(toSendWriteWithoutResponse:)), which is flow control of the phone's own queue | clear until a test on real devices (a phone and a board) shows no loss; a caller that requires RELIABLE gets UNSUPPORTED until then | Swift (runtime-swift, link/docs/design-bluetooth.md and design-bluetooth-ios.md): not built (designed 2026-12-28). The statements about CoreBluetooth are from the SDK headers as read for the Swift design, not run on a phone |

On iOS the session therefore runs with progress ACKs and the fragment window (spec.md section 4.2), because the HELLO of the central has RELIABLE = 0; the peripheral (C) keeps RELIABLE set.

UDP (UdpTransport, spec.md section 4.5)
- The unit size is the whole datagram, trailer included: 24..1400 (spec.md section 4.5; the UDP row is the binding's own
  limit, inside the general limit of spec.md section 4.2). UdpTransport throws IllegalArgumentException for another
  value; Udp.connect and Udp.use check first and throw LinkUnsupported.
- A datagram that is longer than the unit size is handed up whole as Received: the unit size bounds what is sent, not
  what is received. The core drops it as OVERSIZE only when it is longer than its own max_packet (plus 4 with the CRC
  trailer).
- Only datagrams from the configured peer address are delivered; others are ignored.
- A datagram send that fails (no buffer space, unreachable network) is a lost datagram, like any other (see "Loss of a
  unit" in section 5.2): the transport is not down, and send throws only after close().
- There is no connection: Up is the first event, at once after the bind, and Down comes only with close(), after which
  the stream ends. A silent peer is a session lost by retries (spec.md section 8.7), never a Down.

UDP, serial, memory and Bluetooth in C and C++ (link/drivers/udp, serial, memory, bluetooth)
- UDP: a non-blocking IPv4 datagram socket (the sockets port of the board, section 7.1), connected to one peer, so that
  the system drops datagrams from other addresses. Facts: BOUNDARIES. The unit size is 24..1400 and 1400 unless told, as
  in spec.md section 4.5; outside it is UNSUPPORTED (a config.mtu below 24 is INVALID_ARGUMENT: the CRC trailer needs
  room). connect binds 0.0.0.0 unless bind_ip says otherwise.
- Serial: a UART of the UART port of the board (section 7.1): a tty on a computer, raw and non-blocking. Facts: ORDERED.
  The unit size is 20..65535 and 128 unless told. Link frames the stream (spec.md section 4.4).
- Memory: one end of a wire (tpp_host_pair, memory::Wire). The wire states the facts and the unit size that it was made
  with, and loses nothing.
- Bluetooth: the peripheral role over the Bluetooth stack of the board, with Connect and Use (section 7.1). Facts: BOUNDARIES,
  INTEGRITY, ORDERED and RELIABLE.

### 7.1 Platforms
The same application source (udp::Connect, serial::Connect, bluetooth::Connect and Use, and their C twins) builds for a
computer and for a device; the build chooses the board, never the application. This section says what is built. Nothing
of it has run on a device. The last table says how far each part got, in four words: "tests ran" (a test of the
repository ran and passed), "compiles only" (compiled and linked; nothing has run on hardware), "not built" and "not
supported" (the code answers UNSUPPORTED). Paths are relative to the root of runtime-cpp; os/, stacks/, boards/ and
zephyr/ are under link/platforms/. No workflow of .github/workflows builds a board or runs QEMU.

Each layer knows only the one below: core (link/src, no OS call) <- conn (link/drivers/conn) <- drivers
(link/drivers/<transport>: the portable logic, Connect and Use) <- platform (link/platforms), in three independent parts, so
that a new board is mostly files:
1. OS port (os/): a clock and a signal. posix, freertos, zephyr.
2. Stack ports (stacks/): sockets (posix, lwip), Bluetooth (nimble, btstack, zephyr), uart (termios, esp-idf, pico, zephyr).
3. Board (boards/): pins, the nonce source and the build files, nothing else. host, esp32s3, pico2w, nrf52840dk.

The boards, one per RTOS family and CPU: host, a computer (posix); A esp32s3, an ESP32-S3 (ESP-IDF 6.1.0 with its FreeRTOS,
Xtensa; NimBLE, lwIP, UART); B pico2w, a Raspberry Pi Pico 2 W (RP2350, Pico SDK 2.3.1 with FreeRTOS-Kernel V11.3.3; lwIP,
UART, BTstack); C nrf52840dk, a Nordic nRF52840 DK (Zephyr 4.5.1; its Bluetooth host, UART; no UDP).

OS port, link/platforms/os/os.h. One source per OS, chosen by the build; there is no table of function pointers.
~~~c
#define TPP_OS_SIGNAL_BYTES 64u                  /* caller storage; each port static-asserts that its state fits */
typedef union tpp_os_signal { uint64_t align_; void *align_ptr_; uint8_t bytes[TPP_OS_SIGNAL_BYTES]; } tpp_os_signal;
uint64_t tpp_os_now_ms(void);                    /* any task or interrupt, never blocks; monotonic, from an unspecified start; through sleep: see below */
int32_t  tpp_os_signal_init(tpp_os_signal *s);   /* OK or IO (nothing is left open); one task, before any other call on s */
void     tpp_os_signal_deinit(tpp_os_signal *s); /* harmless on a NULL, a zeroed signal and twice; the signal is then zeroed */
int32_t  tpp_os_signal_wait(tpp_os_signal *s, uint64_t until_ms);  /* 1 woken, 0 the time came; BAD_STATE, INVALID_ARGUMENT */
void     tpp_os_signal_wake(tpp_os_signal *s);          /* any task; harmless on a NULL or an uninitialised signal */
void     tpp_os_signal_wake_from_isr(tpp_os_signal *s); /* an interrupt only; where the OS has no such call it is wake */
~~~
- wait blocks the calling task, the signal's one waiter, until woken or tpp_os_now_ms() >= until_ms (UINT64_MAX: for ever; a
  time already past: 0 at once). It returns BAD_STATE in an interrupt or on a signal that was never initialised, and
  INVALID_ARGUMENT for a NULL. A wake that finds nobody waiting is kept, so the next wait returns 1 at once; wakes coalesce;
  1 may be spurious, so the caller re-checks. What was written before a wake is visible after the wait it ends.
- posix (os/posix/os.c): CLOCK_MONOTONIC and a self-pipe. os/posix/posix.h adds int tpp_os_posix_signal_fd(const tpp_os_signal
  *s), the descriptor to poll with a loop's own (-1 for a NULL, a zeroed or a deinitialised signal). The code avoids what QNX
  lacks, and QNX is not built.
- freertos (os/freertos/os.c): the state of a signal is one pointer, the task that called init, and its task
  notification (index TPP_OS_NOTIFY_INDEX, 0 unless the build says otherwise) is the wake; only that task can wait
  (BAD_STATE for another), and init answers IO in an interrupt or before the scheduler runs. The clock is
  esp_timer_get_time() / 1000 on ESP-IDF, time_us_64() / 1000 on the Pico, and elsewhere the tick count widened to 64 bits by
  one atomic word (os/freertos/ticks.h; static in os.c, the only state outside caller storage; it needs a call once per 2^31
  ticks, which every wait makes). A long wait is cut into blocks of 2^30 ticks. What the flavours do differently (the include
  paths, the test for "in an interrupt", the yield at the end of one, the clock) is in one header, os/freertos/flavour.h: the
  build defines TPP_OS_FREERTOS_IDF for ESP-IDF, TPP_OS_FREERTOS_PICO for the Pico SDK (boards/pico2w/tpp_link.cmake does)
  and nothing for plain FreeRTOS, which needs FreeRTOSConfig.h and the port's directory on the include path.
  os/freertos/idf.cmake is the fragment that does it for ESP-IDF.
- zephyr (os/zephyr/os.c): k_uptime_get and a k_sem with a limit of one in the caller's storage, with a mark word so that a
  zeroed signal is told from a made one. A long wait is cut into blocks of 2^30 ticks.
- A link belongs to the task that makes the signal: on FreeRTOS the signal of the Bluetooth binding, and the wait of the Pico
  UART, are the notification of the task that called Connect or Use. Make the link and run its loop in one task.

#### The clock through sleep (built 2026-12-27; what is measured is said per line)
Every timer of Link and every alarm of an application counts in tpp_os_now_ms, so the clock has a contract:

| The clock must | Because |
|---|---|
| never go back, and count milliseconds from one start | the core takes a smaller time as the last one (spec.md section 1), so a step back stops every timer for its size |
| count through every sleep that keeps RAM: FreeRTOS tickless idle, ESP-IDF light sleep, the sleep of a tickless Zephyr kernel | a clock that stops asleep makes every deadline and every retry late by the sleep, and the peer's clock did not stop |
| not fall behind when interrupts are masked (a flash erase or write on the Pico) | the lateness would add up at every write |
| be readable in any task and in an interrupt, and never block | as before |
| not count a sleep that loses RAM | deep sleep starts the clock again, and that is a restart: a new session, a new nonce, nothing carried over (spec.md section 7.6, item 5). An application that needs wall time across it keeps its own offset |

What each flavour reads, and what shows that it counts through a sleep. "Proven by TEST" names a test that ran and passed; "expected, not measured" says what would measure it.

| Flavour | tpp_os_now_ms reads | Through sleep |
|---|---|---|
| posix | clock_gettime(CLOCK_MONOTONIC) | Expected, not measured, and not a case of this section: clock_gettime(3) on macOS says that CLOCK_MONOTONIC "will continue to increment while the system is asleep"; for Linux the manual page was not read here. A suspend of a computer would be measured by a program that prints the clock and the wall clock around a suspend of 10 s |
| zephyr | k_uptime_get | Expected, not measured: the kernel option TICKLESS_KERNEL stops the periodic clock interrupt (kernel/Kconfig of the Zephyr tree on disk); whether the QEMU test runs tickless, and whether the uptime counts through a power-management sleep, was not verified. An nRF52840 DK in System ON idle, with its clock read before and after against an external timer, would measure it |
| freertos, plain (QEMU, any port) | the tick count widened to 64 bits (os/freertos/ticks.h, tpp_os_ticks_widen) | The widening: proven by TEST (//link/platforms/os/freertos:ticks_test, over a fake tick source: exact across the wrap of the 32 bits and both half turns, with calls 2^31 - 1 ticks apart, and with a caller that is overtaken by another; it fails when the widening is wrong). Through tickless idle: expected, not measured: it is exact only as far as the port's count after a suppressed sleep is. The RP2040 port on disk (V11.3.3, portable/ThirdParty/GCC/RP2040/port.c) calls its correction for SysTick counts missed while the timer is stopped an estimate (its comment on portMISSED_COUNTS_FACTOR). A QEMU run is written, not run: os/freertos/qemu/run.sh has a second configuration (configUSE_TICKLESS_IDLE 1, two more runs) and test_tickless.c, which compares the clock over five waits of 200 ms and an interrupt that ends a wait with a free-running counter of the board (timer 1, 25 MHz), and counts the sleeps with the tick stopped and the clock interrupts that the kernel took. It runs in the group "qemu freertos" of .scratch/verify-boards.sh |
| freertos on ESP-IDF | esp_timer_get_time() / 1000 (flavour.h) | Expected, not measured, on the files: it is not the tick count, so tickless idle does not change it. In ESP-IDF 6.1.0 esp_timer_private.h says the light-sleep code sets esp_timer from the RTC, and sleep_modes.c does it after the sleep (esp_timer_private_set with the RTC difference). esp_timer.h defines the value as the time since the initialisation of esp_timer and says nothing of sleep. FREERTOS_USE_TICKLESS_IDLE (automatic light sleep) needs PM_ENABLE and is off by default. An ESP32-S3 with PM_ENABLE and automatic light sleep, the clock read before and after a sleep of 10 s against a pin edge seen by a logic analyser, would measure it. This flavour compiles only |
| freertos on the Pico (pico2w) | time_us_64() / 1000 (TPP_OS_FREERTOS_PICO in flavour.h, set for os.c by boards/pico2w/tpp_link.cmake) | Expected, not measured. hardware/timer.h of Pico SDK 2.3.1 says time_us_64 returns "the full 64 bits of the hardware timer" and that it "monotonically increases from power up" and "never wraps"; timer.c reads TIMERAWH and TIMERAWL and uses no interrupt. No text of the SDK on disk says what the timer does during a flash erase or write (flash.h says only that the functions are unsafe with interrupt handlers in flash, so one must "disable interrupts before calling in this case"): that it keeps counting is expected, not measured. A Pico 2 W that erases and programs a sector between two reads of tpp_os_now_ms and of time_us_64, once with the old flavour and once with this one, would measure it. The flavour compiles to a syntax check only (the SDK's header is stubbed); the board build is the lead's |

Why the Pico's tick falls behind, and what the hardware clock fixes. xPortSysTickHandler adds one tick for each SysTick exception it
takes (port.c). The firmware design says an erase or write takes up to about 0.5 s with interrupts masked (an estimate of that design,
not in a file here). What is not verified from the files: that a SysTick exception that came while masked is then taken once and not many
times (the Arm architecture text is not on disk). If so, each write loses about as many ticks as it lasted, for good. What the hardware
clock does not fix: a task whose delay ends during the stall still runs late by the stall, because the kernel wakes tasks on its tick. The
lateness is then one stall and no longer adds up.

What Link's timers do when the clock jumps forward by J after a sleep (read in link/src/tpp/link/core: timers.c, chan_tx_ack.c, hello_rx.c,
layout.h; tested in link/tests/session: forward_jump_test.cc and forward_jump_calls_test.cc). A sleep is one step of the clock; the core cannot tell it
from a long time with no call. It needs no rule beyond spec.md section 1 (an entry point first runs every timer that is due, in order of deadline) and
sections 6.4, 6.5, 7.4 and 8.7: at the next entry point every timer whose deadline has passed runs, once, and a timer that re-arms does so from the
time of the next packet or event, not from its old deadline, so no burst. Each owner of timers runs all its due timers in one pass (timers.c keeps a
guard of 256 passes for one entry point that no count of timers reaches: there are at most five owners). The cases were run with both sides asleep
together and with one side asleep while the other kept its own clock (the wire is cut, the awake side's timers run, what it sends is lost; with a
radio that keeps what it sends, the sleeper takes those units first when it wakes), for J of 100 ms, 5 s, 60 s and 1 h, and for both together up to
2^31 - 1 ms, 2^31 ms, 2^32 ms, 2^32 ms + 5 s and 2^40 ms:

| State at the sleep | After the jump (all tested; "peer" is the side that was awake) | Acceptable |
|---|---|---|
| Idle, session OPEN | nothing runs, no event, no loss; a PING afterwards completes OK, for every J. There is no keep-alive in v1 (spec.md 6.5) | yes |
| An acknowledged message in flight (its packet lost), sender asleep | under 2000 ms nothing; from 2000 ms exactly one retransmission (the packets of the message once, one retry used, the timeout doubled), whatever J; the message is delivered once and completes OK | yes: a jump uses one retry of a message, not the budget |
| A message of the peer in flight, both asleep | as above: one retry, delivered once, OK | yes |
| The same, only the sleeper's clock jumped, peer awake | the peer's own timers run: retransmissions at 2000 ms and 6000 ms and the loss of the session at 14000 ms (RETRIES, 6.4); for J of 14000 ms or more the peer completes the message with UNAVAILABLE and starts again with HELLO, the sleeper is OPEN until it takes that HELLO (PEER_RESTART) and a new session opens; nothing is carried over (spec.md 7.6 item 6). With a radio that kept the peer's packets the sleeper delivers the message once, though the peer was told UNAVAILABLE | yes: the peer's clock did not stop, and 14000 ms is its budget |
| A call waiting for its reply (deadline 10 s) | under 10 s: pending, the time left is the deadline minus J, a reply completes it; from 10 s: DEADLINE_EXCEEDED at the caller and CALL_EXPIRED at the callee, each once, at the first entry point; a reply after that is refused (NOT_FOUND); the session stays open. Three calls on three channels all end at the first entry point | yes: the time passed, and the peer counted it |
| A stream with its credit used (window 2, deadline 33 minutes) | the credit is a counter, not a timer: under the deadline nothing changes, no retransmission, the consume of the receiver sends the grant and the sender goes on; from the deadline the call ends as above and consume and send answer NOT_FOUND | yes |
| A HELLO that waits for the peer | one repeat at the first entry point (from 500 ms), not one for each that was missed; the state stays HELLO; the handshake completes when the peer comes up | yes |
| A message half received (3000 ms per slot, 6.2) | from 3000 ms the slot is freed silently; the sender's one retry sends the message again from its start and it is delivered once | yes |
| The handshake half done (setup_timeout, 10000 ms) | from 10000 ms the session is lost with SETUP_TIMEOUT at the first entry point and the next handshake opens one; under that, one retry | yes: the handshake did not finish |
| J of 2^31 ms (about 24.8 days) or more | every running timer counts as due and the stored times are moved to 2^31 ms before now (layout.h, tpp_link_time_set); the results are those of 1 h in every row above, at 2^31 - 1, 2^31, 2^32, 2^32 + 5 s and 2^40 ms | yes: defined |

No rule of spec.md was added or changed for this: every row follows from the rules it already has (section 1, 6.4, 6.5, 7.4, 8.7), and the tests assert them.

A step back is the other case: the time is clamped to the last one, so nothing runs again and every timer is late by the size of the step.
Tests that exist: a smaller time taken as the last one (tests/session/time_back_test.cc).

Tests that show the clock:

| Test | Where | Shows | State |
|---|---|---|---|
| The widening of the tick count over a fake tick source | link/platforms/os/freertos/ticks_test.cc (bazelisk test //link/platforms/os/freertos:ticks_test) | exact across the wrap of 32 bits, calls 2^31 - 1 ticks apart, an overtaken caller, the milliseconds at 100, 1000 and 32768 Hz | tests ran |
| A host test that jumps the clock | link/tests/session: forward_jump_test.cc, forward_jump_calls_test.cc (a link pair over the memory wire, time given by the test) | the table above, one line printed for each case (--test_output=all) | tests ran |
| QEMU FreeRTOS with configUSE_TICKLESS_IDLE 1 (a second configuration beside the first) | link/platforms/os/freertos/qemu: run.sh, test_tickless.c | the idle task sleeps through waits of 200 ms; the clock agrees with a free-running counter of the board within 2 ms, an interrupt that ends a wait is seen at its time, and the kernel took far fewer clock interrupts than milliseconds | written, not run |
| A board test on the Pico | none can run here | an erase and write of a flash page: tpp_os_now_ms before and after against time_us_64, with the old flavour and the new one | needs a board |

Hand-over from another task or an interrupt is not an OS function: it is a bounded multi-producer single-consumer queue in
caller memory (link/drivers/shared/handover.h; C11 atomics, or a critical section of the platform on a CPU without them) and a wake.
~~~c
typedef union tpp_link_handover { uint64_t align_; void *align_ptr_; uint8_t bytes[32]; } tpp_link_handover;   /* caller storage; zeroed: not made */
uint32_t tpp_link_handover_memory_size(uint32_t slots, uint32_t record_bytes);   /* 0 for bad arguments; slots: a power of two, 2..1024; record_bytes 1..65535 */
int32_t  tpp_link_handover_init(tpp_link_handover *q, void *memory, uint32_t memory_len, uint32_t slots, uint32_t record_bytes);   /* memory aligned to 8 */
int32_t  tpp_link_handover_put(tpp_link_handover *q, const void *record, uint32_t len);   /* OK; WOULD_BLOCK when full */
int32_t  tpp_link_handover_put2(tpp_link_handover *q, const void *head, uint32_t head_len, const void *body, uint32_t body_len);   /* one record in two parts; as put */
int32_t  tpp_link_handover_get(tpp_link_handover *q, void *record, uint32_t cap, uint32_t *len);  /* OK; *len = 0 when empty */
~~~
put is for any task and any interrupt, several at once, and never blocks or waits for another producer; get is for one task.
put2 takes a record that the caller holds in two parts, a head of at least 1 byte and then a body of 0 or more (NULL with a length of 0
is allowed), and copies them one after the other into the slot, so that no buffer for the whole record is on the caller's stack;
the two lengths together are at most record_bytes, the results are those of put (INVALID_ARGUMENT also for a body that is NULL
with a length), and put is put2 with no body. A full queue answers
WOULD_BLOCK and loses or overwrites nothing; a record that is too long is INVALID_ARGUMENT; a queue never made is BAD_STATE;
get answers BUFFER_TOO_SMALL (the record stays queued, *len is its length) when cap is too small, and records of one producer
arrive in the order that producer put them. A slot that a preempted producer has claimed and not yet published reads as
empty, so every producer wakes the consumer after its put.

The queue has two implementations behind this one interface, chosen at compile time from __GCC_ATOMIC_INT_LOCK_FREE
(link/drivers/shared/critical.h). With lock-free 32-bit compare-and-swap (Cortex-M3 and up, M23, RISC-V with the A extension,
Xtensa LX7, posix) it is lock-free C11 atomics. Without it (Cortex-M0 and M0+, RISC-V without A, so rv32imc) the same algorithm
guards its few shared words with a critical section that the platform supplies, in two functions: uint32_t
tpp_link_critical_enter(void), which returns the state to restore (the old interrupt mask or key), and void
tpp_link_critical_leave(uint32_t saved). They work in a task and in an interrupt handler, never block, and may nest. The queue holds
the section for one word at a time and never while it copies a record; it calls no __atomic function, so nothing comes from
libatomic, and it allocates nothing. The flags of the Bluetooth sink (tpp_bt_post) use the same operations. The build can force
the variant: -DTPP_LINK_HANDOVER_LOCK=1 (0 forces the other), and in Bazel --//link/drivers/shared:lock=true on a computer.

link/platforms/README.md says for each platform folder what supplies the hook: the interrupt mask of the core on Arm M-profile
and RISC-V bare metal (link/platforms/os/critical, Bazel target //link/platforms:critical), the critical section of FreeRTOS (the
FromISR pair; ESP-IDF's portENTER_CRITICAL_SAFE on one spinlock), irq_lock or a spinlock on Zephyr, a spinlock of the Pico SDK
(written, not compiled), and on a computer the double of link/drivers/shared/critical_host.c, a mutex that also counts and checks
every enter and leave. The tests of the queue and of the Bluetooth binding run on both variants on a computer; the lock one also
checks that every enter has its leave and that none nests. The queue and the Bluetooth binding build for every config of
CROSS_CONFIGS in link/checks.conf (cortex_m4, cortex_m4f, cortex_m0plus, cortex_m33, rv32imc, rv32imac); no target is marked
incompatible for a CPU any more, only //link/platforms:critical on a computer. The stack ports (NimBLE, BTstack, Zephyr), the Pico
UART and the tick widening of the FreeRTOS OS port still use the compiler's atomics for their own state, so they are for CPUs that
have them (the CPUs of the three boards do).

Board, link/platforms/boards/<board>/board.h, found as "board.h" through the include path that the board's build files set.
The part that every board has:
~~~c
#define TPP_BOARD_NONCE tpp_board_nonce   /* or NULL: no real source; the conn's first step then refuses (INVALID_ARGUMENT) */
uint32_t tpp_board_nonce(void *user);     /* never 0, any task; 0 = no value now (the step answers IO and asks again) */
typedef struct tpp_board_uart { int32_t index, tx, rx; uint32_t baud; } tpp_board_uart;   /* a pin of -1 is not used */
extern const tpp_board_uart tpp_board_uarts[]; extern const uint32_t tpp_board_uart_count; /* 0 on host: a path names a tty */
~~~
index is the number of the UART in its SDK (UART_NUM_n of ESP-IDF, uart0 and uart1 of the Pico SDK, N of the node label
uartN of the devicetree). The array has one unused entry after the real ones. The table: host none; esp32s3 UART1
(GPIO17 transmit, 18 receive, 115200) and, by Kconfig, UART0 and UART2; pico2w uart1 (GP4, GP5, 115200) and, by a macro,
uart0; nrf52840dk the enabled uartN nodes of the devicetree (uart0, the console, and uart1 once the application's
overlay enables it), pins -1, the baud rate of the node. esp32s3 and pico2w have a board_config.h of settings: the
CONFIG_TPP_LINK_* symbols of boards/esp32s3/tpp_link/Kconfig (PlatformIO does not read Kconfig: the build defines
TPP_LINK_NO_KCONFIG and the header gives each symbol its default) and the macros TPP_PICO2W_UART0 and TPP_PICO2W_UART1,
with their pins and baud rates. The drivers hand TPP_BOARD_NONCE to tpp_link_conn_begin as the fallback of the nonce
source (spec.md 8.1); the C++ factories do it through detail::BoardNonce of link/drivers/shared/board_nonce.hpp, null
for a board whose source is NULL. esp32s3 adds two calls:
~~~c
void tpp_board_entropy_enable(void);    /* the SAR ADC source of esp_random, for a program with no radio; once, one task, not while a radio is on */
void tpp_board_entropy_disable(void);   /* stops it, as ESP-IDF requires before the radio or the ADC is used */
~~~
Entropy. Every board gives four bytes of its generator, never 0, and tries up to eight times before it answers 0 (no value
now: the first step answers IO and asks again; with the events hook the UP is kept and asked again after 100 ms). host: the
operating system's generator, read from /dev/urandom (getentropy is not used: QNX lacks it); it answers 0 when that cannot be
opened or read. esp32s3: esp_random, which is true random only while Wi-Fi or Bluetooth is enabled or an entropy source that
the application started is on, and ESP-IDF has no call that says so; the board therefore refuses unless it sees a source:
an enabled Bluetooth controller (Kconfig TPP_LINK_ENTROPY_BT, on where Bluetooth is built), a Wi-Fi mode that is set
(TPP_LINK_ENTROPY_WIFI, off by default: a set mode is not a started radio), a call of tpp_board_entropy_enable, or the
application's promise (TPP_LINK_ENTROPY_ASSERTED, which checks nothing); with CONFIG_ESP_BRINGUP_BYPASS_RANDOM_SETTING it
always refuses. pico2w: get_rand_32 of pico_rand, which mixes the RP2350 TRNG with the timer; it refuses only after eight
zeros. nrf52840dk: Zephyr's entropy device (the node chosen as zephyr,entropy), through entropy_get_entropy, or
entropy_get_entropy_isr in an interrupt; it refuses when the device is not ready, gives fewer bytes than asked or fails. No
board makes a value up: a program that has no source gives config.nonce a counter that survives a restart (spec.md 8.1).

Stack ports. Sockets: UDP over BSD-style sockets is one driver source (link/drivers/udp/udp.c). The build names its sockets
port by defining TPP_SOCKETS_H as the quoted path of stacks/sockets/posix.h (a computer) or stacks/sockets/lwip.h (ESP-IDF and
the Pico SDK). The two headers differ only in the names they give the calls and the errno constants: tpp_sock_socket, _bind,
_connect, _send, _recv, _recvmsg, _fcntl, _close, _getsockname, _getpeername, _getsockopt, _inet_pton, _htons, _ntohs,
_errno and _poll, and the TPP_SOCK_ names of the fcntl commands, O_NONBLOCK and the errors (EAGAIN, EWOULDBLOCK, ENOBUFS,
ENOMEM, EINTR, ECONNREFUSED, EHOSTUNREACH, ENETUNREACH). No flavour is asked to flag a cut datagram: receive reads the
datagram into the receive buffer (at most 1400 bytes) and into one spare byte as two entries of one recvmsg, and drops and
counts a datagram that reaches the spare byte. Serial: the driver (link/drivers/serial) uses nothing of the system but the
UART port, link/platforms/stacks/uart/uart.h:
~~~c
#define TPP_UART_BYTES 32u
typedef union tpp_uart { uint64_t align_; void *align_ptr_; uint8_t bytes[TPP_UART_BYTES]; } tpp_uart;   /* zeroed: closed */
int32_t tpp_uart_open(tpp_uart *u, const char *name);  /* a tty path (termios) or "uart<N>" of tpp_board_uarts; raw 8N1, non-blocking */
int32_t tpp_uart_adopt(tpp_uart *u, int handle);       /* use: a descriptor (termios) or the number of a UART (index of its row) */
int32_t tpp_uart_read(tpp_uart *u, uint8_t *buf, uint32_t cap, uint32_t *len);            /* never blocks; *len = 0: nothing */
int32_t tpp_uart_write(tpp_uart *u, const uint8_t *data, uint32_t len, uint32_t *taken);  /* never blocks; *taken < len: line full */
int32_t tpp_uart_wait(tpp_uart *u, uint64_t until_ms); /* until bytes may be readable, or the time; OK, also when early */
void    tpp_uart_close(tpp_uart *u);                   /* only what open opened */
int     tpp_uart_handle(const tpp_uart *u);            /* the descriptor or the number in use; -1 when closed */
int     tpp_uart_error(const tpp_uart *u);             /* errno or the SDK's code of the last IO result; survives close */
~~~
open answers INVALID_ARGUMENT for a NULL or a name that is none, and IO when the system refuses (nothing stays open); adopt
answers INVALID_ARGUMENT for a UART that is not of the port or not set up by the application (not non-blocking on a computer;
no driver installed on ESP-IDF; not enabled on the Pico). stacks/uart/termios/termios.h adds tpp_uart_termios_open_pty, a
pseudo-terminal for tests whose slave path another program opens as a serial line. The ports: termios (a computer),
esp-idf (the UART driver, its event queue as the wake of an owned UART; an adopted one is looked at every
CONFIG_TPP_LINK_UART_POLL_MS), pico (the SDK's UART with a receive ring and a transmit ring that its interrupt fills and
empties; one claim per UART), zephyr (the interrupt-driven UART API with static rings, sized by Kconfig). A driver whose
stack port a board lacks still builds there: its Connect and Use return UNSUPPORTED (boards/nrf52840dk/udp_stub.c for UDP,
drivers/bluetooth/stub.c for Bluetooth).

The conn hooks (link/drivers/conn/conn.h): optional, portable, no OS, still built for Cortex-M4 and RISC-V.
~~~c
#define TPP_LINK_CONN_UP 1         /* the transport is up; unit = the unit size now */
#define TPP_LINK_CONN_DOWN 2       /* it is down; unit is not used */
#define TPP_LINK_CONN_UNIT 3       /* the unit size changed; unit = the new one */
typedef struct tpp_link_conn_event { uint32_t kind, unit; } tpp_link_conn_event;
typedef struct tpp_link_conn_hooks {   /* static const in the driver; either function may be NULL; state is the slot, as for close */
    uint32_t struct_size, abi_version;   /* sizeof and TPP_LINK_ABI_VERSION */
    int32_t (*events)(void *state, tpp_link_conn_event *event);  /* 1: *event filled; 0: none now; <0: error; application task only */
    int32_t (*wait)(void *state, uint64_t until_ms);             /* sleep until bytes may be there or the time; OK, also when early */
    int32_t (*wake)(void *state);                                /* ends a wait from outside, any task or interrupt (ABI 1.3; section 7.2) */
} tpp_link_conn_hooks;
void    tpp_link_conn_hook(tpp_link_conn *conn, const tpp_link_conn_hooks *hooks);  /* in the attach, after bind; NULL or a table too small: none */
int32_t tpp_link_conn_wait(tpp_link_conn *conn, uint64_t until_ms);  /* UNSUPPORTED, nothing slept, without a wait hook; C++: Connection::wait */
~~~
tpp_link_conn_wait answers INVALID_ARGUMENT for an empty conn. The hooks: UDP and serial have a wait and no events; Bluetooth
has both; memory has a wait and a wake only when the application gives a wake_signal (section 7.2; built, tested on the host), and without one its wait is UNSUPPORTED and its loop is the caller's.
- Without events a driver is up at the first step, as before. With it the first step starts no handshake. UP: the nonce
  as before (no source: INVALID_ARGUMENT; 0: IO, the event stays for the next step and *next_ms is now_ms + 100), then
  tpp_link_set_mtu(unit), then tpp_link_transport_up. DOWN: tpp_link_transport_down. UNIT: tpp_link_set_mtu. Then the
  pump (receive, tick, send), then events again; a further event starts another round, at most 16 per step (then next_ms
  = now_ms). An event of another kind is an error that the step returns when it ends.
- **A pump is the last call of a step** (rule of 2026-12-28; it replaces the sentence "order by construction" of this
  place). After an events call that gave no event the step runs one more pump, and only then returns: an events hook may
  read its port (the MQTT hook reads the socket and puts the PUBLISH that arrived into its hand-over ring; Bluetooth reads
  its record queue), and only the pump hands that unit to the link and sends its PUBACK or ACK. A step that ended on an
  events call left the unit waiting for the next timer: over MQTT every call whose request arrived 25 us behind the
  previous ACK waited for the sender's resend, 400 ms (link#22). A driver that keeps events and units in one queue and
  stops events at a unit and receive at an event keeps their order; nothing else makes it "by construction".
- **A wait must not sleep on a unit in hand.** A driver whose wait can sleep (the MQTT port's, a socket's) must not sleep
  while a unit waits in its hand-over ring, or while an up or a down event does: its wait returns at once then (as the
  minimal MQTT client's own wait does for a packet in its buffer). The loop below sleeps on whatever the step returned in
  next_ms, so this is the driver's duty and not the application's.
- At the time of writing the step in link/drivers/conn/step.c and its C++ twin in events.hpp still break out after an
  events call that gave no event, with no pump behind it, and the MQTT wait does not look at its ring; another session
  changes the code, and this text is the rule that change is checked against. C++: Connection::pump follows the same
  rule (events.hpp). Spec.md needs no rule for it (section 4.7 is followed as it stands: the unit is acknowledged
  after it was given to the link, and the resend timer of 6.5 ends the stall as written); this is about latency.
- wait may return early, never late, and now_ms must come from tpp_os_now_ms(). The loop is the same on every board
  (UINT64_MAX in next_ms waits for ever): for (;;) { uint64_t next; tpp_link_conn_step(&conn, tpp_os_now_ms(), &next);
  tpp_link_conn_wait(&conn, next); } and in C++ for (;;) c.wait(c.pump(tpp_os_now_ms())); Sockets wait in poll (lwip_poll on
  lwIP), a UART in tpp_uart_wait, Bluetooth on its signal.

Bluetooth, peripheral role (link/drivers/bluetooth; spec.md 4.1, 4.2, 4.6, 10): one portable binding, tested on the host
with a fake stack (a port for tests only, drivers/bluetooth/test) against the expectations of runtime-kotlin's client
(its Bluetooth GATT and Link tests), and a thin port per stack.
- Facts: BOUNDARIES, INTEGRITY, ORDERED, RELIABLE; no CRC, no framing. Unit size = min(ATT_MTU - 3, max_unit,
  TPP_BT_PORT_MAX_UNIT), at least 20; every connection starts at 20 and a change is reported at once (UNIT). Up = the central
  enabled notifications and the stack reported it; down = disconnect, notifications disabled, a failed notification or a lost
  record. One connection, one binding per stack.
- The Kotlin central expects: the service of spec.md 4.6; a CCCD write within 5 s of discovery; an ATT MTU exchange (it asks
  for max_unit + 3; no answer is 20); notifications in order, none before the CCCD write; no change of the attribute table.
- Stack callbacks run on other tasks. They call no Link function: they put records into the hand-over queue and wake the
  application's task. send starts one notification and answers WOULD_BLOCK until its NOTIFIED record is read; the pump offers
  the same unit again and the answer is then OK (the pump's buffer keeps the unit valid). The binding marks the notification
  open before it calls the port, because the report may come inside the call. When the stack says "not now" the binding
  offers the unit again a millisecond later.
~~~c
#define TPP_BT_CONNECTED 1     /* a central connected; the port counts connections: the generation of every record */
#define TPP_BT_DISCONNECTED 2  /* value: the stack's reason */
#define TPP_BT_SUBSCRIBED 3    /* value 1: notifications of "from device" enabled (and, with encryption required, the link is encrypted); 0: disabled */
#define TPP_BT_MTU 4           /* value: the ATT MTU now */
#define TPP_BT_WRITE 5         /* len bytes follow the header: one write to "to device", as received */
#define TPP_BT_NOTIFIED 6      /* value 0: the stack took it; TPP_LINK_E_WOULD_BLOCK: not now, offer it again; else a failure (its code) */
typedef struct tpp_bt_record { uint8_t kind, generation; uint16_t len; int32_t value; } tpp_bt_record;   /* 8 bytes, then len bytes */
typedef struct tpp_bt_sink tpp_bt_sink;     /* the queue and the signal of one binding, given to the port by tpp_bt_port_bind */
int32_t tpp_bt_post(tpp_bt_sink *sink, uint8_t kind, uint8_t generation, int32_t value, const uint8_t *bytes, uint16_t len);  /* any task */
uint32_t tpp_bt_sink_max_unit(const tpp_bt_sink *sink);   /* the largest unit the binding wants; valid after bind; 0 for a NULL */
~~~
tpp_bt_post puts the record into the queue in two parts, the 8-byte header and then the bytes, with tpp_link_handover_put2, so
that it needs no buffer on the stack of the stack's own task (its frame on a Cortex-M4 at -Os went from 552 to 40 bytes, where
the buffer of 8 + TPP_BT_PORT_MAX_UNIT bytes had been). It answers OK, WOULD_BLOCK when the queue was full, or
INVALID_ARGUMENT (a NULL sink, an unknown kind, NULL bytes with a len). A record of another generation than the latest CONNECTED is dropped, with the answer OK (a
late NOTIFIED of an old connection). A write longer than the binding keeps is posted with its true len and the first
bytes only. A full queue never drops silently (spec.md 4.1): post sets a sticky flag, refuses every further record and
still wakes; when the binding has read what was queued before, it reports DOWN. Connect then asks the port to end the
connection and ignores records until the next CONNECTED or DISCONNECTED. Use never ends the connection: when the queue
is read and the subscription still stands it reports UP again (spec.md 4.6: a binding that keeps the connection may report
transport up again while the subscription stands), as a new session with a new nonce, which the central's Link follows. A write,
or a unit at send, longer than the unit size, and a failed notification, end the connection the same way; Use then stays down until the central subscribes again.

The port interface (link/drivers/bluetooth/port.h): one stacks/bluetooth/<stack>/ source per build, else a stub (UNSUPPORTED).
~~~c
#define TPP_BT_PORT_BYTES 64u    /* the port's state */
#define TPP_BT_PORT_MAX_UNIT 514u  /* the default; the port's build defines it, 20..514 (static assert): the most bytes of one write or notification */
typedef union tpp_bt_port { uint64_t align_; void *align_ptr_; uint8_t bytes[TPP_BT_PORT_BYTES]; } tpp_bt_port;
#define TPP_BT_UUID_SERVICE "E4112112-D52A-4AB3-9147-E635778DED59"       /* spec.md 4.6 */
#define TPP_BT_UUID_TO_DEVICE "F3925508-CCE0-4D66-94C5-053AB5B0AA8B"
#define TPP_BT_UUID_FROM_DEVICE "491670C2-B484-46EC-A10E-B152F4391578"
int32_t tpp_bt_port_register(tpp_bt_port *port, uint32_t encrypted);   /* add Link's service to the stack's table, before it runs; once; IO, BAD_STATE */
int32_t tpp_bt_port_bind(tpp_bt_port *port, tpp_bt_sink *sink);        /* callbacks post to sink; NULL unbinds, returning when none can post */
int32_t tpp_bt_port_start(tpp_bt_port *port, const char *name);        /* connect only: start the stack, advertise */
void    tpp_bt_port_stop(tpp_bt_port *port);                           /* connect only: stop advertising, disconnect, stop the stack */
int32_t tpp_bt_port_notify(tpp_bt_port *port, const uint8_t *unit, uint32_t len);   /* application task; never blocks */
int32_t tpp_bt_port_disconnect(tpp_bt_port *port);                     /* connect only: DISCONNECTED follows */
int32_t tpp_bt_port_error(const tpp_bt_port *port);                    /* the stack's own code of the latest IO failure; fills os_error */
~~~
A port is the singleton of its stack: it has no table of function pointers, and the tpp_bt_port a caller gives is only
the place where it keeps its state. register answers OK again for the same encrypted and BAD_STATE for another; bind
answers BAD_STATE when the service was not registered or the stack is bound already, and when a central is connected
already the port first posts its CONNECTED, MTU and SUBSCRIBED records. notify answers OK when the stack's work is
accepted: exactly one NOTIFIED follows, before or after the return, unless the connection ends first; an error
(BAD_STATE: no connection or no subscription; INVALID_ARGUMENT: a bad length) means nothing follows. The port may make
the stack's call on the stack's own context (BTstack, Zephyr) and must not wait for a buffer: one it cannot get is
NOTIFIED(WOULD_BLOCK). What each stack gives for what the binding needs:

| | NimBLE (ESP-IDF 6.1.0) | BTstack (Pico SDK 2.3.1) | Zephyr (4.5.1) |
|---|---|---|---|
| start a notification | ble_gatts_notify_custom(conn, val_handle, mbuf), which consumes the mbuf; no mbuf is NOTIFIED(WOULD_BLOCK) | att_server_request_to_send_notification(&request, con), then in its callback att_server_notify(con, handle, data, len); BTstack runs on the async context of cyw43_arch, so every call of the port from the application's task takes that context's lock | bt_gatt_notify_cb(conn, &params) with params.func and user_data, called from the system work queue (K_NO_WAIT) |
| completion report | BLE_GAP_EVENT_NOTIFY_TX, notify_tx.status 0 = sent; raised inside the call on the caller's task, with the status the call returns: the port posts once, from the return value, and ignores the event | no event: att_server_notify returning 0 inside the can-send callback; a pending request is dropped on disconnect | func(conn, user_data) once sent, no status; a refusal is the return value (ENOMEM, EAGAIN and ENOBUFS are WOULD_BLOCK); runs in a thread, never an interrupt |
| MTU | BLE_GAP_EVENT_MTU (mtu.value, channel_id BLE_L2CAP_CID_ATT); offered with ble_att_set_preferred_mtu(max_unit + 3) | ATT_EVENT_MTU_EXCHANGE_COMPLETE (handle, MTU); att_server_get_mtu; offered with l2cap_set_max_le_mtu(max_unit + 3), which BTstack only lowers (HCI_ACL_PAYLOAD_SIZE - 4 is the ceiling) | bt_gatt_cb.att_mtu_updated(conn, tx, rx), the port reports the smaller; the host has no call to set it at run time, so the build's CONFIG_BT_L2CAP_TX_MTU and CONFIG_BT_BUF_ACL_RX_SIZE are the offer and TPP_BT_PORT_MAX_UNIT is derived from them |
| subscribe, write | BLE_GAP_EVENT_SUBSCRIBE (cur_notify); the access callback, a write | the CCC attribute reaches the write callback (gatt_server_get_client_configuration_handle_for_characteristic_with_uuid128), and so does a write | the CCC callback is global, not per connection (the port asks bt_gatt_is_subscribed for the one connection it keeps); the write method, BT_GATT_WRITE_FLAG_CMD, host RX thread |
| the table | ble_gatts_add_svcs of a const table, one per encrypted value | compiled from link_service.gatt or link_service_encrypted.gatt (db_plain.c, db_encrypted.c) by the SDK's tool: not added at run time; Use needs att_server_init over a table that holds the service | bt_gatt_service_register of a RAM table at run time (CONFIG_BT_GATT_DYNAMIC_DB) |
| encrypted | BLE_GATT_CHR_F_WRITE_ENC and BLE_GATT_CHR_F_NOTIFY_INDICATE_ENC | WRITE_ENCRYPTED in link_service_encrypted.gatt (Just Works) | BT_GATT_PERM_WRITE_ENCRYPT on "to device" and the CCC, READ_ENCRYPT on "from device"; register answers UNSUPPORTED without CONFIG_BT_SMP |

In all three the report (for BTstack the successful call) means that the stack accepted the notification for sending, not
that the central received it, which is what spec.md 4.6 asks. The records come from several contexts (NimBLE: the host task
and the caller; BTstack: the async context; Zephyr: the RX thread and the thread of func), which is why the queue takes many
producers. A port whose callbacks run in an interrupt defines TPP_BT_PORT_IN_ISR, and post then uses wake_from_isr; none of
the three does.
The bytes and the arithmetic that the three ports share are plain functions of link/drivers/bluetooth/layout.h: no state, no
allocation, no call into a stack, so that a computer tests them against hand-written bytes (test/layout_test.cc). A port keeps in
its own layout files only what its stack decides, and gives tpp_bt_notified a table of its own codes for "no buffer now" (errno
values for Zephyr).
~~~c
#define TPP_BT_UUID_BYTES 16u
#define TPP_BT_ADV_MAX 31u    /* legacy advertising data, and a legacy scan response */
#define TPP_BT_NAME_MAX 29u   /* the name in the scan response: 31 less its two bytes of header */
/* TPP_BT_UUID_SERVICE_LE, TPP_BT_UUID_TO_DEVICE_LE and TPP_BT_UUID_FROM_DEVICE_LE: the 16 bytes as initialisers */
extern const uint8_t tpp_bt_uuid_service[TPP_BT_UUID_BYTES], tpp_bt_uuid_to_device[TPP_BT_UUID_BYTES], tpp_bt_uuid_from_device[TPP_BT_UUID_BYTES];  /* least significant byte first: the air, NimBLE */
extern const uint8_t tpp_bt_uuid_service_be[TPP_BT_UUID_BYTES], tpp_bt_uuid_to_device_be[TPP_BT_UUID_BYTES], tpp_bt_uuid_from_device_be[TPP_BT_UUID_BYTES];  /* most significant first: BTstack's *_with_uuid128 */
uint32_t tpp_bt_adv_data(uint8_t out[TPP_BT_ADV_MAX]);                 /* Flags (0x06) and the service UUID, 21 bytes; returns the bytes written */
uint32_t tpp_bt_scan_response(const char *name, uint32_t len, uint8_t out[TPP_BT_ADV_MAX]);  /* the Complete Local Name; len + 2, or 0 for a NULL or a len of 0 or above TPP_BT_NAME_MAX */
uint16_t tpp_bt_preferred_mtu(uint32_t max_unit);                      /* max_unit + 3, at least 23, at most 517 */
uint32_t tpp_bt_unit(uint32_t att_mtu, uint32_t max_unit);             /* att_mtu - 3, at most max_unit, at least 20 (spec.md 4.6) */
uint32_t tpp_bt_notifications_on(const uint8_t *value, uint32_t size); /* a write to a CCC: 1 when bit 0 (notifications) is set, else 0 */
uint16_t tpp_bt_write_split(uint32_t pktlen, uint32_t cap, uint32_t *copy);  /* the true len of the record (never cut); *copy = the bytes to copy, at most cap */
int32_t  tpp_bt_notified(int32_t rc, const int32_t *busy, uint32_t count);   /* a NOTIFIED value: 0 for 0; WOULD_BLOCK for a code of busy[count]; else IO */
~~~
- Pairing: one option, encrypted (off by default: Link v1 needs none). On, both characteristics and the CCCD require an
  encrypted link, so the subscription, and transport up with it, come only after encryption (spec.md 4.6). Passkey, IO
  capability and secure-connections-only mode are not chosen: they stay the application's stack configuration (BTstack's
  port sets Just Works with bonding).
- Connect starts, owns and stops the stack: connectable advertising with the service UUID in the advertising data and the name
  (1..29 bytes) in the scan response, restarted when the connection ends. Use borrows a stack that the application
  registered Link's service in before it started it; it never stops the stack, its advertising or its connection.
~~~c
#define TPP_LINK_BLUETOOTH_STATE_BYTES 336u    /* the binding's own state, in the memory beyond the link's */
#define TPP_LINK_BLUETOOTH_MAX_UNIT 514u       /* the largest max_unit: ATT_MTU 517 less 3 */
#define TPP_LINK_BLUETOOTH_DEFAULT_UNIT 244u   /* max_unit 0 (as runtime-kotlin) */
#define TPP_LINK_BLUETOOTH_NAME_MAX 29u        /* the longest name of connect */
typedef struct tpp_link_bluetooth_options {   /* TPP_LINK_HEAD(tpp_link_bluetooth_options) first; NULL options are the defaults */
    uint32_t struct_size, abi_version;
    uint32_t max_unit;      /* the largest unit, 20..514, 0 = 244; connect makes the port offer the ATT MTU max_unit + 3. TPP_BT_PORT_MAX_UNIT, if smaller, counts */
    uint32_t queue_slots;   /* a power of two, 2..64, 0 = 8; a slot holds a record of 8 + max_unit bytes at most */
    uint32_t encrypted;     /* non-zero: an encrypted link is required (register and connect; use ignores it) */
    int *os_error;          /* NULL, or receives the stack's own code (tpp_bt_port_error) when the result is IO */
} tpp_link_bluetooth_options;   /* 32 bytes on 64 bits, 24 on 32 */
uint32_t tpp_link_bluetooth_memory_size(const tpp_link_config *config, const tpp_link_bluetooth_options *options);  /* the link, then the binding; 0 if invalid */
uint32_t tpp_link_bluetooth_binding_size(const tpp_link_bluetooth_options *options);   /* the binding alone, for the C++ layer */
int32_t tpp_link_bluetooth_register(tpp_bt_port *stack, const tpp_link_bluetooth_options *options);   /* use: before the stack starts */
int32_t tpp_link_bluetooth_connect(tpp_link_conn *conn, const char *name, const tpp_link_bluetooth_options *options,
                                   const tpp_link_config *config, void *memory, uint32_t memory_len);
int32_t tpp_link_bluetooth_use(tpp_link_conn *conn, tpp_bt_port *stack, const tpp_link_bluetooth_options *options,
                               const tpp_link_config *config, void *memory, uint32_t memory_len);
int32_t tpp_link_bluetooth_attach(tpp_link_conn *conn, tpp_bt_port *stack, const char *name, const tpp_link_bluetooth_options *options,
                                  void *memory, uint32_t memory_len);   /* the transport half, for C++: stack NULL means connect; memory holds the binding */
~~~
The results are those of section 1.4 (BAD_STATE: a stack not registered, or taken by another conn; IO gives the stack's
own code to options->os_error). The memory is the link's (tpp_link_conn_memory_size, for a link made for max_unit) and
then the binding's: its state, the record being read and the queue; it belongs to the conn until it is closed, which
unbinds the stack. A config.mtu above max_unit is UNSUPPORTED. All four facts are stated, so no bit can be missing. On a
computer there is no port (the stub answers UNSUPPORTED to every call, and the factories pass it on). C++:
~~~cpp
namespace tpp::link::bluetooth {
struct Options { bool encrypted = false; int* os_error = nullptr; };
template <std::uint32_t MaxUnit = 244, std::uint32_t Slots = 8> class Memory;   // the binding's bytes beyond the Storage; may be constinit; declare it before the Storage
Status Register(tpp_bt_port& stack, const Options& = {});
template <Limits L, class M> Result<Connection> Connect(Storage<L>&, M& memory, const char* name, const Config&, const Options& = {});
template <Limits L, class M> Result<Connection> Use(Storage<L>&, M& memory, tpp_bt_port& stack, const Config&, const Options& = {});
}
~~~

Folders and the build. Under link/platforms: os/os.h, os/posix/, os/freertos/ (flavour.h, idf.cmake, qemu/), os/zephyr/
(qemu/); stacks/sockets/ (posix.h, lwip.h); stacks/bluetooth/nimble/, stacks/bluetooth/btstack/,
stacks/bluetooth/zephyr/; stacks/uart/uart.h, stacks/uart/termios/, stacks/uart/esp-idf/, stacks/uart/pico/,
stacks/uart/zephyr/; boards/host/, boards/esp32s3/, boards/pico2w/, boards/nrf52840dk/ (each with a build.sh), boards/build_common.sh (what the three scripts share); and zephyr/, the Zephyr module.
The drivers are link/drivers/udp, link/drivers/serial and link/drivers/bluetooth. The boards esp32s3, pico2w and
nrf52840dk each have an examples/ folder.

| Build | How the board is chosen |
|---|---|
| Bazel | --//link/platforms:board=host (the default) picks the posix OS port, the sockets and UART ports and the host board; any other value builds only what needs no OS (core, conn, hand-over queue) |
| CMake | -DTPP_LINK_BOARD=host (the default) includes boards/host/board.cmake, which names the OS port, the stack ports and the tests; a value with no board.cmake builds only what needs no OS. The tests that need googletest (the Bluetooth driver, the pump, the transports) are built when googletest is installed or -DTPP_GOOGLETEST_DIR names a googletest source tree, which is then built with them; with neither, ctest runs fewer tests than Bazel |
| ESP-IDF | the component boards/esp32s3/tpp_link, added with EXTRA_COMPONENT_DIRS before project(); options in menuconfig, "Link" |
| Pico SDK | boards/pico2w/tpp_link.cmake, included after pico_sdk_init() and FreeRTOS_Kernel_import.cmake: the library tpp_link, and the optional targets tpp_link_udp, tpp_link_btstack and tpp_link_bluetooth_stub (the project owns FreeRTOSConfig.h, and lwipopts.h and btstack_config.h for the optional ones; boards/pico2w/examples/config has ones that fit) |
| Zephyr | the module link/platforms/zephyr (its Kconfig, its CMakeLists.txt and link/platforms/zephyr/zephyr/module.yml), named with ZEPHYR_EXTRA_MODULES and switched on with CONFIG_TPP_LINK=y; the Zephyr board nrf52840dk picks the Link board (CONFIG_TPP_LINK_BOARD_NRF52840DK), and boards/nrf52840dk/serial.conf and bluetooth.conf switch on the drivers; any other Zephyr board builds the core, conn, hand-over queue and OS port |
| PlatformIO | link/library.json (framework espidf, platform espressif32), with build.extraScript boards/esp32s3/pio_extra.py: the ESP32-S3 only |
| Arduino on ESP32 | the same ESP-IDF code, once the framework is installed (it is not here) |

The programs. link/examples/thermometer.cc runs the device of link/examples/thermometer/device.hpp (one source for the
computer and for the ESP32-S3) over UDP or a memory wire. link/examples/esp32s3 is that device on the ESP32-S3 over Bluetooth
(the default) or UDP over Wi-Fi, in C++ or C, chosen by Kconfig. boards/esp32s3/examples/{c,cpp} run UDP and serial,
boards/pico2w/examples/{serial,udp,bluetooth} and boards/nrf52840dk/examples/{serial,bluetooth} one transport each. Each
of them compiles and links for its board; none has run on a device. Each board has a script, link/platforms/boards/<board>/build.sh
OUTPUT_DIRECTORY, that builds all of its examples and build-test projects with the board's SDK, one folder and one log per step, and
ends with a table of text, data and static RAM of each image and of the bytes that are Link's (counted from the map file). The
directory must be outside the repository (status 2); nothing is downloaded or written elsewhere; a build that failed is a FAILED
row and status 1, and a missing tool is status 3 naming it. No path of a machine is in a script: esp32s3 reads TPP_IDF_PATH and
TPP_XTENSA_BIN (and, optional, TPP_ESPTOOL_DIR and TPP_ESP_ROM_ELFS), pico2w TPP_PICO_SDK, TPP_FREERTOS_KERNEL and
TPP_ARM_GCC_BIN, nrf52840dk TPP_ZEPHYR_BASE, TPP_ZEPHYR_SDK and TPP_ZEPHYR_MODULES (a ;-separated list), and all of them
TPP_CMAKE, TPP_NINJA and a python (TPP_IDF_PYTHON or TPP_PYTHON) and, for nrf52840dk, TPP_DTC, each of which is taken from PATH when
unset. A script compiles and links; the support table below still says "compiles only". The QEMU tests are os/freertos/qemu/run.sh (the upstream
FreeRTOS kernel for a Cortex-M3, machine mps2-an385, with the tick counter started just below 2^32 and below 2^31, each with the tick on and with configUSE_TICKLESS_IDLE 1: written, not run) and
os/zephyr/qemu/run.sh (qemu_cortex_m3, at 1000 Hz and 32768 Hz ticks); both test the clock, the signal and the hand-over queue,
need the kernel or the Zephyr tree, the toolchain and qemu-system-arm named in their environment, and download nothing.

Licences. BTstack and the radio driver of the Pico SDK are never part of this runtime's source, no line of either is copied
here, and their targets (tpp_link_btstack, tpp_link_udp) are optional and off the default, so that nothing else of Link depends
on them; their licence terms limit where and how they may be used (the radio driver's to Raspberry Pi chips, as its LICENSE.RP says;
the files and what each says are in link/platforms/README.md, "Licences"), so read both before you ship.

Departures from the design that this section was before the code, and why:
- tpp_uart is 32 bytes, not 64, because the driver's state with one of them must fit the 64-byte slot of a conn.
- tpp_uart_handle, tpp_uart_error and tpp_uart_termios_open_pty were added, because the serial driver reports the handle
  and the error number, and the tests need a pseudo-terminal.
- Boards keep their settings in board_config.h, and esp32s3 has tpp_board_entropy_enable and _disable, because esp_random is
  true random only while a radio or a source runs, so the board must see one or be told.
- Only host has a board.cmake; the others use the protocol of their SDK (an ESP-IDF component, tpp_link.cmake, a Zephyr module
  with serial.conf and bluetooth.conf instead of a prj.conf), because a file of Link's own cannot drive those builds.
- A sockets port for Zephyr was not written, because no board of the three would use it.
- The spare byte of the UDP receive is a second entry of the same recvmsg, not a longer recv, so that nothing is copied and no
  array is on the stack.
- flavour.h has no SMP calls, because task notifications take the kernel's own critical section.
- The FreeRTOS test in QEMU ran, with an upstream kernel that the caller names (FREERTOS_KERNEL_PATH), so that nothing
  is downloaded.
- library.json lists the framework espidf only and pio_extra.py does not read custom_tpp_board, because only the ESP32-S3 has a
  component that PlatformIO could build.
- UDP and Bluetooth of the Pico are optional targets, because of the licences of the radio driver and of BTstack.
- Use reports UP again after a full queue, where the design left it down, because Use does not own the connection, spec.md 4.6
  lets a binding that keeps the connection report transport up again while the subscription stands, and the central's Link
  follows a new session.
- tpp_link_handover_put2 was added, because tpp_bt_post copied each record into a buffer of 8 + TPP_BT_PORT_MAX_UNIT bytes on the
  stack of the stack's own task (the Bluetooth RX thread of Zephyr, the task of BTstack).
- The hand-over queue got a second implementation, for CPUs without lock-free 32-bit atomics, behind the same interface and in the
  same source, and the sink flags of tpp_bt_post go through the same operations, because those CPUs were refused before
  (the queue and the Bluetooth binding were marked incompatible there). The platform supplies two functions (enter returns the state to restore, leave takes it) and not an OS lock
  type, because the queue holds the section for one word and the hook must work in an interrupt handler on bare metal too.
- The bytes and the arithmetic of the three Bluetooth ports are functions of link/drivers/bluetooth/layout.h, because NimBLE had
  written them and BTstack copied them, and Zephyr had the UUID and the name length a third time.
- The Zephyr port does not use tpp_bt_sink_max_unit, because the host has no call that sets the MTU at run time.
- The Zephyr port starts a notification on the system work queue, not on the application's task, because there it never waits
  for a buffer.
- BTstack's table is compiled from two .gatt files (plain and encrypted), because att_server_init takes one compiled table.
- tpp_link_bluetooth_binding_size and _attach, tpp_bt_port_error and tpp_bt_sink_max_unit were added, because the C++
  Memory and factories need the binding's size and its transport half, os_error needs the stack's code, and the port
  needs the unit it offers.
- On the nRF52840 DK "encrypted" answers UNSUPPORTED, because pairing needs SMP, which needs PSA crypto that this build lacks.
- The platforms README of runtime-cpp, "Add a board" (link/platforms/README.md), is a draft: it says which parts a fourth board needs and what was verified (nothing on hardware); a new board still starts from the nearest board folder.

Deliberately absent: a lock in the contract; a vtable (a port is chosen at link time, so none is half-installed); a thread
or task made by Link (a stack makes its own); an allocation by Link; QNX (not built, not listed).

Nothing has run on hardware. The hardware phase must test, by port, what the sources assume (each lists its own at its top):
- freertos, ESP-IDF flavour: two cores wake one task through its notification; both read esp_timer.
- zephyr OS port: on the 32768 Hz RTC of the nRF52840 a wait may end 1 ms late; a k_sem needs no CONFIG_USERSPACE.
- uart esp-idf: a write of at most the free TX room never blocks; the driver's event queue wakes the waiter.
- uart pico: the RX interrupt on the opening core, at a priority FreeRTOS allows, keeps the 32-byte FIFO from overflowing.
- uart zephyr: nrfx UARTE serves the interrupt-driven API next to the console; a one-producer ring needs no lock.
- NimBLE: the notify event comes inside the call and means "accepted"; SUBSCRIBE and MTU in any order; EATT off.
- NimBLE encrypted: the first CCCD write fails, the phone pairs, SUBSCRIBE follows; the host syncs within 10 s.
- BTstack: our handlers get writes and ATT events under the async context's lock; can-send may run before the call returns.
- BTstack: it advertises again alone; the radio and HCI come up in TPP_BTSTACK_START_MS; stop then start works.
- Zephyr Bluetooth: notify from the work queue; a PDU the controller fails gives no NOTIFIED (a stall until disconnect).
- UDP over lwIP: lwip_recvmsg (MSG_TRUNC) and lwip_poll behave as read in ESP-IDF 6.1.0.
- boards: the entropy each nonce trusts (the radio seen on esp32s3, the TRNG of the RP2350, the RNG of the nRF52840).

Support, board by transport:

| Board | UDP | Serial | Bluetooth |
|---|---|---|---|
| host (posix; run on macOS only, Linux not run) | tests ran | tests ran (over a pty) | not supported (Connect and Use answer UNSUPPORTED); the binding itself is tested there with a fake stack |
| esp32s3 (ESP-IDF 6.1.0) | compiles only | compiles only | compiles only |
| pico2w (Pico SDK 2.3.1, FreeRTOS-Kernel V11.3.3) | compiles only; optional target (needs the radio driver) | compiles only | compiles only; optional target (BTstack) |
| nrf52840dk (Zephyr 4.5.1) | not supported | compiles only | compiles only, without pairing (the "encrypted" option answers UNSUPPORTED: the build has no SMP) |

| Part | State |
|---|---|
| OS port posix | tests ran |
| OS port freertos | tests ran in QEMU (mps2-an385, upstream kernel); its ESP-IDF flavour compiles only |
| OS port zephyr | tests ran in QEMU (qemu_cortex_m3) |
| Arduino on ESP32 | not built |
| PlatformIO, link/library.json | not built (validated as JSON only) |
### 7.2 A wake from outside (built 2026-12-27; written for QEMU and the boards, not run there)
A device that sleeps has one place where it sleeps, Connection::wait (section 7.1). The transport ends that sleep (bytes arrive; the Bluetooth stack posts), and so does
the wake, which is a call that ends a wait from outside and nothing else: a sensor interrupt, a button or an alarm of the application. A loop that watches a pin no longer
has to bound its wait with a short time.

~~~c
int32_t tpp_link_conn_wake(tpp_link_conn *conn);   /* any task and any interrupt handler. OK; UNSUPPORTED (no wake hook, or no signal given); INVALID_ARGUMENT (NULL or an empty conn) */
int32_t (*wake)(void *state);                      /* the last member of tpp_link_conn_hooks, after wait; a table that ends before it is taken, with no wake */
tpp_os_signal *wake_signal;                        /* the last member of the options of the UDP, serial and memory drivers: the application's initialised signal; NULL: no wake */
~~~
C++: `Status Connection::wake() const` (Ok; Unsupported without a wake hook or a signal; BadState once closed) and `tpp_os_signal* wake_signal = nullptr` in udp::Options,
serial::Options and memory::Options. The handler needs the conn or the Connection: keep a pointer to it, set before the interrupt is enabled. A wake that runs while
the application closes the conn is a race of the application: stop the interrupt first. The signal is the application's: it initialises it (tpp_os_signal_init) in the task
that runs the loop, before Connect or Use, and keeps it until the conn is closed; Bluetooth has one of its own and takes none.

| Rule | How it is met |
|---|---|
| One shared type | wake is a member of Connection and tpp_link_conn_wake takes the conn: the same call over UDP, serial, Bluetooth and memory |
| An interrupt and any task | the driver's wake hook is one call of the OS port, tpp_os_signal_wake, which is valid in both contexts (first table) |
| No allocation, no lock beyond the OS port's critical section | the hook touches one signal; a signal is a FreeRTOS task notification, a Zephyr semaphore or one byte written to a pipe. check_no_alloc.sh, given the archives of the conn layer, the UDP, serial, memory and Bluetooth drivers and the OS and UART ports by hand, finds no allocator (its default scope is the core) |
| A wake with nobody waiting is kept | the signal keeps it: the next wait returns at once. The conn did not grow |
| One wake ends one wait | wakes coalesce in a signal: two wakes with nobody waiting end one wait, and the next one sleeps; a wake during a wait ends only that wait |
| wait returns as if the time had run out | the wait hook returns OK, as it does when it returns early. The "woken" result is not carried: Status::ok() is value() == 0 and the callers compare with OK; a loop pumps and reads its own flags |
| No wake is lost between "I looked, nothing to do" and "I wait" | the application sets its flag, then wakes; the loop pumps, reads the flag, then waits: a wake after the read is kept and ends that wait at once (the race test, first rows below) |

What each OS port does (os/os.h) and what shows it:

| OS port | The wake | State |
|---|---|---|
| posix | tpp_os_signal_wake writes one byte to the self-pipe (a full pipe already holds a wake); safe in a signal handler. tpp_os_posix_poll sleeps on a descriptor and the signal's descriptor together | built and tested on the host: os_test, os/test:poll_test, the wake tests of every driver, a wake from a SIGUSR1 handler (memory/wake_test) |
| freertos, plain and ESP-IDF | tpp_os_signal_wake tests TPP_OS_IN_ISR() and takes the FromISR call and the yield in a handler, the plain notification call in a task; wake_from_isr stays. A signal belongs to the task that initialised it, and a wake before init does nothing | written (commit ebd9f8e and test_wake.c), QEMU run not done; FreeRTOS on QEMU is the only check of the handler path |
| zephyr | k_sem_give on a semaphore of limit 1, valid in an interrupt (unchanged) | QEMU test written, not run |
| critical (os/critical) | none: it has no clock and no signal, no driver has a wait hook there, so tpp_link_conn_wake answers UNSUPPORTED as wait does. A loop on bare metal keeps its own flag and sleeps in wait-for-interrupt | by construction; the conn test of a conn with no hooks shows the answer |

What each transport does:

| Transport | Wait and wake | State |
|---|---|---|
| Bluetooth | tpp_bt_wake = tpp_os_signal_wake on the binding's signal, the one tpp_bt_post wakes; a post and a wake that both come before the wait end one wait | built; host tests over the fake stack, plain and locked (drivers/bluetooth:wake_test) |
| UDP, computer | tpp_host_udp_wait polls the socket and the signal's descriptor in one call (tpp_sock_poll_wake of stacks/sockets/posix.h); a wake that ended the wait is taken out | built and tested (drivers/udp:wake_test) |
| UDP, lwIP (Pico, ESP-IDF) | lwIP has no call that waits on a socket and a signal; tpp_sock_poll_wake of stacks/sockets/lwip.h sleeps in slices of TPP_LWIP_WAKE_SLICE_MS (10 ms, a build constant) and looks at the signal before each. A wake that came before is met at once; a wake during a wait ends it up to one slice (10 ms) late. Without a wake_signal it is one poll, as before. The ESP-IDF eventfd was not tried | written, not compiled (no board build here), not tested |
| Serial, computer | tpp_uart_wait of the termios port polls the tty and the signal (tpp_os_posix_poll); tpp_uart_wake wakes it | built and tested over a pty (drivers/serial:wake_test) |
| Serial, ESP-IDF, owned UART | tpp_uart_wake sets a flag and posts a marker event to the driver's queue (FromISR in a handler); the flag is the proof, so a full queue loses no wake | written, not built, not tried |
| Serial, ESP-IDF, adopted UART | the slices of CONFIG_TPP_LINK_UART_POLL_MS sleep on the application's signal (tpp_uart_set_wake) in place of vTaskDelay, so a wake ends one at once; without a signal UNSUPPORTED | written, not built, not tried |
| Serial, Pico | tpp_uart_wake = tpp_os_signal_wake on the device's own signal; tpp_uart_wait returns when that signal returned 1, with or without bytes | written, not built, not tried |
| Serial, Zephyr | tpp_uart_wake = k_sem_give on the slot's rx_sem; tpp_uart_wait returns when the take succeeded | written, not built, not tried |
| Memory | a conn with a wake_signal gets hooks (memory/wait.c): wait sleeps on the signal until its time or a wake. Without one wait and wake stay UNSUPPORTED. The wire has no signal: a unit that the peer end puts in does not end the wait, and its queue has no atomics, so both ends are driven by one task and the wake is for an interrupt or a task that does not touch the wire | built and tested on the host (drivers/memory:wake_test); the interrupt tests for FreeRTOS and Zephyr are written, not run |

The memory driver now links an OS port, through wait.c only (the library already needed the board, which is host-only in Bazel and OS-bound in CMake). The serial slot did
not have to grow: the application's signal lives in the UART port's own 32-byte state (tpp_uart_set_wake), so fd stays and sizeof(tpp_link_conn) is unchanged (328 / 264).

Tests, all on the host with the posix port, in drivers/*/wake_test.cc over the cases of drivers/conn/wake_cases.h: a wake before the wait (the wait returns at once, the next one
sleeps its time), a wake from another thread during the wait (it ends a few ms after), two wakes then two waits (one wait ends at once, the next sleeps), and the lost-wake
race (a waker sets a flag and wakes in a tight loop, the waiter reads the flag and waits now + 5000; 100,000 rounds, the waker lands at a different point each round; no wait
runs to its 5000 ms). Also: wake on a conn with no hook, an empty conn, NULL, a closed Connection and a hook table of the old size (conn/hooks_test.cc, storage_test.cc); options of
the older struct_size taken with wake_signal read as zero, and a size below it ABI_MISMATCH (each driver's wake_test). The race test was seen to fail with a deliberately broken wait
(one that discards a kept wake): it reports a wait of 5001 ms. ASan and UBSan run the same tests (--config=asan, --config=ubsan); the repository has no TSan configuration.
QEMU (written, not run; the lead runs verify-boards.sh): FreeRTOS (os/freertos/qemu/test_wake.c, lines "wake isr" and "wake loop" in each of the four runs) and Zephyr
(os/zephyr/qemu/src/test_wake.c, the same lines in each of the two runs) have a timer interrupt call tpp_link_conn_wake on a memory conn before a wait (kept), during one (ends within
2 ms, or one tick on Zephyr), and 200 times at every point of an application loop (no wait runs 50 ms).

ABI effect (rule 8: a new function, a new field and a new constant raise the minor number). TPP_LINK_ABI_VERSION is 0x00010003 (1.3), where the design had kept 1.2, because the
driver structs and tables carry that constant and the rule counts a new function. The new names are tpp_link_conn_wake, the wake member of tpp_link_conn_hooks (a table that ends
before it is taken: struct_size from offsetof(wake) up, wake read as NULL; below it is refused as before), wake_signal in the options of UDP (40 to 48 bytes on 64 bits, 28 to
32 on 32), serial (32 to 40, 24 to 28) and memory (16 to 24, 12 to 16), and the constants TPP_LINK_UDP_OPTIONS_SIZE_1_2, TPP_LINK_SERIAL_OPTIONS_SIZE_1_2 and
TPP_LINK_MEMORY_OPTIONS_SIZE_1_2, the sizes before wake_signal, from which a struct_size is taken. The factories no longer answer ABI_MISMATCH for those sizes. The UART port gains
tpp_uart_set_wake and tpp_uart_wake in every stack port; a board with a UART port of its own must add them. os.h: tpp_os_signal_wake is any task or interrupt handler. The state of
UDP grew from 28 to 40 bytes, memory to 24, both inside the 64-byte slot. TPP_LINK_BLUETOOTH_STATE_BYTES stays. Not tested by any of the above: the lwIP and ESP-IDF rows, the
UART ports of the Pico, Zephyr and ESP-IDF, a Bluetooth stack that is not the fake, the QEMU runs, and any board.
### 7.3 An MQTT transport (designed 2026-12-27; built in Go, in Kotlin and in C 2026-12-28, tests ran against a broker process; no board)
spec.md section 4.7 is the contract: topics `<prefix>/<device_id>/from-device` and `.../to-device`, one unit per PUBLISH, QoS 1, a clean session, the facts boundaries, integrity and ordered (not reliable), the peer known by HELLO alone, one host for each device. This section says what a program gives and what each runtime sits on. Status on 2026-12-28, in the four words of the legend of section 7.1:

| Part | State |
|---|---|
| Go (runtime-go, package link/mqtt over paho.golang): the device end, the host end, the rules of spec.md 4.7 (topic names, unit size, in-flight limit) | tests ran: against a broker process on 127.0.0.1 (mochi-mqtt) with a relay between them; the 117 function cases of vectors/pending/mqtt.linkvec; a run of 10,000 messages (calls and acknowledged publishes, both ways) through the broker with three cut legs and one restarted broker, in which every message that completed OK arrived once and none twice |
| Go: TLS (the tls scheme, WithTLS) | compiles only: no test has run TLS |
| Go: Use, a caller's connected client | not built, and not offered: the binding takes a dial function instead (WithDialer, next row; the reason is in the text below) |
| Go: WithDialer, a function that returns a fresh connection for each attempt, for Connect and Listen (TLS with the application's certificates, a WebSocket stream, a proxy or a tunnel); the binding still writes the CONNECT | tests ran: dialer_test.go against a broker process on 127.0.0.1 (taken from the Go side's commit; not run again for this text) |
| Go: the schemes ws and wss | not supported (Connect answers UNSUPPORTED) |
| Kotlin (runtime-kotlin, link/drivers/mqtt): the device end, the host end, the rules of spec.md 4.7, over a client port (MqttClient) and a minimal client of its own over a plain socket (SocketMqttClient) | tests ran: against a broker process on 127.0.0.1 (the Go test broker, named by TPP_MQTT_BROKER; with it unset the test prints SKIPPED and passes) with a relay between them; the 117 function cases; a run of 10,000 acknowledged messages with a leg of the device, a leg of the host, the device leg again and the broker cut: none lost, and a duplicate only after a send that had failed with UNAVAILABLE and was sent again by the application; a protected session whose PUBLISH payloads show no 4 bytes in a row of the secret |
| Kotlin: Use, which borrows the application's MqttClient | tests ran: over a scripted client (it refuses options that break a rule and never closes the client) |
| Kotlin: TLS (SocketOptions.tls, an SSLSocketFactory laid over the connected socket before the CONNECT) | compiles only: written, and no test has run TLS |
| C (runtime-cpp, link/drivers/mqtt): a driver over a client port, with a minimal client of its own | tests ran: against a broker process on 127.0.0.1 (10 tests; 10,000 messages with 28 cut legs: 9,972 ok, 28 unavailable, 0 duplicates, 0 lost; C with Go both ways through the broker for a publish and a 2,500-byte call) |
| C: the Zephyr port | not built: source only, its syntax checked and nothing more; never linked, never run |
| C: the ESP-IDF port | not built: source only, never compiled |
| C: TLS | not built |
| A board against a broker | not built |

The Go driver departs from the plan in the table of clients below: it runs paho without autopaho, one client for each connection with a session of its own that dies with it, so no PUBLISH can wait in an outbox or an offline queue. Names are provisional (section 11).

The wildcard of spec.md 4.7 (Subscriptions, transport up): the Kotlin build reads Wildcard Subscription Available, sends no SUBSCRIBE when it is 0 and tells the application 0xA2, as 4.7 now says. The Go build does not read that flag itself: paho.golang reads it and refuses a wildcard filter with an error (paho/client.go, in Subscribe), so no SUBSCRIBE is sent and the DISCONNECT is 0x00, as in 4.7; but the binding then reports the refusal with reason code 0 (none) and the error text, not 0xA2. So the Go build must change in one place: report 0xA2 when the CONNACK allows no wildcard (a SUBACK refusal already reports the code of the SUBACK); the C build's start fails "with the reason code" when the CONNACK allows no wildcard and the net is then STOPPED (runtime-cpp docs/mqtt.md, section 3); that it is 0xA2, and that its DISCONNECT is 0x00, was not checked here.

Two more points of 4.7 that the builds do not yet agree on, found when C was built (runtime-cpp docs/mqtt.md, section 5), now decided in 4.7. A U below 20 (the Maximum Packet Size of the CONNACK is too small): DISCONNECT 0x00 and the application is told 0x95. Go sends 0x00 and tells none (refusedWith(0, ErrUnitTooSmall) in handshake.go), Kotlin sends 0x00 and tells none (refuse(-1, ...) in Handshake.kt), C sends DISCONNECT 0x95 (from memory, in its notes). So the Go build and the Kotlin build must change the code that they tell the application to 0x95, and the C build must send 0x00 and tell 0x95. A PUBLISH with a payload of zero length: Go and Kotlin hand it to Link as a unit of zero length with no rule of their own (read in route.go and port.go, MqttTransport.kt; no test of theirs sends one), and C acknowledges it and counts it in its own counter, because its receive uses a length of 0 for "no unit now"; 4.7 allows both, so no build must change. The value 0x95 is DisconnectPacketTooLarge in paho.golang v0.24.0 (packets/disconnect.go) and ErrPacketTooLarge in mochi-mqtt v2.7.9 (packets/codes.go).

A message that completes UNAVAILABLE (an acknowledged publish or a call) was lost with its session, and the outcome of that message is unknown: the peer may have taken it, so an application that sends it again may deliver it twice (spec.md section 7.6, items 5 and 6). The Kotlin run of 10,000 messages allows a duplicate only after such a send.

What the driver states (section 1.4): BOUNDARIES, INTEGRITY and ORDERED; RELIABLE is not set, so a caller that requires RELIABLE gets UNSUPPORTED. It adds no CRC trailer and no frame, and Link uses progress ACKs (spec.md section 4.2). It is a driver like UDP: a Connect that dials and owns the MQTT connection, and, where it is built, a Use that borrows the application's client and never closes it. Kotlin has that Use: it takes an MqttClient, a port that connects when the binding asks, with the binding's own CONNECT. Go has none and offers WithDialer instead: a function that returns a fresh connection (an ordered, intact byte stream) for each attempt, in place of the broker address, while the binding still writes the CONNECT, subscribes, checks the CONNACK and SUBACK, reconnects and closes what it was given. The reason is that a connected paho client hides its CONNECT (Clean Start, Session Expiry Interval, Receive Maximum), its session store and outbox (a PUBLISH must never outlive its connection), whether it acknowledges by hand, and the reason code of a DISCONNECT (0x8E must stop the reconnection), and it cannot reconnect, so the binding could neither check nor repair what 4.7 asks (doc.go of link/mqtt in runtime-go). A device makes one link on one connection. A host makes one connection and one subscription and many links (one for each device it hears or is told of), so its factory is a listener that gives out links; a link of a host that is closed ends that link and not the connection.

| Option | Meaning | Default |
|---|---|---|
| broker address | the URL of the broker, with its scheme (tcp, tls, ws, wss; the Go driver does not build ws and wss); several may be given to try in turn | none (required) |
| client id | the MQTT client identifier | the device id for a device; none for a host (it gives one of its own, unique among its connections) |
| device id | spec.md 4.7: the name of the device; a device gives its own; a host gives a list of devices it serves, or lets the hub start a link for a device it hears (bounded, 4.7) | none for a device (required) |
| prefix | the first levels of the topics | `tpp/link` |
| keep-alive | seconds; the broker may override it (Server Keep Alive) | 60 |
| TLS | the caller's configuration, never built by Link: a TLS configuration of the runtime (Go: `*tls.Config`), the TLS setup of the application's client (C), an `SSLSocketFactory` (Kotlin); certificates are read by the caller | none (plain TCP unless the scheme says tls or wss) |
| dialer (Go: WithDialer) | a function that returns a fresh, ordered, intact byte stream for each attempt, in place of the broker address and TLS; the binding writes the CONNECT and keeps the rest of 4.7 | none |
| credentials | user name and password or enhanced authentication: passed to the client and not kept by Link | none |
| unit size | C of spec.md 4.7 (the unit is min(this, 65535, the broker's limit minus the header)); below 20 the Connect refuses to start with INVALID_ARGUMENT | 1100 (a message of the default max_message of 1024 and its largest header, 1041, is not fragmented) |
| in-flight limit | N of spec.md 4.7, at most 64 | 16 |
| reconnect | the shortest and the longest wait between attempts | 1 s and 60 s |

Not options of the transport: the ack_timeout of the link (spec.md 6.5; set it above the round trip of four legs, for example 1500 ms, in the link configuration, as for any transport), and everything of section 4.7 that is fixed (QoS 1, Clean Start 1, no expiry, no retained messages, no will, the properties). A caller cannot change those, so no option can make the driver break the spec.

Per runtime, what it would sit on (the order is the order of work: Go first, then C, then Kotlin):

| Runtime | Client | What was looked at on this machine | What the rules of 4.7 need from it |
|---|---|---|---|
| Go (runtime-go, folder link; a package `link/mqtt` next to udp, serial, memory) | `github.com/eclipse/paho.golang` (`autopaho` and `paho`), the client that runtime-go's `streams/mqtt` already uses | the module cache holds paho.golang v0.23.0 and v0.24.0, and runtime-go's `streams` module requires v0.24.0. For tests it also holds `github.com/mochi-mqtt/server/v2` v2.7.9, a broker that runs in a Go process (`streams` requires it for its tests) | read in the source of v0.24.0, not tried: autopaho.ClientConfig has ServerUrls, TlsCfg, KeepAlive, ConnectUsername and ConnectPassword, SessionExpiryInterval, OnConnectionUp, OnConnectionDown and ConnectPacketBuilder. It sets Clean Start only on the first connection, so the driver sets it on every connection in ConnectPacketBuilder (with expiry 0 the broker has no session either way). ConnectionManager.Publish answers ConnectionDownError with no connection and queues nothing, which 4.7 needs; PublishViaQueue holds units for a later connection and MUST NOT be used. Manual acknowledgement (paho EnableManualAcknowledgment, Client.Ack) is what lets the driver send the PUBACK after the hand-over. the plan had a Use that takes an autopaho.ConnectionManager, as `streams/mqtt` Use does, and refuses a manager made with a queue or a session of its own; it was not built (see above), and WithDialer took its place |
| C (runtime-cpp, link/drivers/mqtt) | none is vendored (no MQTT client is in runtime-cpp, its Bazel module or its CMake). The driver takes a small client interface from the application, as the UART port and the sockets port do: the application wires the client it has | the choice stays the application's: for example the client of ESP-IDF (esp-mqtt) on an ESP32-S3, libmosquitto on a computer; neither is on this machine's build and neither was tried | an MQTT 5 client with: connect with the parameters the driver gives (Clean Start 1, no expiry, keep-alive, Receive Maximum, Topic Alias Maximum 0); subscribe with options; publish QoS 1 with no properties; a PUBACK sent by the driver after the hand-over; the CONNACK properties (Maximum QoS, Receive Maximum, Maximum Packet Size, Topic Alias Maximum, Wildcard Subscription Available, Server Keep Alive) and the reason codes of SUBACK, PUBACK and DISCONNECT handed back; no outbox, no offline queue (some clients keep one by default and must be told not to). The interface is a struct of functions with struct_size and abi_version first, like every driver table; the core, the conn layer and the C ABI do not change, and the new driver and its options raise the minor number when it is built (section 3, rule 8) |
| Kotlin (runtime-kotlin, link/drivers/mqtt; Android and JVM) | built: a port, `MqttClient`, that the application implements, and a minimal client of its own, `SocketMqttClient` (MQTT 5 over a plain `java.net.Socket`); no MQTT library is a dependency | by name only: ~/.m2/repository has no MQTT artifact (it holds, among others, org/agrona, org/slf4j, io/grpc); the Bazel caches hold none either (the only mqtt files there are the C source of curl, which is no client for this); runtime-kotlin's MODULE.bazel lists junit, kotlin-test and kotlinx-coroutines only. Two clients that speak MQTT 5 on the JVM are known by name, and neither is on disk: HiveMQ MQTT Client and Eclipse Paho Java (MQTTv5 client) | the same list as C, behind a small interface that the application implements (as Bluetooth.use takes a GATT client), so that the library depends on no MQTT artifact; a Kotlin client with a coroutine face is wrapped, not inherited. Which client the example uses is for the owner (section 11) |

Test plan. Every test runs against a real broker process on 127.0.0.1 (a port the test picks), never on a network and never on a broker on the internet; a test that needs TLS makes a self-signed certificate of its own for 127.0.0.1. Go uses the mochi-mqtt broker, in the test process for most cases and as a separate program (one `main` that links it, built in runtime-go) for the cases that kill and start the broker, because C and Kotlin tests start the same program and so test against the same broker. A small TCP relay on 127.0.0.1 between a client and the broker lets a test cut a connection, delay it or copy a PUBLISH.

| Case | What it shows |
|---|---|
| A device and a host over the broker: HELLOs, OPEN, a publish, a call and its reply, a call that is fragmented | the topics, one unit for each PUBLISH, progress ACKs, the unit size at the broker's Maximum Packet Size from the CONNACK, and at 20 |
| The broker has Maximum QoS 0, grants QoS 0 in the SUBACK, or refuses the subscription | the link never reports up, and the application gets the reason code |
| One end's connection is cut (by the relay) in the middle of a call | that end: TRANSPORT_DOWN and UNAVAILABLE; the other: a new HELLO answered, PEER_RESTART, a new session; the handler ran once; no unit of the old session is delivered after the new handshake (a log of every unit, with its session) |
| The broker process is stopped and started | both ends down, both reconnect with the backoff, a new session; units published during the gap are lost |
| Two connections with one client id | the old one gets reason code 0x8E, reports down, and does not reconnect |
| Two hosts with different client ids on one device | the sessions end and restart (SESSIONS_LOST counts); this is the fault that 4.7 forbids, and the test records what happens, not a behaviour that is promised |
| A retained message planted on the to-device topic by a test client, before and after the device connects | it is not delivered (Retain Handling 2); the driver publishes nothing retained (the broker's log) |
| The relay copies every PUBLISH, and then every tenth | every copy is dropped by Link's rules and counted (STALE_SEQ, UNSOLICITED_ACK and the others of 4.7), no handler runs twice, no extra event |
| The broker delays every PUBACK | never more than N unacknowledged PUBLISH packets (read at the relay); PUBACK to the broker only after the hand-over (a hand-over that is held back holds the PUBACK) |
| The packets on the wire, read at the relay | CONNECT has Clean Start 1, no Session Expiry Interval, no will, Receive Maximum at most 64, Topic Alias Maximum 0; no PUBLISH has RETAIN, Message Expiry Interval, Payload Format Indicator, Response Topic, Correlation Data, Content Type or User Property; every SUBSCRIBE has QoS 1, No Local, Retain Handling 2 and is not shared |
| A host with 50 devices on one connection | one subscription with the wildcard, a link for a device only after a unit from it, the order of one device_id kept with several threads, a bound on the links started from topics |
| Section 10 on at both ends | the broker's log of the payloads holds no byte of a known plaintext after the handshake; with it off, it holds them |
| A unit larger than the unit size, and a unit that the broker would refuse (a configured limit of the broker) | the driver never sends the first; for the second the broker's reaction is the transport down or the loss that 4.7 says |

The Kotlin runs followed the Go driver and used the same broker program, and so did the C run; seen in the C run: the test broker (mochi-mqtt 2.7.9, the test build) does not honour the Receive Maximum that a client sends in CONNECT, so it can have more unacknowledged PUBLISH packets on the way to the client than the quota, and a driver whose hand-over has as many places as that quota gets a unit it cannot keep, which 4.7 makes a transport down (the C tests give the ring more places than the in-flight limit of the peer for that reason); nothing for 4.7 (the rule is about a broker that keeps its word, and a real broker is not tested here); nothing here needs a board. A board test (the ESP32-S3 against a broker on a computer) needs a broker address that is not 127.0.0.1, so it is not part of this plan; whether and where to run one (a private network of the owner's, never the internet) is for the owner.

### 7.4 A CAN transport (designed 2026-12-27; built in C 2026-12-28 and tested on a simulated bus; the three controller ports never ran)
spec.md section 4.8 is the contract: one link between two nodes of one CAN bus, one unit for each ISO-TP message, classic or FD frames, the facts boundaries and ordered (integrity false, so the CRC trailer is always on; reliable false), Link's own ISO-TP engine, two identifiers for each link. This section says what the port under it is, what each runtime would sit on, how it is tested, and what a Mac can and cannot do. Status on 2026-12-28, in the four words of the legend of section 7.1:

| Part | State |
|---|---|
| C (runtime-cpp): the ISO-TP engine, the driver (Connect and Use, link/drivers/can) and the simulated bus (link/platforms/stacks/can/sim) | tests ran: the 385 function cases of vectors/pending/can.linkvec, a session test (including the fixed 29-bit form and seven refused settings) and a fault test (lost frames, a dropped FC, a receive queue that overruns), all on the simulated bus |
| TWAI port of the ESP32-S3 (stacks/can/esp-idf) | not built: source only; its syntax was checked with xtensa-esp32s3-elf-gcc against the ESP-IDF headers, with no warning; never linked, never run |
| Zephyr CAN port (stacks/can/zephyr) | not built: source only, never compiled (no generated Zephyr configuration is on the machine), never run |
| SocketCAN port (stacks/can/socketcan) | not built: source only, never compiled (the machine has no linux/can.h), never run |
| Go, Kotlin | not built (Kotlin has none planned) |
| A real bus, a controller, a board | not built: nothing has run on any |

The C driver is therefore known to follow spec.md 4.8 on a model of the bus that the same authors wrote, and nothing is known of a controller. Every port below is "not run" until it has run on the thing it names, and this section says so again where a claim depends on it. Names are provisional (section 11).

What the driver states (section 1.4): BOUNDARIES and ORDERED. INTEGRITY and RELIABLE are not set, so a caller that requires either gets UNSUPPORTED; the CRC trailer and progress ACKs come from Link (spec.md section 4.2). It is a driver like UDP and serial: a Connect that opens the port (a name: a SocketCAN interface, a Zephyr CAN device, the TWAI controller of a board) and owns it, and a Use that borrows a port the caller has opened, which it never closes. Several links share one port: the binding keeps a router between the port and its links that gives each link the frames of its rx_id (spec.md section 4.8, "Several nodes on one bus"), so Connect makes the port and one link and a second link on the same port is made with Use on the port of the first. The engine of each link runs inside the conn step (section 7.1, the conn hooks): the port's callbacks never call Link; they put events into a ring and wake the loop (the signal of section 7.2), and a frame that needs an answer, the FC, is answered in the pass of the loop that the wake starts. A loop whose pass takes more than a few milliseconds (a long callback of the application) delays every FC and every STmin of its links; the four timeouts of spec.md 4.8 are 1000 ms, and a pass above 250 ms breaks them.

| Option | Meaning | Range (spec.md 4.8) | Default |
|---|---|---|---|
| interface | the port: "can0" of SocketCAN, the node of Zephyr's zephyr,canbus, controller 0 of the ESP32-S3 | a name the port opens | none (required) |
| format | classic, or FD with BRS and TX_DL (the ESP32-S3 has no FD: UNSUPPORTED) | TX_DL 8 for classic; for FD 8, 12, 16, 20, 24, 32, 48 or 64 | classic; FD: BRS on, TX_DL 64 |
| bit rates | nominal and data bit rate. On the boards the port sets them; on Linux the interface has them (ip link, with privileges, outside Link) | the port's and the transceiver's; Link does not read them | none on a board; the interface's on Linux |
| identifiers | tx_id, rx_id and 11 or 29 bits; or own address, peer address and P (spec.md 4.8) | an identifier up to 0x7FF (11 bits) or 0x1FFFFFFF (29 bits); an address 0 to 255; P 0 to 7. tx_id and rx_id differ, and so do the two addresses | none (required); P 6 |
| unit size | U of spec.md 4.8, with the trailer | 24 to 65535 | 244 |
| BS, STmin | what this node announces as a receiver | BS 0 to 255; STmin 0 to 127, in whole milliseconds (128 and above, and the microsecond codes 241 to 249, are refused) | 0, 0 |
| hand-over | H of spec.md 4.8: the complete received units that wait for Link (a driver with one fixed receive buffer may offer only 1); the driver states its kind of hand-over: by a call in the same pass (C) or by a queue read by another thread or task (Go) | 1 to 64 | 1 where Link takes at once (C), otherwise 4 (Go) |
| recovery wait | the shortest and the longest wait before asking the port to leave bus-off | at least 1 s before the first request, doubled at each bus-off that follows with no frame of the peer in between, up to 60 s | 1 s and 60 s |

A setting out of its range is refused at the start with INVALID_ARGUMENT: no transport comes up and "not up" is not reported (spec.md 4.8, "A setting out of its range is refused"). The C driver does this from one set of checks.

Not options: the four ISO-TP timeouts (1000 ms, fixed in spec.md 4.8), the trailer, the WAIT rule, the padding. The ack_timeout of the link is a setting of the link (spec.md 4.8 says how to size it).

The CAN port (link/platforms/stacks/can/can.h as built, in the manner of the UART port). It never blocks (`tpp_can_wait` aside), and it never calls into Link. The header has eleven functions: open, adopt, filters, write, next, abort, recover, wait, caps, close, and `tpp_can_now_ms`, the clock of the port, which the first design of this section lacked and a simulated bus needs for virtual time; every other function of the first design is in the header, and the header has none that this section lacks:
~~~c
#define TPP_CAN_BYTES 64u
typedef union tpp_can { uint64_t align_; void *align_ptr_; uint8_t bytes[TPP_CAN_BYTES]; } tpp_can;   /* zeroed: closed */
#define TPP_CAN_F_EXT 1u        /* 29-bit identifier (IDE); without it, 11 bits */
#define TPP_CAN_F_FD 2u         /* CAN FD format (FDF) */
#define TPP_CAN_F_BRS 4u        /* bit rate switch; only with FD */
typedef struct tpp_can_frame { uint32_t id; uint8_t flags, len, data[64]; } tpp_can_frame;   /* len: 0..8, with FD also 12 16 20 24 32 48 64 */
typedef struct tpp_can_filter { uint32_t id, mask; uint8_t flags; } tpp_can_filter;        /* passes a frame when (frame.id & mask) == (id & mask) and EXT is equal */
#define TPP_CAN_STOPPED 0       /* states, as spec.md 4.8: the controller takes no part in the bus */
#define TPP_CAN_ERROR_ACTIVE 1  /* below 128 error counts, the warning level included */
#define TPP_CAN_ERROR_PASSIVE 2 /* 128 error counts and above */
#define TPP_CAN_BUS_OFF 3       /* 256 error counts and above; the controller takes no part in the bus */
#define TPP_CAN_EV_FRAME 1      /* a frame was received: frame */
#define TPP_CAN_EV_SENT 2       /* the frame written with this tag is on the bus (ok 1), or was dropped by abort (ok 0) */
#define TPP_CAN_EV_STATE 3      /* the state changed: state is the new one */
#define TPP_CAN_EV_OVERRUN 4    /* frames were lost before the application saw them: count (0: not known) */
typedef struct tpp_can_event { uint32_t kind, tag, count; uint8_t state, ok; tpp_can_frame frame; } tpp_can_event;
#define TPP_CAN_CAP_FD 1u       /* FD frames */
#define TPP_CAN_CAP_FIFO 2u     /* frames of one identifier leave in the order written: the engine may write more than one */
#define TPP_CAN_CAP_AUTO_RECOVER 4u   /* the controller leaves bus-off by itself; recover is not needed */
int32_t tpp_can_open(tpp_can *c, const char *name);       /* a name; OK, INVALID_ARGUMENT, or IO (nothing stays open) */
int32_t tpp_can_adopt(tpp_can *c, int handle);            /* use: a descriptor, a device, a node already set up by the application; close leaves it; OK or INVALID_ARGUMENT */
int32_t tpp_can_filters(tpp_can *c, const tpp_can_filter *f, uint32_t n);   /* the port may pass more than asked, never less; BUFFER_TOO_SMALL: more than the hardware has (the port then passes what it can) */
int32_t tpp_can_write(tpp_can *c, const tpp_can_frame *f, uint32_t tag);    /* OK queued; WOULD_BLOCK queue full; UNSUPPORTED a format it lacks; IO in bus-off or stopped */
int32_t tpp_can_next(tpp_can *c, tpp_can_event *ev);      /* 1: filled; 0: none now; events in the order they happened */
int32_t tpp_can_abort(tpp_can *c);                        /* drops the frames not yet on the bus; returns how many (the best the port can do: below) */
int32_t tpp_can_recover(tpp_can *c);                      /* leave bus-off now; BAD_STATE when not in bus-off; OK when the port does it itself */
int32_t tpp_can_wait(tpp_can *c, uint64_t until_ms);      /* until an event may be there or until_ms of tpp_can_now_ms (UINT64_MAX: for ever); OK, also when it returns early */
uint32_t tpp_can_caps(const tpp_can *c);                  /* TPP_CAN_CAP_* */
uint64_t tpp_can_now_ms(const tpp_can *c);                 /* the clock of the port in milliseconds: the system's, or the virtual time of a simulated bus */
void    tpp_can_close(tpp_can *c);                        /* only what open opened */
~~~
Rules of the port. Events come in the order they happened, so a frame is never seen before a state change that came earlier; a port whose callbacks run in an interrupt or another task keeps a ring and, when the ring is full, drops the new frame and later reports one OVERRUN with the count: nothing is lost without a word. A port that cannot say when a frame is on the bus (no SENT) is refused: N_As needs it. abort is best effort where the stack has no call for it: the engine keeps one frame of an identifier in the port (spec.md 4.8, "Sender"), so an abort leaves at most one frame that may still go out, and the CRC trailer, whose nonces differ in the next session, makes that frame harmless. The port does not fix a bit rate by itself.

The three ports for a controller, in the order of work (all source only and never run, see the status table above):

| Port | What it sits on | What was looked at on this machine | What the rules of spec.md 4.8 need from it |
|---|---|---|---|
| TWAI on the ESP32-S3 (stacks/can/esp-idf) | ESP-IDF's driver (components/esp_driver_twai): twai_new_node_onchip with the pins, bit timing, fail_retry_cnt and tx_queue_depth; twai_node_enable and _disable; twai_node_transmit; callbacks on_tx_done, on_rx_done, on_state_change and on_error, all in an interrupt; twai_node_receive_from_isr, which may be called only inside on_rx_done; twai_node_config_mask_filter and twai_make_dual_filter; twai_node_recover | the headers of ESP-IDF 6.1.0 (esp_twai.h, esp_twai_types.h, esp_twai_onchip.h, hal/twai_types.h) and soc_caps.h of the ESP32-S3: one controller, one mask filter, no FD flag. So classic CAN only, and at most two exact 11-bit identifiers in hardware (the dual filter); more links need a mask and the software check. States have the counts 96 (warning), 128 and 256 | the callbacks fill the ring and signal; on_tx_done gives SENT (is_tx_success); on_state_change gives STATE; twai_node_transmit answers INVALID_STATE in bus-off. No call drops one queued frame: the nearest is twai_node_disable then twai_node_enable, and the header does not say what happens to queued frames, so abort is to be tried on a board. fail_retry_cnt -1 retries for ever, so N_As of the engine and not the hardware ends a frame. Manual recovery: twai_node_recover. enable_loopback in the node configuration gives a test of the engine on one board with two links on swapped identifiers and no second node, if the pins and the transceiver allow it (not tried). A CAN transceiver and termination are the board's, and none is known to be on the board of the test |
| Zephyr CAN (stacks/can/zephyr) | can_add_rx_filter (callback, one filter each), can_send with a callback, can_get_state, a state change callback (can_set_state_change_callback is deprecated in 4.5.1 for can_add_state_change_callback), can_recover, can_stop and can_start, can_get_capabilities with CAN_MODE_FD, can_set_bitrate | the headers of Zephyr 4.5.1 (include/zephyr/drivers/can.h) and the list of drivers in drivers/can: ESP32 TWAI, MCP2515 (SPI, classic) and MCP251xFD (SPI, FD), MCAN, FlexCAN, STM32 bxCAN and FDCAN and others, and can_native_linux (native_sim through a host SocketCAN interface, Linux only). From memory the nRF52840 of the DK has no CAN controller; an SPI controller (MCP2515) on a breakout would give it one (not tried) | the callback of can_send gives SENT; abort is can_stop then can_start (can.h: stop aborts pending transmissions, and start resets the error counters, so abort is never used to leave bus-off); can.h says that frames of one identifier may leave in another order, so no CAP_FIFO. CAN_STATE_ERROR_WARNING is mapped to ERROR_ACTIVE. Manual recovery is a build option of Zephyr (CONFIG_CAN_MANUAL_RECOVERY_MODE) |
| SocketCAN on Linux (stacks/can/socketcan; Go, C, and C++) | an AF_CAN socket of type SOCK_RAW with CAN_RAW, bound to an interface; read and write of can_frame (16 bytes) or canfd_frame (72 bytes, with CAN_RAW_FD_FRAMES); CAN_RAW_FILTER; CAN_RAW_ERR_FILTER for error frames; CAN_RAW_RECV_OWN_MSGS for the echo of a sent frame | no Linux header is on this machine (a Mac). In Go the module cache holds golang.org/x/sys v0.51.0, whose unix package for Linux has AF_CAN, SockaddrCAN, CAN_RAW_FILTER, _ERR_FILTER, _FD_FRAMES, _LOOPBACK and _RECV_OWN_MSGS, the CAN_ERR_ constants (BUSOFF, CRTL_RX_OVERFLOW, CRTL_TX_PASSIVE and others) and CAN_RAW_FILTER_MAX 512. Everything else here is from memory of the kernel's documentation | an error frame with CAN_ERR_BUSOFF is STATE bus-off; CAN_ERR_CRTL_RX_OVERFLOW is OVERRUN; the controller state also comes from netlink, which the port does not use. SENT is the own-message echo, with the confirmation flag in the message flags of recvmsg (from memory: to be checked on Linux, and whether a driver echoes at the end of the transmission or at once). abort cannot drop one frame of the interface queue (txqueuelen is short for CAN; from memory), so it is best effort, as the port rules say. Bus-off recovery is the interface's (restart-ms of ip link): CAP_AUTO_RECOVER when it is set, and otherwise outside Link; the port reports what it sees. The kernel sets the bit rate; the process needs no privilege to open the socket and needs one to configure the interface |
| the simulated bus (stacks/can/sim; tests only) | nothing: a model, in C for runtime-cpp, in Go for runtime-go, and in Kotlin only if a Kotlin driver is ever written | below | below |

The simulated bus. It is the main test of the binding, because it can do what a real bus does only by luck. A bus has n nodes, each an implementation of the port with a configurable queue; the time is virtual and given by the test (the same now_ms as every entry point), and the bus counts bits, so that the time of a unit can be compared with the table of times of spec.md 4.8 to one bit. The model has: arbitration (when the bus is idle the lowest identifier of the pending frames wins, an 11-bit identifier beats a 29-bit one with the same base, two nodes that send one identifier at once give a bit error for both: the deployment fault of 4.8); the ACK slot (a frame is acknowledged when at least one other node is active; a node alone gets no ACK, retries for ever until aborted, goes error passive at 128 error counts and not to bus-off for ACK errors alone: from memory of the CAN specification); the error counters and the four states with bus-off after 256 and automatic recovery after 128 times 11 recessive bits, or manual; per node a receive queue of q frames that overruns when full (OVERRUN); loss (drop the k-th frame of a node, all frames of an identifier for a time, the last CF of a unit, an FC); and corruption that the frame CRC does not see (a changed data byte, delivered as a good frame, the case (1) of spec.md 4.8) and a delayed copy of an old frame delivered after a session change. Cases:

| Case | What it shows |
|---|---|
| Units (packet and trailer) of 1, 7, 8, 62, 63, 244, 4095, 4096 and 65535 bytes fed to the engine, classic and FD, 11 and 29 bits | the frames on the bus are those of can.linkvec (when it exists) and the times are those of the table of times; the escape begins at a unit of 4096 |
| The silent peer at each stage: gone after the FF, after three CFs, before the last CF, before the FC; the FC dropped; the last CF dropped | N_Bs, N_Cr and the loss that ISO-TP cannot see; the counters; nothing delivered; the link repairs it by retransmission and the time to repair is read |
| A unit sent again while the receiver still waits for a CF of the failed one | the SF or FF restarts the reception: the unit arrives once (the rule where Zephyr's engine fails) |
| A receiver announces STmin 5 ms and BS 4 | the gaps on the bus are at least 5 ms, and the FC comes after every 4 CFs |
| A receive queue of 4 frames, STmin 0 and BS 0, a unit of 244 bytes | OVERRUN, the unit lost, and with BS 3 and STmin 1 ms it passes |
| A frame that passes the CRC with a changed byte in the third CF; an old unit delivered after a session loss | the CRC trailer finds both (CRC counted), nothing is delivered |
| This node goes bus-off in the middle of a call, then recovers (automatic, then manual with 1 s and 2 s) | transport down, UNAVAILABLE, no replay; a new nonce; the peer keeps its session until RETRIES or the new HELLO; the handler ran once or not at all (spec.md 7.6) |
| A node alone on the bus, then a second one joins | error passive, no bus-off, each HELLO a failed unit by N_As; the link opens when the peer comes |
| Three nodes: links A-B and A-C and frames between B and C; a node with one mask filter | each link sees only its frames; the software check does the rest; a node that sends the identifier of another link makes errors and is counted, no unit is delivered wrongly |
| A protected session (spec.md 10) on classic frames and on FD | an ACK takes six frames on classic and one on FD (spec.md 4.8, Security) |
| Frames filled to 8 bytes by another stack; an FD frame on a classic link; a remote frame | all joined; the FD frame ignored and counted; the remote frame ignored |
| A unit of 4095 bytes at 125 kbit/s with the default ack_timeout of 400 ms, and with 1500 ms | the first shows the duplicates that the SHOULD of 4.8 is about, and Link's drop rules handle them (STALE_SEQ, UNSOLICITED_ACK); the second none |

Go (runtime-go, a package link/can next to udp, serial and memory; runtime-go is not on this machine, so what follows is a plan from what the Go module cache and this design say). The engine, the router, the Connect and Use, and the simulated bus are plain Go with no build tag and run on any system; socketcan.go has the tag linux and uses golang.org/x/sys/unix (the module of the cache above), and a file for the other systems returns UNSUPPORTED from Connect and Use, as the Bluetooth stub does in C. What a Mac can do: build and run all of it but socketcan.go (the tests are the table above on the simulated bus), compile socketcan.go for Linux by cross-compiling (not tried), and run the vectors of can.linkvec once they exist. What a Mac cannot do: open a CAN socket (macOS has no AF_CAN and no virtual CAN interface; from memory), see an error frame, bus-off or an overrun of a real controller, learn how the kernel's queue and the echo of sent frames behave, or run a USB CAN adapter through SocketCAN. Ways to test the Linux port, for the owner to choose and none done: a Linux machine or a Linux virtual machine on the Mac with the vcan module (a virtual interface, two sockets on one interface give two nodes; it has no bit rate, no errors and no bus-off, so the simulated bus stays the test for those), a Linux host with a real adapter that appears as canN, or Zephyr's native_sim on such a Linux host. Whether the kernel of a container runtime on the Mac has the vcan module is not known. The C and Kotlin runs are not planned before the Go driver and the simulated bus pass; Kotlin has no driver planned (a phone has no CAN controller).

The board test (an ESP32-S3 with a CAN transceiver and a second node, or a CAN adapter on a computer) is a hardware test: it is not part of this plan, and whether the board of the owner has a transceiver is not known.

## 8. Checks behind the memory-safety claims
These are the checks that the runtimes are held to. The jobs that exist are the workflows of runtime-cpp
(.github/workflows: checks, sanitizers, fuzz, cross, cmake, host-tests); a check of this list with no job there has not
run. Nothing has run on hardware.

- Warnings as errors (-Wall -Wextra -Wpedantic -Wconversion -Wshadow), compiled as C11, C17, C23 and with the header
  included from C++. Backs: portable source, valid header.
- ASan and UBSan on every test; every spec vector runs under them. Backs: no write outside a buffer, no signed
  overflow, no misaligned access.
- libFuzzer targets for the packet decoder and for reassembly. Backs memory rule 6 (section 4): no wire length leads out
  of a buffer or into a long loop.
- clang-tidy (bugprone, cert, clang-analyzer) and the Clang static analyzer. Backs: no unchecked length and no
  undefined behaviour the tests miss.
- No-allocation link check: link the core with no malloc family available; any reference fails the build. Backs: no
  heap.
- This document adds: a stack check (-fstack-usage, no recursion) against the stack budget of spec.md section 13 (576 bytes on Cortex-M4); a size check on
  Cortex-M4 -Os against the budget in spec.md section 13, Limits and size budget (24,576 bytes of text); fuzz
  targets for the SETUP TLV parser and the stream frame decoder; sizeof and offsetof static assertions for every public
  struct on 32-bit and 64-bit; an ABI test that builds a caller against a frozen copy of the 1.0 header and runs it on
  the newest library (and the reverse); one run on a 32-bit target under the sanitizers.

## 9. Patterns reused from the existing runtimes
Paths are relative to the root of each repository: runtime-go and runtime-rs, both with a streams/ directory.

| Existing (Go / Rust) | Link | Deliberate difference, and why |
|---|---|---|
| Contract at the module root: streams/streams.go (Streams, Publisher, Subscriber, Manager) / streams/src/core/contract.rs | link/include/tpp/link.h and spec.md | The contract is a C header, the one thing every language binds to. Another language reads spec.md and the vectors instead of a trait. |
| Shared logic once: streams/core/ (envelope.go, headers.go, subject.go) / streams/src/provider/ | link/src/tpp/link/core/ (packet, fragments, session, calls) | Same idea. "core" means shared logic in Go and the contract in Rust; Link keeps the contract in link.h and the logic in core/. |
| One directory per backend: streams/mqtt/, streams/kafka/ / streams/src/drivers/mqtt/ | link/drivers/<name>/ | A transport is a few functions, not a client library. |
| The caller owns the client: streams/redis/redis.go Use(rdb) / streams/src/drivers/README.md, "Ownership" | Connect opens and owns, Use borrows (section 1.4); the caller owns memory and clock | Link goes further: it owns no memory, time or thread either. |
| Pay for what you pick: one Go package per backend / Cargo features in streams/Cargo.toml, default = [] | One build target per transport, no default | Same rule. On a device it is also a size rule. |
| Honest capabilities: streams/capabilities.go (Durable, Capability, Require), ErrUnsupported in streams/streams.go / StreamError::Unsupported in streams/src/error.rs | The six transport facts, UNSUPPORTED, WOULD_BLOCK | A missing fact is turned on by Link or reported; a full queue is an error, not a hidden buffer. |
| Typed over untyped: streams/typed.go (Typed[T]), streams/topic/ / streams/src/typed.rs, streams/src/topic.rs | Topic<T>, Method<Req, Rep>, generated code | A topic is a constexpr value with a numeric id, not a string looked up at run time. |
| Codec registry: streams/codec.go (Registry) / streams/src/codec.rs (Registry, Codec<T>) | None: a codec id is a number; the application or generated code encodes | No global registry and no heap. The handshake agrees the codec once per direction instead of naming it in every message. |
| Envelope: streams/core/envelope.go (0xB7 marker, codec name, message id) / streams/src/provider/envelope.rs | The packet (spec.md section 3, The packet); the stream frame is mapped at the gateway | That header is 38 bytes with a 26-character id and cannot fit a 20-byte packet. Before the mapping is normative the two decoders must agree (Go accepts an unknown codec, Rust refuses it). |
| Middleware and instrumentation: streams/middleware.go, streams/instrument.go / streams/src/middleware.rs, streams/src/instrument.rs | A counters struct, no hooks | A wrapper chain needs dynamic dispatch and allocation. Counters cost one struct; an application can wrap the C calls itself. |
| Options per driver: streams/mqtt/options.go / streams/src/drivers/mqtt/ | One config struct per transport | Same. Plain data with struct_size, so it can grow. |
| README, examples and tests per module; licence Apache-2.0 | The same, plus the shared vectors | Licence is OPEN (section 11). |

## 10. Why not CoAP
Not adopted. Sources: RFC 7252 (https://www.rfc-editor.org/rfc/rfc7252), RFC 7959
(https://www.rfc-editor.org/rfc/rfc7959) and the CoAP research note of 2026-12-26.

- Block-wise transfer needs about 27 bytes per datagram: the smallest block is 16 bytes, and the header, token, one
  Uri-Path, the Block1 option and the payload marker add 11 more (calculated from RFC 7252 section 3 and RFC 7959
  section 2.2). A default BLE packet is 20 bytes.
- No standard deadline and no standard cancel. An explicit cancel code exists only in an expired draft
  (https://www.ietf.org/archive/id/draft-hartke-core-coap-liveliness-00.txt); no deadline option was found in the RFCs
  read.
- Topics are URI paths; the publish-subscribe draft makes a topic a resource at a broker
  (https://datatracker.ietf.org/doc/draft-ietf-core-coap-pubsub/). A path costs bytes that a 1-to-2-byte id does not.
- The GATT binding is a working-group draft, -00 of 22 April 2026, that expired on 24 October 2026 with no -01 found
  (https://datatracker.ietf.org/doc/draft-ietf-core-coap-over-gatt/).
- No heap-free C implementation for a plain microcontroller was found (libcoap allocates by default; Zephyr's CoAP
  needs Zephyr), nor a Kotlin or Java library with a GATT transport.

The strongest argument against this decision. The API is resource-oriented and maps onto CoAP almost one to one. The
IETF working group took up CoAP over GATT in 2026, so the problem Link solves is being solved in the open, with
review, interoperability tests and tools that already read the protocol. An in-house protocol has none of that: a
small team must specify, fuzz, port and defend it for years, and every peer needs Link code instead of any CoAP
library. If the draft is revised and gains a 1-byte header, numeric aliases and a deadline, the case for Link gets
much weaker. Revisit when it moves.

How the call layer stays mappable at a gateway: call_id is a CoAP token (2 bytes); the status of a REPLY maps to a
response code by a fixed table (OK to 2.xx, client errors to 4.xx, server errors to 5.xx); a codec id maps to a
Content-Format number; an id maps to a URI path built from the resource pattern (spec.md section 9, Payload, codec ids,
names and schema; proposal 0024); best-effort publish maps to NON, and acknowledged publish and call to CON.
Fragmentation sits below the message layer, so a gateway reassembles and re-blocks. Deadline and cancel have no CoAP
equivalent and stay on the Link side of the gateway (a local timer and, for Observe, a deregistration). No call-layer
feature is added that cannot be described in these terms without losing its meaning.

## 11. Open decisions for the owner
| Decision | Now | Effect |
|---|---|---|
| C standard | C11 source that also compiles as C17 and C23; the library sets no -std flag (OPEN) | Needs _Alignas and _Static_assert, so C99-only compilers are out. Fixing one -std would force it on every user build. |
| C++ standard | C++20 for tpp/link.hpp (OPEN) | Concepts, std::span, designated initialisers. C++17 needs a span backport and a trait instead of a concept; some ESP-IDF and Arduino toolchains default lower and need a flag. |
| Names | C prefix tpp_link_ and TPP_LINK_; C++ namespace tpp::link; Kotlin packages dev.tpp.link and dev.tpp.android.bluetooth; Bazel module tpp_link (OPEN) | "link" alone collides with POSIX link(). The prefix is part of the ABI and cannot change inside a major version. Decide before the first release. |
| Licence | Apache-2.0, as runtime-go and runtime-rs (OPEN) | Permitted on a device; gives a patent grant. |
| nanopb options file | Written by hand for the generated example until buffers derives it (generator.md) (OPEN) | Outside this file; listed so the list is complete. |
| Tested frameworks | ESP-IDF, Arduino, PlatformIO, Zephyr, bare CMake (OPEN) | Promise only what has a CI job that builds the example. None is tested yet. Arduino forces sources under src/ (already the layout). |
| MQTT client for Kotlin | none chosen; none on this machine (section 7.3) (OPEN) | The library depends on none (a small interface that the application implements); the example needs one, and HiveMQ MQTT Client and Eclipse Paho Java (MQTTv5) are the two known by name. |
| CAN: the CRC trailer | always on, no option: the binding reports integrity false (spec.md 4.8) (OPEN) | Costs 4 bytes in each unit. The first draft had integrity true and no trailer; the case against it is that a frame that passes the frame CRC with a changed byte reaches a handler, and the trailer also stops a stale unit of an older session. The owner may still prefer the first draft. |
| CAN: Link's own ISO-TP engine | not the ISO-TP of Zephyr or Linux (spec.md 4.8) (OPEN) | One set of rules and tests on every platform; costs a small engine (one sender, one receiver, one buffer for each link). |
| CAN: the text of ISO 15765-2 | not read; the standard is not on this machine (spec.md 4.8, last paragraphs) (OPEN) | Several rules were written from the implementations on this machine and from memory; read the standard before the CAN binding is frozen. |
| MQTT on a broker that does not keep the order of a topic | not supported: ordered is true and there is no CRC (spec.md 4.7) (OPEN) | A clustered or bridged broker would need ordered false and the CRC trailer, a second mode that both ends must have alike. |

Choices made in this document that the owner should confirm: one memory block holds state and all slots; every entry
point takes now_ms and callbacks carry no clock; callbacks can run inside every entry point that takes now_ms (section
4, rule 5), and inside none of init, deinit and the get_ functions; handler results map to final ACK statuses; the
events CAN_SEND, CALL_CANCELLED and CALL_EXPIRED exist; a handshake restart takes its nonce from config.nonce or derives
it; the names digest table is read by pointer, not copied; wire_unit_size, get_state, get_peer_info and the pump helper
are additions; ping has no payload (the spec allows 0 to 8 bytes, ignored); the counters are one per drop reason of
spec.md section 3.6.
