// Two ends of the memory wire in one process, each with the generated service Pump (role=both, golden of the case cpp_stream): the device serves Push and Chat as the
// handlers of the test say, the host calls them. The clock is the test's: Step moves it a millisecond and pumps both links.
#pragma once
#include <cstdio>
#include <deque>
#include <optional>
#include <vector>

#include "acme/stream/v1/stream.service.hpp"
#include "link/drivers/memory/memory.hpp"

namespace pl = acme::stream::v1::link;
using namespace tpp::link;
using acme::stream::v1::Done;
using acme::stream::v1::Item;

/// The limits of both ends: the table's channels and handlers, a window of 2.
inline constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .channels = link_table::kChannelsNeeded, .max_message = 256, .rx_slots = 1,
                                .tx_slots = 2, .max_calls = 3, .handlers = link_table::kHandlersNeeded, .stream_window = 2};
static_assert(pl::Pump::Fits(kLimits) && link_table::Fits(kLimits));

#define CHECK(c)                                          \
  do {                                                    \
    if (!(c)) {                                           \
      std::printf("FAIL line %d: %s\n", __LINE__, #c);     \
      return 1;                                           \
    }                                                     \
  } while (0)

/// What the device saw and does: the items in order, the held (not yet consumed) request items, the echoes to send, and how its calls ended.
struct Device {
  enum Mode { Normal, Fail } mode = Normal;       ///< Fail: the device ends the call with InvalidArgument at the third item.
  std::vector<std::uint32_t> push, chat;          ///< The request items of Push and Chat, in order.
  std::uint32_t held = 0, held_call = 0;          ///< Request items that the handler kept: consumed every slow ms.
  std::uint64_t slow = 1;                         ///< The consumer is slow: it takes the kept items every slow ms.
  int ended = 0, would_block = 0;                 ///< Step::Ended seen; sends of the echoes that found no credit.
  Rpc ended_status = Rpc::Ok;                     ///< How the latest served call ended without the handler.
  std::optional<StreamReply<Item>> out;           ///< The right to answer the Chat.
  std::deque<std::uint32_t> echoes;               ///< The echoes that wait for credit.
  bool end_seen = false, active = false;          ///< The caller closed the request stream; a Chat is being served.
};

/// The two ends.
struct World {
  memory::Wire<244> wire;                         ///< The wire.
  Storage<kLimits> sd, sh;                        ///< The memory of the device and of the host.
  Connection dev, host;                           ///< The two links.
  std::optional<pl::Pump> d, h;                   ///< The service on each.
  Device dv;                                      ///< The device's state.
  std::uint64_t now = 1000;                       ///< The clock.
  /// Connects both ends and takes the service on each; false when any step failed.
  bool Start() {
    const Config cfg{.names = link_table::kNames, .schema_digest = link_table::kSchemaDigest, .codecs = {Codec::Protobuf}};
    auto a = memory::Connect(sd, wire.a(), cfg);
    auto b = memory::Connect(sh, wire.b(), cfg);
    if (!wire.status().ok() || !a || !b) return false;
    dev = a.value(), host = b.value();
    d.emplace(pl::Pump::Use(dev, pl::Pump::Codecs{})), h.emplace(pl::Pump::Use(host, pl::Pump::Codecs{}));
    return d->status() && h->status() && Serve();
  }
  /// The device's handlers of Push and Chat.
  bool Serve() {
    Device& v = dv;
    const Status p = d->Push().Serve([&v](Incoming<Item>& in, Reply<Done> reply) -> Status {
      if (in.step == Step::Item) {
        v.push.push_back(in.value->v), in.keep(), ++v.held, v.held_call = in.call_id;  // kept: taken by the slow consumer later
        if (v.mode == Device::Fail && v.push.size() == 3) (void)reply.fail(Rpc::InvalidArgument);
      } else if (in.step == Step::End) {
        return reply.ok(Done{static_cast<std::uint32_t>(v.push.size())});  // Busy or WouldBlock: the layer runs the step again
      } else if (in.step == Step::Ended) {
        ++v.ended, v.ended_status = in.status;
      }
      return Status::Ok;
    });
    const Status c = d->Chat().Serve([&v](Incoming<Item>& in, StreamReply<Item> out) -> Status {
      if (in.step == Step::Start) {
        v.out = out, v.echoes.clear(), v.end_seen = false, v.active = true, v.chat.clear();
      } else if (in.step == Step::Item) {
        v.chat.push_back(in.value->v);
        if (v.mode == Device::Fail && v.chat.size() == 3) return (void)out.fail(Rpc::InvalidArgument), v.active = false, Status::Ok;
        v.echoes.push_back(in.value->v * 2);
      } else if (in.step == Step::End) {
        v.end_seen = true;
      } else if (in.step == Step::Ended) {
        ++v.ended, v.ended_status = in.status, v.active = false;
      }
      return Status::Ok;
    });
    return p.ok() && c.ok();
  }
  /// One millisecond: the device takes what its slow consumer is due, sends the echoes as the credit allows, and both links are pumped.
  void Step() {
    ++now;
    if (dv.held != 0 && now % dv.slow == 0 && dev->consume(Side::Callee, dv.held_call, dv.held, now).ok()) dv.held = 0;
    while (dv.active && !dv.echoes.empty()) {
      const Status s = dv.out->send(Item{dv.echoes.front()});
      if (s == Status::WouldBlock) ++dv.would_block;
      if (!s.ok()) break;
      dv.echoes.pop_front();
    }
    if (dv.active && dv.end_seen && dv.echoes.empty() && dv.out->finish().ok()) dv.active = false;
    dev.pump(now), host.pump(now);
  }
  /// Steps until done() or ms have passed.
  template <class F>
  bool RunUntil(const F& done, std::uint32_t ms = 20000) {
    for (std::uint32_t i = 0; i < ms && !done(); ++i) Step();
    return done();
  }
  /// Closes both ends before the wire goes.
  ~World() { host.close(), dev.close(); }
};
