//! The check of the table unit against a peer whose table is not the same, and against a link with no peer yet.

use crate::{Env, T, device, host};
use link::core::Config;
use link::error::Error;
use link::memory::{Wire, WireOptions};
use link::program::{LinkError, connect};
use tokio::time::timeout;

/// A host whose schema digest differs gets UNKNOWN_ID from check; a link whose peer never came gets NOT_OPEN.
pub async fn mismatch(_e: &Env) {
    let wire = Wire::new(WireOptions::default());
    let dev = connect(wire.a(), device::acme_table::config(Config::default())).unwrap();
    let mut other = host::acme_table::config(Config::default());
    other.schema_digest ^= 1;
    let host = connect(wire.b(), other).unwrap();
    timeout(T, dev.wait_open()).await.unwrap().unwrap();
    timeout(T, host.wait_open()).await.unwrap().unwrap();
    assert_eq!(device::acme_table::check(&*dev).await, Err(LinkError::Core(Error::UnknownId)));
    assert_eq!(host::acme_table::check(&*host).await, Err(LinkError::Core(Error::UnknownId)));
    let lonely = connect(Wire::new(WireOptions::default()).a(), device::acme_table::config(Config::default())).unwrap();
    assert_eq!(device::acme_table::check(&*lonely).await, Err(LinkError::Core(Error::NotOpen)));
}
