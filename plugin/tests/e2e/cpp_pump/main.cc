// The Push and the Chat of the generated C++ service (case cpp_stream) over the memory wire, host to device: the items both ways in order, credit with a slow
// consumer on each side, the final reply, a failure from each side. The two ends and the device's handlers are in world.hpp.
#include "world.hpp"

/// What the host saw of one call.
struct Seen {
  std::vector<std::uint32_t> items;               ///< The reply items, in order.
  std::uint32_t held = 0, call = 0;               ///< Reply items kept by the slow consumer of the host.
  bool done = false;                              ///< The call ended.
  Rpc status = Rpc::Unavailable;                  ///< How it ended.
  std::uint32_t count = 0;                        ///< The reply of Push.
};

/// Sends n items 1..n of a call as credit allows, closes the stream, and takes the held reply items slowly; true when the call is done and its items are all sent.
template <class C>
bool Drive(World& w, C& call, Seen& seen, std::uint32_t n, std::uint32_t& sent, std::uint32_t& blocked, bool& ended, bool close = true) {
  while (sent < n) {
    const Status s = call.send(Item{sent + 1}, w.now);
    if (s == Status::WouldBlock) ++blocked;
    if (!s.ok()) break;
    ++sent;
  }
  if (close && sent == n && !ended) ended = call.end(w.now).ok();
  if (seen.held != 0 && w.now % 7 == 0 && w.host->consume(Side::Caller, seen.call, seen.held, w.now).ok()) seen.held = 0;
  return seen.done;
}

/// Push: items to the device in order, a slow device consumer, the count as the reply.
static int PushRun(World& w, Device::Mode mode, Rpc want) {
  w.dv = Device{};
  w.dv.mode = mode, w.dv.slow = 5;
  Seen seen;
  auto r = w.h->Push().Call([&seen](const Outcome<Done>& o) { seen.done = true, seen.status = o.status, seen.count = o.value.v; }, w.now);
  CHECK(r.ok());
  RequestStreamCall<Item> call = std::move(r.value());
  std::uint32_t sent = 0, blocked = 0;
  bool ended = false;
  CHECK(w.RunUntil([&] { return Drive(w, call, seen, 6, sent, blocked, ended); }));
  CHECK(seen.status == want);
  if (want == Rpc::Ok) {
    CHECK(seen.count == 6 && w.dv.push.size() == 6);
    for (std::uint32_t i = 0; i < 6; ++i) CHECK(w.dv.push[i] == i + 1);  // in order
    CHECK(blocked > 0);                                                  // the window of 2 and a slow consumer held the host back
    CHECK(w.dv.ended == 0);                                              // the handler answered it: no Step::Ended
  } else {
    CHECK(w.dv.push.size() >= 3 && w.dv.push[0] == 1 && w.dv.push[1] == 2 && w.dv.push[2] == 3);
  }
  return 0;
}

/// Chat: items both ways in order, a slow consumer on the host, the final reply after the END.
static int ChatRun(World& w, Device::Mode mode, Rpc want) {
  w.dv = Device{};
  w.dv.mode = mode;
  Seen seen;
  std::uint32_t sent = 0, blocked = 0;
  bool ended = false;
  auto r = w.h->Chat().Call(
      [&](Incoming<Item>& in) -> Status {
        if (in.step != Step::Item) return Status::Ok;
        seen.items.push_back(in.value->v), in.keep(), ++seen.held, seen.call = in.call_id;  // taken by the slow consumer later
        return Status::Ok;
      },
      [&seen](Rpc status) { seen.done = true, seen.status = status; }, w.now);
  CHECK(r.ok());
  RequestStreamCall<Item> call = std::move(r.value());
  CHECK(w.RunUntil([&] { return Drive(w, call, seen, 8, sent, blocked, ended); }));
  CHECK(seen.status == want);
  if (want == Rpc::Ok) {
    CHECK(w.dv.chat.size() == 8 && seen.items.size() == 8);
    for (std::uint32_t i = 0; i < 8; ++i) CHECK(w.dv.chat[i] == i + 1 && seen.items[i] == (i + 1) * 2);  // both ways in order
    CHECK(blocked > 0 && w.dv.would_block > 0);  // credit on each side
    CHECK(w.dv.ended == 0);
  } else {
    CHECK(w.dv.chat.size() == 3);
  }
  return 0;
}

/// A host cancel reaches the served Push once, as Step::Ended with Rpc::Cancelled, and the next call is served.
static int CancelRun(World& w) {
  w.dv = Device{};
  w.dv.slow = 5;
  Seen seen;
  auto r = w.h->Push().Call([&seen](const Outcome<Done>& o) { seen.done = true, seen.status = o.status; }, w.now);
  CHECK(r.ok());
  RequestStreamCall<Item> call = std::move(r.value());
  std::uint32_t sent = 0, blocked = 0;
  bool ended = false;
  CHECK(w.RunUntil([&] { Drive(w, call, seen, 1, sent, blocked, ended, false); return sent == 1; }, 500));
  CHECK(w.RunUntil([&] { return w.dv.push.size() == 1; }, 500));
  call.cancel();
  CHECK(w.RunUntil([&] { return w.dv.ended != 0; }, 500));
  w.dv.mode = Device::Normal;
  for (int i = 0; i < 20; ++i) w.Step();
  CHECK(w.dv.ended == 1 && w.dv.ended_status == Rpc::Cancelled);
  return PushRun(w, Device::Normal, Rpc::Ok);
}

int main() {
  World w;
  CHECK(w.Start());
  CHECK(w.RunUntil([&] { return w.host->state() == State::Open && w.dev->state() == State::Open; }, 2000));
  if (PushRun(w, Device::Normal, Rpc::Ok) != 0) return 1;
  if (ChatRun(w, Device::Normal, Rpc::Ok) != 0) return 1;
  if (PushRun(w, Device::Fail, Rpc::InvalidArgument) != 0) return 1;
  if (ChatRun(w, Device::Fail, Rpc::InvalidArgument) != 0) return 1;
  if (CancelRun(w) != 0) return 1;
  std::printf("cpp pump e2e ok\n");
  return 0;
}
