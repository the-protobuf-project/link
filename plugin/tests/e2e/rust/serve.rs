//! The handlers of the device: what the host's calls reach.

use crate::Env;
use crate::pb::acme::meter::v1::*;
use link::error::Status;
use link::program::Stop;
use std::sync::{Arc, Mutex};
use std::time::Duration;

/// What the device's handlers saw end: the errors of a call that the host cancelled.
pub type Ended = Arc<Mutex<Vec<String>>>;

/// Installs every handler on the device's service objects and returns what keeps them alive.
pub fn serve(e: &Env, ended: &Ended) -> Vec<Stop> {
    let (m, d) = (&e.dev_meter, &e.dev_device);
    let mut v = vec![];
    v.push(
        m.configure_reporting
            .serve(|q: ConfigureReportingRequest| async move {
                if q.value == 0 { Err(Status::NOT_FOUND) } else { Ok(ConfigureReportingResponse { value: q.value + 1 }) }
            })
            .unwrap(),
    );
    v.push(
        m.wait_reading
            .serve(|_q: WaitReadingRequest| async move {
                tokio::time::sleep(Duration::from_secs(3600)).await;
                Ok(WaitReadingResponse { value: 0 })
            })
            .unwrap(),
    );
    let ended = ended.clone();
    v.push(
        m.replay_readings
            .serve(move |q: ReplayReadingsRequest, out| {
                let ended = ended.clone();
                async move {
                    for i in 0..q.value {
                        if let Err(err) = out.send(&ReplayReadingsResponse { value: i }).await {
                            ended.lock().unwrap().push(err.to_string());
                            return Err(Status::from(err));
                        }
                    }
                    Ok(())
                }
            })
            .unwrap(),
    );
    v.push(
        m.upload_readings
            .serve(|rx| async move {
                let mut sum = 0;
                while let Some(q) = rx.recv().await.map_err(Status::from)? {
                    sum += q.value;
                }
                Ok(UploadReadingsResponse { value: sum })
            })
            .unwrap(),
    );
    v.push(
        m.exchange_readings
            .serve(|rx, tx| async move {
                while let Some(q) = rx.recv().await.map_err(Status::from)? {
                    tx.send(&ExchangeReadingsResponse { value: q.value * 2 }).await.map_err(Status::from)?;
                }
                Ok(())
            })
            .unwrap(),
    );
    v.push(d.report_uptime.serve(|q: ReportUptimeRequest| async move { Ok(ReportUptimeResponse { value: q.value + 100 }) }).unwrap());
    v
}
