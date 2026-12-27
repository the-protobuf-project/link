// The messages of the Pump service (acme.stream.v1) for C++ and their protobuf codecs, by hand: Item, Done and PullRequest are one uint32 in field 1 (v), so one
// codec serves all three. The interface is CodecFor<T> of generator.md 13.1; the largest encoding is 6 bytes.
#pragma once
#include <cstddef>
#include <cstdint>
#include <span>
#include <tpp/link.hpp>

namespace acme::stream::v1 {
/// One item of a stream.
struct Item { std::uint32_t v = 0; };
/// The count that Push answers.
struct Done { std::uint32_t v = 0; };
/// The request of Pull.
struct PullRequest { std::uint32_t v = 0; };
}  // namespace acme::stream::v1

/// The codec of a message that is one uint32 in field 1; zero is not written (proto3).
template <class T>
struct OneField {
  /// Encodes v into out; BufferTooSmall when it does not fit.
  static tpp::link::Result<std::size_t> encode(const T& m, std::span<std::byte> out) {
    std::size_t n = 0;
    std::uint32_t v = m.v;
    if (v == 0) return std::size_t{0};
    if (out.size() < 6) return tpp::link::Status(tpp::link::Status::BufferTooSmall);
    out[n++] = std::byte{0x08};
    do { out[n++] = std::byte(v | (v >= 0x80 ? 0x80u : 0u)); v >>= 7; } while (v != 0);
    return n;
  }
  /// Decodes a message; InvalidArgument for bad bytes.
  static tpp::link::Result<T> decode(std::span<const std::byte> in) {
    T m{};
    if (in.empty()) return m;
    if (in[0] != std::byte{0x08}) return tpp::link::Status(tpp::link::Status::InvalidArgument);
    std::uint32_t v = 0;
    std::size_t n = 1, s = 0;
    for (;; s += 7) {
      if (n >= in.size() || s > 28) return tpp::link::Status(tpp::link::Status::InvalidArgument);
      v |= (std::uint32_t(in[n]) & 0x7f) << s;
      if (!(std::uint32_t(in[n++]) & 0x80)) break;
    }
    if (n != in.size()) return tpp::link::Status(tpp::link::Status::InvalidArgument);
    m.v = v;
    return m;
  }
};
/// The codec of Item.
template <> struct tpp::link::CodecFor<acme::stream::v1::Item> : OneField<acme::stream::v1::Item> {};
/// The codec of Done.
template <> struct tpp::link::CodecFor<acme::stream::v1::Done> : OneField<acme::stream::v1::Done> {};
/// The codec of PullRequest.
template <> struct tpp::link::CodecFor<acme::stream::v1::PullRequest> : OneField<acme::stream::v1::PullRequest> {};
