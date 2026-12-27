//! The checks: each runs one shape of method between the host's service objects and the device's, over the one link.

use crate::pb::acme::meter::v1::*;
use crate::{Env, T, device, host};
use link::error::Status;
use link::program::LinkError;
use std::time::Duration;
use tokio::time::{sleep, timeout};

/// The table unit says the same of both ends and the check of an open session passes.
pub async fn table(e: &Env) {
    device::acme_table::check(&*e.dev).await.unwrap();
    host::acme_table::check(&*e.host).await.unwrap();
    assert_eq!(device::acme_table::NAMES_DIGESTS, host::acme_table::NAMES_DIGESTS);
    assert_eq!(device::acme_table::SCHEMA_DIGEST, host::acme_table::SCHEMA_DIGEST);
    assert_eq!(device::meter_link::PUBLISH_READING_ID, host::meter_link::PUBLISH_READING_ID);
    assert_eq!(device::device_link::REPORT_UPTIME_ID, host::device_link::REPORT_UPTIME_ID);
    assert_eq!(host::meter_link::WAIT_READING_DEADLINE, Duration::from_millis(400));
    assert!(host::meter_link::RAISE_ALARM_TOPIC.acknowledged && !host::meter_link::PUBLISH_READING_TOPIC.acknowledged);
}

/// A best-effort topic: the device publishes, the host's subscription decodes.
pub async fn topic(e: &Env) {
    let mut sub = e.host_meter.publish_reading.subscribe().unwrap();
    e.dev_meter.publish_reading.publish(&PublishReadingRequest { value: 7 }).await.unwrap();
    let got = timeout(T, sub.next()).await.unwrap().unwrap();
    assert_eq!((got.value.value, got.id), (7, host::meter_link::PUBLISH_READING_ID));
}

/// An acknowledged topic: the publish returns when the host has taken it.
pub async fn acknowledged(e: &Env) {
    let mut sub = e.host_meter.raise_alarm.subscribe().unwrap();
    e.dev_meter.raise_alarm.publish(&RaiseAlarmRequest { value: 9 }).await.unwrap();
    assert_eq!(timeout(T, sub.next()).await.unwrap().unwrap().value.value, 9);
}

/// A call: the host calls, the device's handler answers.
pub async fn call(e: &Env) {
    let r = e.host_meter.configure_reporting.call(&ConfigureReportingRequest { value: 41 }).await.unwrap();
    assert_eq!(r.value, 42);
}

/// A handler that answers a status: the caller gets it as the final status of the call.
pub async fn status(e: &Env) {
    let r = e.host_meter.configure_reporting.call(&ConfigureReportingRequest { value: 0 }).await;
    assert_eq!(r.unwrap_err(), LinkError::Status(Status::NOT_FOUND));
    // A second serve of the same method is refused by the runtime.
    let again = e.dev_meter.configure_reporting.serve(|_q: ConfigureReportingRequest| async { Ok(ConfigureReportingResponse::default()) });
    assert_eq!(again.err(), Some(LinkError::AlreadyServed));
}

/// A server stream: the replies arrive in order and the stream ends with None.
pub async fn server_stream(e: &Env) {
    let s = e.host_meter.replay_readings.call(&ReplayReadingsRequest { value: 10 }).await.unwrap();
    let mut got = vec![];
    while let Some(r) = timeout(T, s.recv()).await.unwrap().unwrap() {
        got.push(r.value);
    }
    assert_eq!(got, (0..10).collect::<Vec<_>>());
}

/// A client stream: the host sends the requests and closes, the device answers with their sum.
pub async fn client_stream(e: &Env) {
    let s = e.host_meter.upload_readings.call().await.unwrap();
    for v in [1, 2, 3, 4] {
        s.send(&UploadReadingsRequest { value: v }).await.unwrap();
    }
    assert_eq!(timeout(T, s.close_and_recv()).await.unwrap().unwrap().value, 10);
}

/// A bidi stream: each request is answered with its double, then the host ends its side.
pub async fn bidi_stream(e: &Env) {
    let s = e.host_meter.exchange_readings.call().await.unwrap();
    for v in [5, 6] {
        s.send(&ExchangeReadingsRequest { value: v }).await.unwrap();
        assert_eq!(timeout(T, s.recv()).await.unwrap().unwrap().unwrap().value, v * 2);
    }
    s.close_send().await.unwrap();
    assert!(timeout(T, s.recv()).await.unwrap().unwrap().is_none());
}

/// The deadline of the method (400 ms in the table): the handler never answers, the call ends DEADLINE_EXCEEDED.
pub async fn deadline(e: &Env) {
    let r = e.host_meter.wait_reading.call(&WaitReadingRequest { value: 1 }).await;
    assert_eq!(r.unwrap_err(), LinkError::Status(Status::DEADLINE_EXCEEDED));
}

/// Cancel: a call future that is dropped frees the channel and the link goes on; a stream that is closed ends the call on the
/// device too, with the status CANCELLED.
pub async fn cancel(e: &Env) {
    let r = timeout(Duration::from_millis(100), e.host_meter.wait_reading.call(&WaitReadingRequest { value: 2 })).await;
    assert!(r.is_err(), "the call must still be waiting");
    let r = e.host_meter.configure_reporting.call(&ConfigureReportingRequest { value: 5 }).await;
    assert_eq!(r.unwrap().value, 6);
    let s = e.host_meter.replay_readings.call(&ReplayReadingsRequest { value: 1_000_000 }).await.unwrap();
    assert_eq!(timeout(T, s.recv()).await.unwrap().unwrap().unwrap().value, 0);
    s.close();
    for _ in 0..50 {
        if !e.ended.lock().unwrap().is_empty() {
            break;
        }
        sleep(Duration::from_millis(100)).await;
    }
    assert_eq!(e.ended.lock().unwrap().first().map(String::as_str), Some("link: call ended with status 1"));
}

/// Two services on one link: a call of each at the same time.
pub async fn two_services(e: &Env) {
    let (a, b) = tokio::join!(
        e.host_device.report_uptime.call(&ReportUptimeRequest { value: 1 }),
        e.host_meter.configure_reporting.call(&ConfigureReportingRequest { value: 1 })
    );
    assert_eq!((a.unwrap().value, b.unwrap().value), (101, 2));
}

/// A table that the peer does not have: the check of the other end says UNKNOWN_ID, and before the session is open it says NOT_OPEN.
pub async fn table_mismatch(e: &Env) {
    crate::more::mismatch(e).await;
}
