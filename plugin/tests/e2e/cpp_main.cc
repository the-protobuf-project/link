// End-to-end test of the generated C++: two Link objects over an in-memory pair. The device publishes a reading, the host
// calls SetInterval, and the retired id of the table is marked. Uses the stand-in nanopb header and hand-written CodecFor.
#include <cstdio>
#include <cstring>
#include <deque>
#include <vector>

#include "acme/thermo/v1/thermo.link.hpp"
#include "standin_codecs.h"

namespace tl = tpp::link;
namespace at = acme::thermo::v1;

template <>
struct tpp::link::CodecFor<at::Reading> {
  static Result<std::size_t> encode(const at::Reading& r, std::span<std::byte> out) {
    std::uint32_t n = 0;
    if (standin_reading_encode(&r, reinterpret_cast<std::uint8_t*>(out.data()), static_cast<std::uint32_t>(out.size()), &n) != 0) return Status::BufferTooSmall;
    return std::size_t{n};
  }
  static Result<at::Reading> decode(std::span<const std::byte> in) {
    at::Reading r{};
    if (standin_reading_decode(reinterpret_cast<const std::uint8_t*>(in.data()), static_cast<std::uint32_t>(in.size()), &r) != 0) return Status::InvalidArgument;
    return r;
  }
};
template <class M>
struct MsCodec {
  static tl::Result<std::size_t> encode(const M& m, std::span<std::byte> out) {
    std::uint32_t n = 0;
    if (standin_ms_encode(&m, reinterpret_cast<std::uint8_t*>(out.data()), static_cast<std::uint32_t>(out.size()), &n) != 0) return tl::Status::BufferTooSmall;
    return std::size_t{n};
  }
  static tl::Result<M> decode(std::span<const std::byte> in) {
    M m{};
    if (standin_ms_decode(reinterpret_cast<const std::uint8_t*>(in.data()), static_cast<std::uint32_t>(in.size()), &m) != 0) return tl::Status::InvalidArgument;
    return m;
  }
};
template <>
struct tpp::link::CodecFor<at::SetIntervalRequest> : MsCodec<at::SetIntervalRequest> {};
template <>
struct tpp::link::CodecFor<at::SetIntervalResponse> : MsCodec<at::SetIntervalResponse> {};

struct Wire {
  std::deque<std::vector<std::uint8_t>> q[2];
};
class Port {
 public:
  Port(Wire& w, int me) : w_(w), me_(me) {}
  tl::Facts facts() const { return {.mtu = 20, .boundaries = true, .integrity = true, .ordered = true, .reliable = true}; }
  tl::Status send(std::span<const std::byte> u) {
    const auto* p = reinterpret_cast<const std::uint8_t*>(u.data());
    w_.q[1 - me_].emplace_back(p, p + u.size());
    ++sent;
    return tl::Status::Ok;
  }
  tl::Result<std::size_t> receive(std::span<std::byte> b) {
    auto& q = w_.q[me_];
    if (q.empty()) return std::size_t{0};
    const std::size_t n = std::min(q.front().size(), b.size());
    std::memcpy(b.data(), q.front().data(), n);
    q.pop_front();
    return n;
  }
  bool connected() const { return true; }
  int sent = 0;

 private:
  Wire& w_;
  int me_;
};

struct Seen {
  int readings = 0, results = 0;
  at::Reading reading{};
  std::uint32_t served_ms = 0, result_ms = 0;
};
struct OnReading {
  Seen* s;
  void operator()(const at::Reading& r) const { s->reading = r, ++s->readings; }
};
struct OnServe {
  Seen* s;
  tl::Status operator()(const at::SetIntervalRequest& q, tl::Reply<at::SetIntervalResponse> reply) const {
    s->served_ms = q.ms;
    return reply.ok(at::SetIntervalResponse{q.ms}) ? tl::Status::Ok : tl::Status::Busy;
  }
};
struct OnResult {
  Seen* s;
  void operator()(const tl::Outcome<at::SetIntervalResponse>& o) const {
    if (o.ok()) s->result_ms = o.value.ms, ++s->results;
  }
};

namespace gen = acme::thermo::v1::link;
constexpr tl::Limits kLimits{.max_packet = 244, .mtu = 20, .channels = gen::kChannelsNeeded, .max_message = 256,
                             .rx_slots = 2, .tx_slots = 2, .max_calls = 2, .handlers = 4};

// The nonce source of the link: pump makes none up (a Config without one starts no handshake). A counter, as the runtime's own rig does; never 0.
static std::uint32_t counting_nonce() {
  static std::uint32_t n = 0x5eed0000u;
  return ++n;
}

static tl::Config cfg() {
  return tl::Config{.names = {.count = gen::kTableSize, .digest = gen::kNamesDigest, .prefix_digests = gen::kPrefixDigests.data()},
                    .schema_digest = gen::kSchemaDigest, .codecs = {tl::Codec::Protobuf}, .nonce = counting_nonce};
}

#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main() {
  Wire wire;
  Port ph(wire, 0), pd(wire, 1);
  tl::Link<kLimits> host(cfg(), ph.facts()), device(cfg(), pd.facts());
  std::uint64_t now = 1000;
  auto run = [&](int ms) {
    for (int i = 0; i < ms; ++i) {
      ++now;
      for (int k = 0; k < 4; ++k) host.pump(ph, now), device.pump(pd, now);
    }
  };
  Seen seen;
  CHECK(host.status() == tl::Status::Ok && device.status() == tl::Status::Ok);
  for (std::uint32_t id : gen::kRetired) CHECK(host.retire(id) == tl::Status::Ok && device.retire(id) == tl::Status::Ok);
  CHECK(host.on(gen::kReading, OnReading{&seen}) == tl::Status::Ok);
  CHECK(device.serve(gen::kSetInterval, OnServe{&seen}) == tl::Status::Ok);
  run(60);
  CHECK(host.state() == tl::State::Open && device.state() == tl::State::Open);

  CHECK(device.publish(gen::kReading, at::Reading{-215, 42}, now) == tl::Status::Ok);
  run(30);
  CHECK(seen.readings == 1 && seen.reading.centi_c == -215 && seen.reading.uptime_s == 42);

  auto c = host.call(gen::kSetInterval, at::SetIntervalRequest{1500}, static_cast<std::uint32_t>(gen::kSetIntervalDeadline.count()), OnResult{&seen}, now);
  CHECK(c.ok());
  run(60);
  CHECK(seen.served_ms == 1500 && seen.results == 1 && seen.result_ms == 1500);

  // The retired id 34 is refused on this side: nothing is sent.
  tl::Topic<at::Reading> removed{.id = 34, .channel = 1};
  CHECK(device.publish(removed, at::Reading{1, 1}, now) == tl::Status::UnknownId);
  std::printf("e2e cpp ok: reading %d/%u, interval %u, result %u, ids retired %zu\n", static_cast<int>(seen.reading.centi_c), seen.reading.uptime_s, seen.served_ms, seen.result_ms, gen::kRetired.size());
  return 0;
}
