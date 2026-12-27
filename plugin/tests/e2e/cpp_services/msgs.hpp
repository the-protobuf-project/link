// The messages of the cases two_services_one_package and two_services_two_packages for the C++ service tests, by hand: every message is one int32 field v
// (field 1, a varint), which is all that the programs of these tests need. The service headers include the pb.h files of this folder, which include this one.
#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
#include <tpp/link.hpp>

/// Declares the message T of namespace NS.
#define MSG_DECLARE(NS, T) \
  namespace NS {           \
  struct T {               \
    std::int32_t v = 0;    \
  };                       \
  }
/// The five messages of a Thermometer (the topic reply is not a payload), for X = MSG_DECLARE or MSG_CODEC.
#define THERMO_MSGS(X, NS) \
  X(NS, PublishReadingRequest) X(NS, ConfigureReportingRequest) X(NS, ConfigureReportingResponse) X(NS, ReplayReadingsRequest) X(NS, ReplayReadingsResponse)

THERMO_MSGS(MSG_DECLARE, acme::thermo::v1)
THERMO_MSGS(MSG_DECLARE, acme::a::v1)
THERMO_MSGS(MSG_DECLARE, acme::b::v1)
MSG_DECLARE(acme::thermo::v1, ReportUptimeRequest)
MSG_DECLARE(acme::thermo::v1, ReportUptimeResponse)

/// The codec of a message with one varint field (small values only: 0 is the empty message).
template <class T>
struct VarintCodec {
  /// Encodes v into out.
  static tpp::link::Result<std::size_t> encode(const T& m, std::span<std::byte> out) {
    if (m.v == 0) return std::size_t{0};
    std::size_t n = 0;
    auto put = [&](unsigned b) { if (n < out.size()) out[n] = std::byte(b); ++n; };
    put(0x08);
    for (std::uint32_t x = static_cast<std::uint32_t>(m.v); ; x >>= 7) {
      put(x >= 0x80 ? (x | 0x80) & 0xff : x);
      if (x < 0x80) break;
    }
    return n <= out.size() ? tpp::link::Result<std::size_t>(n) : tpp::link::Result<std::size_t>(tpp::link::Status::BufferTooSmall);
  }
  /// Decodes a message: nothing, or the tag 0x08 and a varint.
  static tpp::link::Result<T> decode(std::span<const std::byte> in) {
    T m{};
    if (in.empty()) return m;
    if (in[0] != std::byte{0x08}) return tpp::link::Result<T>(tpp::link::Status::InvalidArgument);
    std::uint32_t x = 0;
    for (std::size_t i = 1, shift = 0; i < in.size() && shift < 32; ++i, shift += 7) {
      x |= static_cast<std::uint32_t>(in[i] & std::byte{0x7f}) << shift;
      if ((in[i] & std::byte{0x80}) == std::byte{0}) {
        m.v = static_cast<std::int32_t>(x);
        return m;
      }
    }
    return tpp::link::Result<T>(tpp::link::Status::InvalidArgument);
  }
};

/// Gives the message T of namespace NS the codec of the link.
#define MSG_CODEC(NS, T) \
  template <>            \
  struct tpp::link::CodecFor<NS::T> : VarintCodec<NS::T> {};
THERMO_MSGS(MSG_CODEC, acme::thermo::v1)
THERMO_MSGS(MSG_CODEC, acme::a::v1)
THERMO_MSGS(MSG_CODEC, acme::b::v1)
MSG_CODEC(acme::thermo::v1, ReportUptimeRequest)
MSG_CODEC(acme::thermo::v1, ReportUptimeResponse)

/// The message types of a Thermometer in namespace NS: what ThermoDevice and ThermoHost need.
#define THERMO_TRAITS(Name, NS)                          \
  struct Name {                                          \
    using Pub = NS::PublishReadingRequest;               \
    using CReq = NS::ConfigureReportingRequest;          \
    using CRes = NS::ConfigureReportingResponse;         \
    using RReq = NS::ReplayReadingsRequest;              \
    using RRes = NS::ReplayReadingsResponse;             \
  };
THERMO_TRAITS(MsgsThermo, acme::thermo::v1)
THERMO_TRAITS(MsgsA, acme::a::v1)
THERMO_TRAITS(MsgsB, acme::b::v1)
