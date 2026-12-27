// One side of the wire for the C++ service tests: the memory of a link, its connection and a count of the events that the application hook saw.
#pragma once
#include "link/drivers/memory/memory.hpp"
#include "msgs.hpp"

namespace svc_test {
using namespace tpp::link;

/// The limits of a side: the channels and handlers that the table of its services needs (kChannelsNeeded and kHandlersNeeded), a window of 2.
constexpr Limits MakeLimits(std::uint32_t channels, std::uint32_t handlers) {
  return Limits{.max_packet = 244, .mtu = 244, .channels = static_cast<decltype(Limits::channels)>(channels), .max_message = 256, .rx_slots = 1,
                .tx_slots = 2, .max_calls = 6, .handlers = static_cast<decltype(Limits::handlers)>(handlers), .stream_window = 2};
}

/// The Config of a side from the numbers of its table unit (kNames and kSchemaDigest).
inline Config MakeConfig(const Names& names, std::uint32_t schema_digest) {
  return Config{.names = names, .schema_digest = schema_digest, .codecs = {Codec::Protobuf}};
}

/// A link with its memory (Storage of limits L), on one end of a wire, and what its events told the application.
template <Limits L>
class Node {
 public:
  /// Connects over end (which it takes over) with config; false when that failed.
  bool Start(memory::End end, const Config& config) {
    auto made = memory::Connect(storage_, end, config);
    if (!made) return false;
    conn_ = made.value();
    conn_->on_event([this](const Event& e) {
      if (e.code == Ev::Open) ++opens, agreed = static_cast<int>(e.arg);
      if (e.code == Ev::NamesDiffer) ++differs;
      if (e.code == Ev::Lost) ++lost;
    });
    return true;
  }
  /// One turn of the link at time now.
  void Tick(std::uint64_t now) { conn_.pump(now); }
  /// Closes the link (the Connect owns the wire end).
  void Close() { conn_.close(); }
  /// The connection, for Use.
  Connection& conn() { return conn_; }
  /// True when the session is open.
  bool open() const { return conn_->state() == State::Open; }
  int opens = 0;    ///< Ev::Open events seen.
  int agreed = -1;  ///< The id count of the latest Ev::Open (0 when the names differ), -1 before it.
  int differs = 0;  ///< Ev::NamesDiffer events seen.
  int lost = 0;     ///< Ev::Lost events seen.

 private:
  Storage<L> storage_;  ///< All the memory: the link, its handlers, its calls.
  Connection conn_;     ///< The link of storage_.
};

}  // namespace svc_test
