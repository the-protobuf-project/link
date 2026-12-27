// Two services of one name in two packages (case two_services_two_packages: acme.a.v1.Thermometer and acme.b.v1.Thermometer) in ONE program, as the device and as
// the host, over the memory wire. The device headers are role=device, the host headers role=host with other namespaces and file names, and the foreign host headers are
// the package b alone, another table (its ids 32 to 34 are named acme.b.*, the device's acme.a.*). The device sits on end 0 of the wire, then on end 1.
#include <cstdio>
#include <type_traits>
#include <vector>

#include "acme/thermo_a.service.hpp"
#include "acme/thermo_b.service.hpp"
#include "hosts/thermo_a.service.hpp"
#include "hosts/thermo_b.service.hpp"
#include "solo/thermo_b.service.hpp"
#include "thermo.hpp"

using namespace svc_test;

constexpr auto kDevice = MakeLimits(link_table::kChannelsNeeded, link_table::kHandlersNeeded);
constexpr auto kHost = MakeLimits(host_table::kChannelsNeeded, host_table::kHandlersNeeded);
constexpr auto kSolo = MakeLimits(solo_table::kChannelsNeeded, solo_table::kHandlersNeeded);
static_assert(link_table::Fits(kDevice) && host_table::Fits(kHost) && solo_table::Fits(kSolo));
static_assert(link_table::kTableSize == host_table::kTableSize && link_table::kNamesDigest == host_table::kNamesDigest);
static_assert(link_table::kSchemaDigest == host_table::kSchemaDigest && link_table::kPrefixDigests == host_table::kPrefixDigests);
static_assert(link_table::kNamesDigest != solo_table::kNamesDigest && link_table::kTableSize == 6 && solo_table::kTableSize == 3);
// Both services of a package have a member of the same name, in two classes of two namespaces.
static_assert(acme::a::v1::link::Thermometer::kMaxMessage == 30 && acme::b::v1::link::Thermometer::kMaxMessage == 30);

/// A device with both Thermometers and a host with both of the same table, or (Wrong) a host of the package b alone.
template <bool Wrong>
struct Rig {
  memory::Wire<244> wire;  ///< The wire; before the nodes, which say goodbye over it when they end.
  Node<kDevice> device;
  std::conditional_t<Wrong, Node<kSolo>, Node<kHost>> host;
  ThermoDevice<acme::a::v1::link::Thermometer, MsgsA> a_d;
  ThermoDevice<acme::b::v1::link::Thermometer, MsgsB> b_d;
  ThermoHost<std::conditional_t<Wrong, solo::b::Thermometer, hosts::a::Thermometer>, std::conditional_t<Wrong, MsgsB, MsgsA>> a_h;
  ThermoHost<hosts::b::Thermometer, MsgsB> b_h;
  std::uint64_t now = 1000;  ///< The clock in milliseconds.
  /// Starts both sides, the device on end device_end of the wire.
  bool Start(int device_end) {
    memory::End mine = device_end == 0 ? wire.a() : wire.b(), theirs = device_end == 0 ? wire.b() : wire.a();
    const bool ok = wire.status().ok() && device.Start(mine, MakeConfig(link_table::kNames, link_table::kSchemaDigest)) && a_d.Start(device.conn()) && b_d.Start(device.conn());
    if constexpr (Wrong) return ok && host.Start(theirs, MakeConfig(solo_table::kNames, solo_table::kSchemaDigest)) && a_h.Start(host.conn());
    else return ok && host.Start(theirs, MakeConfig(host_table::kNames, host_table::kSchemaDigest)) && a_h.Start(host.conn()) && b_h.Start(host.conn());
  }
  /// Runs ms milliseconds, or until done().
  template <class F>
  bool Run(const F& done, int ms = 5000) {
    for (int i = 0; i < ms && !done(); ++i, ++now) {
      a_d.Tick(now);
      if constexpr (!Wrong) b_d.Tick(now);
      device.Tick(now);
      a_h.Tick(now, host.open());
      if constexpr (!Wrong) b_h.Tick(now, host.open());
      host.Tick(now);
    }
    return done();
  }
  /// Closes both ends before the wire goes.
  ~Rig() {
    host.Close();
    device.Close();
  }
};

#define CHECK(c)                                                    \
  do {                                                              \
    if (!(c)) {                                                     \
      std::printf("FAIL end %d, line %d: %s\n", end, __LINE__, #c);  \
      return 1;                                                     \
    }                                                               \
  } while (0)

/// Both services in both roles: each one's topic, call and stream, with the values of its own service, the session opened on six names.
static int Agree(int end) {
  Rig<false> r;
  CHECK(r.Start(end));
  CHECK(r.Run([&r] { return r.a_h.done() && r.b_h.done() && r.a_h.readings >= 2 && r.b_h.readings >= 2; }));
  CHECK(r.device.opens == 1 && r.host.opens == 1 && r.device.agreed == 6 && r.host.agreed == 6 && r.device.differs == 0 && r.host.differs == 0);
  CHECK(r.a_h.conf_value == 8 && r.b_h.conf_value == 8 && r.a_d.configured == 1 && r.b_d.configured == 1);
  const std::vector<std::int32_t> three{0, 1, 2};
  CHECK(r.a_h.replay_rpc == tpp::link::Rpc::Ok && r.a_h.items == three && r.b_h.replay_rpc == tpp::link::Rpc::Ok && r.b_h.items == three);
  CHECK(r.a_d.published >= 2 && r.b_d.published >= 2);
  std::printf("end %d: opened on %d names, a: %d readings, b: %d readings, both replays and calls done\n", end, r.host.agreed, r.a_h.readings, r.b_h.readings);
  return 0;
}

/// A host built from the package b alone: the names differ, the session opens with no usable id, and nothing of the services runs.
static int Refuse(int end) {
  Rig<true> r;
  CHECK(r.Start(end));
  CHECK(!r.Run([&r] { return r.a_h.done() && r.a_h.readings > 0; }, 600));
  CHECK(r.device.differs >= 1 && r.host.differs >= 1 && r.device.agreed == 0 && r.host.agreed == 0);
  CHECK(r.a_h.conf_status == tpp::link::Status::UnknownId && r.a_h.replay_status == tpp::link::Status::UnknownId);
  CHECK(r.a_d.configured == 0 && r.a_d.published == 0 && r.a_h.readings == 0);
  std::printf("end %d: names differ, agreed 0, calls answered UnknownId, no handler ran\n", end);
  return 0;
}

int main() {
  for (int end = 0; end < 2; ++end) {
    if (const int rc = Agree(end) + Refuse(end); rc != 0) return rc;
  }
  std::printf("cpp services two packages ok\n");
  return 0;
}
