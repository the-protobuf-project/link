// The two sides of a Thermometer (a topic, a call and a server stream) for the C++ service tests. S is the generated service class of the role, M the message types.
#pragma once
#include <optional>
#include <vector>

#include "node.hpp"

namespace svc_test {

/// The device side of a Thermometer: publishes a reading every 10 ms, answers ConfigureReporting with v + 1 and replays v items (0, 1, ...) on ReplayReadings.
template <class S, class M>
class ThermoDevice {
 public:
  /// Takes the service on conn and serves its two methods; false when any of it failed.
  bool Start(Connection& conn) {
    svc_.emplace(S::Use(conn, typename S::Codecs{}));
    if (!svc_->status()) return false;
    serve_conf = svc_->ConfigureReporting().Serve([this](const typename M::CReq& q, Reply<typename M::CRes> reply) -> Status {
      ++configured;
      return reply.ok(typename M::CRes{q.v + 1}) ? Status::Ok : Status::Busy;
    });
    serve_replay = svc_->ReplayReadings().Serve([this](Incoming<typename M::RReq>& in, StreamReply<typename M::RRes> out) -> Status {
      if (in.step == Step::Start) {
        if (replay_.active) return Status::Busy;
        replay_ = Replay{out, 0, in.value->v, true};
      } else if (in.step == Step::Failed || in.step == Step::Ended) {
        replay_.active = false;
      }
      return Status::Ok;
    });
    return serve_conf.ok() && serve_replay.ok();
  }
  /// One turn at time now: a reading when it is due, the replay as far as the credit goes.
  void Tick(std::uint64_t now) {
    if (now >= next_) {
      if (svc_->PublishReading().Send(typename M::Pub{static_cast<std::int32_t>(now % 100) + 1}, now)) ++published;
      next_ = now + 10;
    }
    if (!replay_.active) return;
    Status st = Status::Ok;
    if (replay_.at < replay_.end) {
      st = replay_.out.send(typename M::RRes{replay_.at});
      if (st) ++replay_.at;
    }
    if (st && replay_.at == replay_.end) st = replay_.out.finish();
    if (st == Status::NotFound || (st && replay_.at == replay_.end)) replay_.active = false;
  }
  Status serve_conf, serve_replay;  ///< The results of the two Serve calls.
  int published = 0;                ///< Readings that the link accepted.
  int configured = 0;               ///< Calls of ConfigureReporting that reached the handler.

 private:
  /// A replay in progress: the right to answer, the next item, the end and whether it is active.
  struct Replay {
    StreamReply<typename M::RRes> out{nullptr, 0};  ///< The right to answer.
    std::int32_t at = 0, end = 0;                    ///< The next item and the end.
    bool active = false;                             ///< True from the start step to the end of the call.
  };
  std::optional<S> svc_;     ///< The service on the link.
  Replay replay_;            ///< The replay in progress.
  std::uint64_t next_ = 0;   ///< The time of the next reading.
};

/// The host side of a Thermometer: subscribes to the readings, calls ConfigureReporting(7) and ReplayReadings(3) once the session is open.
template <class S, class M>
class ThermoHost {
 public:
  /// Takes the service on conn and subscribes; false when any of it failed.
  bool Start(Connection& conn) {
    svc_.emplace(S::Use(conn, typename S::Codecs{}));
    if (!svc_->status()) return false;
    subscribed = svc_->PublishReading().Subscribe([this](const typename M::Pub&) { ++readings; });
    return subscribed.ok();
  }
  /// One turn at time now: each call that is not issued yet, until it is issued or refused for good.
  void Tick(std::uint64_t now, bool open) {
    if (!open) return;
    if (!conf_issued_) {
      auto a = svc_->ConfigureReporting().Call(typename M::CReq{7},
          [this](const Outcome<typename M::CRes>& o) { conf_value = o.ok() ? o.value.v : -1, conf_done = true; }, now);
      conf_status = a.status();
      if (a) conf_call_ = std::move(a.value());
      conf_issued_ = a.ok() || a.status() != Status::WouldBlock;
      conf_done = conf_done || (!a && a.status() != Status::WouldBlock);
    }
    if (!replay_issued_) {
      auto b = svc_->ReplayReadings().Call(typename M::RReq{3},
          [this](Incoming<typename M::RRes>& in) -> Status { return items.push_back(in.value->v), Status::Ok; },
          [this](Rpc st) { replay_rpc = st, replay_done = true; }, now);
      replay_status = b.status();
      if (b) replay_call_ = std::move(b.value());
      replay_issued_ = b.ok() || b.status() != Status::WouldBlock;
      replay_done = replay_done || (!b && b.status() != Status::WouldBlock);
    }
  }
  /// True when both calls have ended.
  bool done() const { return conf_done && replay_done; }
  Status subscribed, conf_status, replay_status;  ///< The result of Subscribe and what the two calls answered when they were issued.
  int readings = 0;                               ///< Readings received.
  int conf_value = -2;                            ///< The v of the ConfigureReporting reply, -1 when it failed, -2 before it.
  bool conf_done = false, replay_done = false;    ///< The calls have ended.
  Rpc replay_rpc = Rpc::Unknown;                  ///< The status that ended the replay.
  std::vector<std::int32_t> items;                ///< The items of the replay, in order.

 private:
  std::optional<S> svc_;                  ///< The service on the link.
  bool conf_issued_ = false, replay_issued_ = false;  ///< The call was issued, or refused for good.
  tpp::link::Call conf_call_, replay_call_;  ///< A Call cancels its call when it is destroyed: keep both until done.
};

}  // namespace svc_test
