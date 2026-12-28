//! The device and the host that protoc-gen-link wrote from one proto, each with its own role, over the memory transport of runtime-rs:
//! the payload types are written by hand (pb.rs) and the codec is a few lines (pb::Tiny).

mod checks;
mod device;
mod host;
mod more;
mod pb;
mod serve;

use link::core::Config;
use link::memory::{Wire, WireOptions};
use link::program::{Link, Stop, connect};
use pb::Tiny;
use std::sync::Arc;
use std::time::Duration;
use tokio::time::timeout;

/// How long a step of the test may take.
pub const T: Duration = Duration::from_secs(5);

/// The two ends of the link and the service objects of each.
pub struct Env {
    pub dev: Arc<dyn Link>,
    pub host: Arc<dyn Link>,
    pub dev_meter: device::meter_link::Meter<Tiny>,
    pub host_meter: host::meter_link::Meter<Tiny>,
    pub dev_device: device::device_link::Device<Tiny>,
    pub host_device: host::device_link::Device<Tiny>,
    /// What the replay handler saw when the host cancelled.
    pub ended: serve::Ended,
}

/// Waits until the session of a link is open.
async fn open(l: &Arc<dyn Link>) {
    timeout(T, l.wait_open()).await.expect("the session did not open").unwrap();
}

macro_rules! run {
    ($e:expr, $($f:ident => $name:expr),*) => {$(
        timeout(Duration::from_secs(20), checks::$f(&$e)).await.expect(concat!("timeout in ", $name));
        println!("ok {}", $name);
    )*};
}

#[tokio::main]
async fn main() {
    let wire = Wire::new(WireOptions::default());
    let dev = connect(wire.a(), device::acme_table::config(Config::default())).unwrap();
    let host = connect(wire.b(), host::acme_table::config(Config::default())).unwrap();
    (open(&dev).await, open(&host).await);
    let ended = serve::Ended::default();
    let e = Env {
        dev_meter: device::meter_link::Meter::using(&dev, Tiny),
        host_meter: host::meter_link::Meter::using(&host, Tiny),
        dev_device: device::device_link::Device::using(&dev, Tiny),
        host_device: host::device_link::Device::using(&host, Tiny),
        dev,
        host,
        ended,
    };
    let _stops: Vec<Stop> = serve::serve(&e, &e.ended);
    run!(e, table => "table", topic => "publish and subscribe", acknowledged => "acknowledged topic", call => "call and serve",
        status => "a status of the handler", server_stream => "server stream", client_stream => "client stream",
        bidi_stream => "bidi stream", deadline => "deadline", cancel => "cancel", two_services => "two services on one link");
    run!(e, table_mismatch => "a table that does not match");
    println!("all ok");
    drop(wire);
}
