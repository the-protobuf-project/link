// The two programs of generator.md 12.11 (the device and the host, link/tests/service of runtime-cpp) over its memory wire, compiled against the service headers that the
// plugin wrote (role=both): the same checks as the runtime's service_test, without a test framework. The device sits on end 0 of the wire, then on end 1.
#include <cstdio>

#include "rig.hpp"

namespace svc = tpp_test::svc;

#define CHECK(c)                                                  \
  do {                                                            \
    if (!(c)) {                                                   \
      std::printf("FAIL end %d, line %d: %s\n", end, __LINE__, #c); \
      return 1;                                                   \
    }                                                             \
  } while (0)

/// Runs the programs once and checks what the host and the device saw.
static int Run(int end) {
  svc::Rig r;
  CHECK(r.Start(end));
  r.device.Preload(8);  // more readings than the window of 2 items
  CHECK(r.RunUntil([&r] { return r.host.Done() && r.host.readings.size() >= 3; }));
  CHECK(r.host.calls[0].ok() && r.host.calls[2].ok());
  CHECK(r.host.opened == 4);  // the four names agreed
  CHECK(r.host.configured && r.device.interval_ms() == 1000U);
  CHECK(r.host.uptime_ms >= 1000U);
  CHECK(r.host.readings[0] == 2150);
  CHECK(r.host.calls[1].ok() && r.host.replay_status == tpp::link::Rpc::Ok);  // the reply stream ended Ok
  CHECK(r.host.old_readings.size() == 5U && r.device.replay_size == 5U && !r.device.replaying());
  std::printf("end %d: %zu readings, 5 replayed, interval %llu ms, uptime %llu ms\n", end, r.host.readings.size(),
              static_cast<unsigned long long>(r.device.interval_ms()), static_cast<unsigned long long>(r.host.uptime_ms));
  return 0;
}

int main() {
  for (int end = 0; end < 2; ++end) {
    if (const int rc = Run(end); rc != 0) return rc;
  }
  std::printf("cpp service e2e ok\n");
  return 0;
}
