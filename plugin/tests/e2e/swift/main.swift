// The host and the device of the starter, generated with role=host and role=device, over the memory driver of runtime-swift: a
// call, a server stream, a topic, and the refusal of a link that was not made with the table. The payload types and their codec
// are written by hand: the generated code needs no protobuf library.
import Foundation
import Link
import LinkMemory
import StarterDevice
import StarterHost

struct Reading: Sendable, Equatable { var centi: Int32, uptimeMs: Int64 }
struct Interval: Sendable, Equatable { var ms: Int64 }
struct Count: Sendable, Equatable { var count: Int32 }

/// A codec of fixed-width little-endian integers: the first value of a message is its first number.
struct Numbers<Value: Sendable>: PayloadCodec {
    let id = CodecID.protobuf
    let make: @Sendable ([Int64]) -> Value
    let split: @Sendable (Value) -> [Int64]
    func encode(_ value: Value) throws -> [UInt8] {
        split(value).flatMap { n in (0..<8).map { UInt8(truncatingIfNeeded: n >> ($0 * 8)) } }
    }
    func decode(_ bytes: [UInt8]) throws -> Value {
        guard bytes.count % 8 == 0 else { throw LinkError.decodeFailed("not whole numbers") }
        let numbers = stride(from: 0, to: bytes.count, by: 8).map { at in
            (0..<8).reduce(Int64(0)) { $0 | Int64(bytes[at + $1]) << ($1 * 8) }
        }
        return make(numbers)
    }
}

let readingCodec = Numbers<Reading>(make: { Reading(centi: Int32($0[0]), uptimeMs: $0[1]) }, split: { [Int64($0.centi), $0.uptimeMs] })
let intervalCodec = Numbers<Interval>(make: { Interval(ms: $0[0]) }, split: { [$0.ms] })
let countCodec = Numbers<Count>(make: { Count(count: Int32($0[0])) }, split: { [Int64($0.count)] })

/// Prints one line for a passed check and stops at the first failed one.
func check(_ name: String, _ ok: Bool) {
    guard ok else {
        print("FAILED \(name)")
        exit(1)
    }
    print("ok \(name)")
}

func run() async throws {
    let pair = MemoryPair()
    let hostLink = try await Memory.connect(pair.a, config: StarterHost.LinkTable.config())
    let deviceLink = try await Memory.connect(pair.b, config: StarterDevice.LinkTable.config())
    pair.up()
    try await hostLink.waitOpen()
    try await deviceLink.waitOpen()
    check("both ends open", await hostLink.state == deviceLink.state)

    let host = try StarterHost.ThermometerLink.use(hostLink, codecs: StarterHost.ThermometerLinkCodecs(
        publishReadingRequestCodec: readingCodec, configureReportingRequestCodec: intervalCodec,
        configureReportingResponseCodec: intervalCodec, replayReadingsRequestCodec: countCodec,
        replayReadingsResponseCodec: readingCodec))
    let device = try StarterDevice.ThermometerLink.use(deviceLink, codecs: StarterDevice.ThermometerLinkCodecs(
        publishReadingRequestCodec: readingCodec, configureReportingRequestCodec: intervalCodec,
        configureReportingResponseCodec: intervalCodec, replayReadingsRequestCodec: countCodec,
        replayReadingsResponseCodec: readingCodec))
    check("the ids of both roles agree", StarterHost.ThermometerLink.configureReportingID == StarterDevice.ThermometerLink.configureReportingID)

    _ = try await device.configureReporting.serve { request, _ in Interval(ms: request.ms * 2) }
    let reply = try await host.configureReporting(Interval(ms: 250), timeout: .seconds(5))
    check("a call", reply == Interval(ms: 500))

    _ = try await device.replayReadings.serve { request, replies, _ in
        for i in 0..<request.count { try await replies.send(Reading(centi: 2000 + i, uptimeMs: Int64(i) * 10)) }
    }
    var seen: [Reading] = []
    for try await reading in try await host.replayReadings(Count(count: 4)) { seen.append(reading) }
    check("a server stream", seen == (0..<4).map { Reading(centi: 2000 + Int32($0), uptimeMs: Int64($0) * 10) })

    let readings = try await host.publishReading.subscribe()
    try await device.publishReading(Reading(centi: 2150, uptimeMs: 7), acknowledged: true)
    var messages = readings.makeAsyncIterator()
    check("a topic", try await messages.next() == Reading(centi: 2150, uptimeMs: 7))

    let stranger = try await Memory.connect(MemoryPair().a, config: LinkConfig())
    do {
        _ = try StarterHost.ThermometerLink.use(stranger, codecs: StarterHost.ThermometerLinkCodecs(
            publishReadingRequestCodec: readingCodec, configureReportingRequestCodec: intervalCodec,
            configureReportingResponseCodec: intervalCodec, replayReadingsRequestCodec: countCodec,
            replayReadingsResponseCodec: readingCodec))
        check("a link of another table is refused", false)
    } catch {
        check("a link of another table is refused", error == .configuration("the link was not made with this table"))
    }
    for link in [hostLink, deviceLink, stranger] { await link.close() }
}

let watchdog = Task {
    try? await Task.sleep(for: .seconds(90))
    print("FAILED the run did not end in 90 s")
    exit(2)
}
do { try await run() } catch {
    print("FAILED \(error)")
    exit(1)
}
print("all ok")
exit(0)
