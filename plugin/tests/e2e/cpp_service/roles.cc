// What each role of the acme application (the starter and Device) can do, as the compiler sees it: the operations of its side compile, the operations of the other
// side do not exist. Compiled with -DROLE_DEVICE, -DROLE_HOST or -DROLE_BOTH against the headers the plugin wrote for that role (generator.md 12.4).
#include <cstdint>

#include "acme.table.hpp"
#include "acme/device/v1/Device.service.hpp"
#include "acme/thermo/v1/Thermometer.service.hpp"
#include "payload.hpp"

using namespace tpp::link;
namespace tl = acme::thermo::v1::link;
namespace dl = acme::device::v1::link;
using namespace acme::thermo::v1;

constexpr std::uint64_t kNow = 0;
inline constexpr auto on_reading = [](const PublishReadingRequest&) {};
inline constexpr auto serve_configure = [](const ConfigureReportingRequest&, Reply<ConfigureReportingResponse>) { return Status::Ok; };
inline constexpr auto on_configured = [](const Outcome<ConfigureReportingResponse>&) {};
inline constexpr auto serve_replay = [](Incoming<ReplayReadingsRequest>&, StreamReply<ReplayReadingsResponse>) { return Status::Ok; };
inline constexpr auto on_item = [](Incoming<ReplayReadingsResponse>&) { return Status::Ok; };
inline constexpr auto on_done = [](Rpc) {};

template <class P> concept Sends = requires(const P& p, const PublishReadingRequest& r) { p.Send(r, kNow); };
template <class P> concept Subscribes = requires(const P& p) { p.Subscribe(on_reading); };
template <class P> concept Serves = requires(const P& p) { p.Serve(serve_configure); };
template <class P> concept Calls = requires(const P& p, const ConfigureReportingRequest& r) { p.Call(r, on_configured, kNow); };
template <class P> concept ServesStream = requires(const P& p) { p.Serve(serve_replay); };
template <class P> concept CallsStream = requires(const P& p, const ReplayReadingsRequest& r) { p.Call(r, on_item, on_done, kNow); };

using TopicOf = decltype(tl::Thermometer::Use(std::declval<LinkBase&>(), tl::ThermometerCodecs{}).PublishReading());
using UnaryOf = decltype(tl::Thermometer::Use(std::declval<LinkBase&>(), tl::ThermometerCodecs{}).ConfigureReporting());
using StreamOf = decltype(tl::Thermometer::Use(std::declval<LinkBase&>(), tl::ThermometerCodecs{}).ReplayReadings());

#if defined(ROLE_DEVICE)
static_assert(Sends<TopicOf> && !Subscribes<TopicOf>);
static_assert(Serves<UnaryOf> && !Calls<UnaryOf>);
static_assert(ServesStream<StreamOf> && !CallsStream<StreamOf>);
static_assert(tl::Thermometer::kHandlersNeeded == 2 && dl::Device::kHandlersNeeded == 1 && acme_table::kHandlersNeeded == 3);
#elif defined(ROLE_HOST)
static_assert(Subscribes<TopicOf> && !Sends<TopicOf>);
static_assert(Calls<UnaryOf> && !Serves<UnaryOf>);
static_assert(CallsStream<StreamOf> && !ServesStream<StreamOf>);
static_assert(tl::Thermometer::kHandlersNeeded == 1 && dl::Device::kHandlersNeeded == 0 && acme_table::kHandlersNeeded == 1);
#elif defined(ROLE_BOTH)
static_assert(Sends<TopicOf> && Subscribes<TopicOf> && Serves<UnaryOf> && Calls<UnaryOf> && ServesStream<StreamOf> && CallsStream<StreamOf>);
static_assert(tl::Thermometer::kHandlersNeeded == 3 && dl::Device::kHandlersNeeded == 1 && acme_table::kHandlersNeeded == 4);
#else
#error "define ROLE_DEVICE, ROLE_HOST or ROLE_BOTH"
#endif

// The limits of the table are enough for each service and for the link, and too small for a link with one channel.
constexpr Limits kLimits{.max_packet = 244, .mtu = 244, .channels = acme_table::kChannelsNeeded, .max_message = 256, .rx_slots = 1,
                         .tx_slots = 2, .max_calls = 3, .handlers = acme_table::kHandlersNeeded, .stream_window = 2};
static_assert(acme_table::Fits(kLimits) && tl::Thermometer::Fits(kLimits) && dl::Device::Fits(kLimits));
static_assert(!tl::Thermometer::Fits(Limits{.channels = 1, .max_message = 256, .stream_window = 2}));
static_assert(tl::Thermometer::kMaxMessage == 30 && tl::Thermometer::kStreamWindowNeeded == 1 && dl::Device::kStreamWindowNeeded == 0 && tl::kReplayReadings.id == 34);
