// The two sides of a service with one call (ReportUptime) for the C++ service tests. S is the generated service class of the role.
#pragma once
#include <optional>

#include "node.hpp"

namespace svc_test {

/// The device side of the Device service: answers ReportUptime with v = 99.
template <class S>
class UptimeDevice {
 public:
  /// Takes the service on conn and serves its method; false when it failed.
  bool Start(Connection& conn) {
    svc_.emplace(S::Use(conn, typename S::Codecs{}));
    if (!svc_->status()) return false;
    serve = svc_->ReportUptime().Serve([this](const acme::thermo::v1::ReportUptimeRequest&, Reply<acme::thermo::v1::ReportUptimeResponse> reply) -> Status {
      ++served;
      return reply.ok(acme::thermo::v1::ReportUptimeResponse{99}) ? Status::Ok : Status::Busy;
    });
    return serve.ok();
  }
  Status serve;     ///< The result of Serve.
  int served = 0;   ///< Calls that reached the handler.

 private:
  std::optional<S> svc_;  ///< The service on the link.
};

/// The host side of the Device service: calls ReportUptime once the session is open.
template <class S>
class UptimeHost {
 public:
  /// Takes the service on conn; false when it failed.
  bool Start(Connection& conn) {
    svc_.emplace(S::Use(conn, typename S::Codecs{}));
    return svc_->status().ok();
  }
  /// One turn at time now: the call, until it is issued or refused for good.
  void Tick(std::uint64_t now, bool open) {
    if (!open || issued_) return;
    auto c = svc_->ReportUptime().Call(acme::thermo::v1::ReportUptimeRequest{},
        [this](const Outcome<acme::thermo::v1::ReportUptimeResponse>& o) { value = o.ok() ? o.value.v : -1, done = true; }, now);
    status = c.status();
    if (c) call_ = std::move(c.value());
    issued_ = c.ok() || c.status() != Status::WouldBlock;
    done = done || (!c && c.status() != Status::WouldBlock);
  }
  Status status;       ///< What the call answered when it was issued.
  int value = -2;      ///< The v of the reply, -1 when the call failed, -2 before it.
  bool done = false;   ///< The call has ended.

 private:
  std::optional<S> svc_;     ///< The service on the link.
  bool issued_ = false;      ///< The call was issued, or refused for good.
  tpp::link::Call call_;     ///< A Call cancels its call when it is destroyed.
};

}  // namespace svc_test
