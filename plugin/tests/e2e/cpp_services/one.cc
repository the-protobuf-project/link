// Two services of one package (case two_services_one_package: Thermometer and Device of acme.thermo.v1) in ONE program, as the device and as the host, over the memory
// wire. The device headers are role=device, the host headers role=host with other namespaces and file names (so that both are included here), and the foreign host
// headers are the starter alone (Thermometer only), another table. The device sits on end 0 of the wire, then on end 1.
#include <cstdio>
#include <type_traits>
#include <vector>

#include "acme/thermo/v1/Device.service.hpp"
#include "acme/thermo/v1/Thermometer.service.hpp"
#include "hosts/device.service.hpp"
#include "hosts/thermometer.service.hpp"
#include "solo/thermometer.service.hpp"
#include "thermo.hpp"
#include "uptime.hpp"

using namespace svc_test;
namespace dev = acme::thermo::v1::link;

constexpr auto kDevice = MakeLimits(link_table::kChannelsNeeded, link_table::kHandlersNeeded);
constexpr auto kHost = MakeLimits(host_table::kChannelsNeeded, host_table::kHandlersNeeded);
constexpr auto kSolo = MakeLimits(solo_table::kChannelsNeeded, solo_table::kHandlersNeeded);
static_assert(link_table::Fits(kDevice) && host_table::Fits(kHost) && solo_table::Fits(kSolo));
// The tables of the device and of the host are equal: the count, both digests and every prefix digest. The starter alone is another table.
static_assert(link_table::kTableSize == host_table::kTableSize && link_table::kNamesDigest == host_table::kNamesDigest);
static_assert(link_table::kSchemaDigest == host_table::kSchemaDigest && link_table::kPrefixDigests == host_table::kPrefixDigests);
static_assert(link_table::kNamesDigest != solo_table::kNamesDigest && link_table::kTableSize == 4 && solo_table::kTableSize == 3);

/// A device with both services and a host with both services of the same table, or (Wrong) a host of the starter alone.
template <bool Wrong>
struct Rig {
  memory::Wire<244> wire;  ///< The wire; before the nodes, which say goodbye over it when they end.
  Node<kDevice> device;
  std::conditional_t<Wrong, Node<kSolo>, Node<kHost>> host;
  ThermoDevice<dev::Thermometer, MsgsThermo> thermo_d;
  UptimeDevice<dev::Device> uptime_d;
  ThermoHost<std::conditional_t<Wrong, solo::therm::Thermometer, hosts::therm::Thermometer>, MsgsThermo> thermo_h;
  UptimeHost<hosts::dev::Device> uptime_h;
  std::uint64_t now = 1000;  ///< The clock in milliseconds.
  /// Starts both sides, the device on end device_end of the wire.
  bool Start(int device_end) {
    const bool ok = wire.status().ok() && device.Start(device_end == 0 ? wire.a() : wire.b(), MakeConfig(link_table::kNames, link_table::kSchemaDigest));
    if constexpr (Wrong) {
      return ok && host.Start(device_end == 0 ? wire.b() : wire.a(), MakeConfig(solo_table::kNames, solo_table::kSchemaDigest)) && thermo_d.Start(device.conn()) && uptime_d.Start(device.conn()) &&
             thermo_h.Start(host.conn());
    } else {
      return ok && host.Start(device_end == 0 ? wire.b() : wire.a(), MakeConfig(host_table::kNames, host_table::kSchemaDigest)) && thermo_d.Start(device.conn()) && uptime_d.Start(device.conn()) &&
             thermo_h.Start(host.conn()) && uptime_h.Start(host.conn());
    }
  }
  /// Runs ms milliseconds, or until done().
  template <class F>
  bool Run(const F& done, int ms = 5000) {
    for (int i = 0; i < ms && !done(); ++i, ++now) {
      thermo_d.Tick(now);
      device.Tick(now);
      thermo_h.Tick(now, host.open());
      if constexpr (!Wrong) uptime_h.Tick(now, host.open());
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

#define CHECK(c)                                                          \
  do {                                                                    \
    if (!(c)) {                                                           \
      std::printf("FAIL end %d, line %d: %s\n", end, __LINE__, #c);        \
      return 1;                                                           \
    }                                                                     \
  } while (0)

/// Both services of the host called in both roles: every member of both services, the session opened on four names.
static int Agree(int end) {
  Rig<false> r;
  CHECK(r.Start(end));
  CHECK(r.Run([&r] { return r.thermo_h.done() && r.uptime_h.done && r.thermo_h.readings >= 2; }));
  CHECK(r.device.opens == 1 && r.host.opens == 1 && r.device.agreed == 4 && r.host.agreed == 4 && r.device.differs == 0 && r.host.differs == 0);
  CHECK(r.thermo_h.conf_value == 8 && r.thermo_d.configured == 1);  // the call of the first service, in both roles
  CHECK(r.uptime_h.value == 99 && r.uptime_d.served == 1);          // the call of the second service on the same link
  CHECK(r.thermo_h.replay_rpc == tpp::link::Rpc::Ok && r.thermo_h.items == std::vector<std::int32_t>({0, 1, 2}));
  CHECK(r.thermo_d.published >= 2 && r.thermo_h.readings >= 2);
  std::printf("end %d: opened on %d names, %d readings, replay of 3, both calls answered\n", end, r.host.agreed, r.thermo_h.readings);
  return 0;
}

/// A host built from the starter alone: the names differ, the session opens with no usable id, and nothing of the services runs.
static int Refuse(int end) {
  Rig<true> r;
  CHECK(r.Start(end));
  CHECK(!r.Run([&r] { return r.thermo_h.done() && r.thermo_h.readings > 0; }, 600));
  CHECK(r.device.differs >= 1 && r.host.differs >= 1 && r.device.agreed == 0 && r.host.agreed == 0);
  CHECK(r.thermo_h.conf_status == tpp::link::Status::UnknownId && r.thermo_h.replay_status == tpp::link::Status::UnknownId);
  CHECK(r.thermo_d.configured == 0 && r.thermo_d.published == 0 && r.thermo_h.readings == 0 && r.uptime_d.served == 0);
  std::printf("end %d: names differ, agreed 0, calls answered UnknownId, no handler ran\n", end);
  return 0;
}

int main() {
  for (int end = 0; end < 2; ++end) {
    if (const int rc = Agree(end) + Refuse(end); rc != 0) return rc;
  }
  std::printf("cpp services one package ok\n");
  return 0;
}
