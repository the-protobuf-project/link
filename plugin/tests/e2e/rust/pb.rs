//! The payload types of the end-to-end test, written by hand where prost-build would put them (rust_crate is crate::pb), and the
//! codec for them: four bytes, the value as a little-endian integer.

use link::codec::{Codec, CodecError};

/// A payload that the test codec can carry.
pub trait Payload: Sized {
    /// The four bytes of the value.
    fn to_bytes(&self) -> Vec<u8>;
    /// The value of four bytes, or None.
    fn from_bytes(b: &[u8]) -> Option<Self>;
}

/// The codec of the test: protobuf's id, one four-byte payload for every type.
#[derive(Clone, Copy)]
pub struct Tiny;

impl<T: Payload + Send + Sync + 'static> Codec<T> for Tiny {
    fn id(&self) -> u8 {
        1
    }

    fn encode(&self, value: &T) -> Result<Vec<u8>, CodecError> {
        Ok(value.to_bytes())
    }

    fn decode(&self, bytes: &[u8]) -> Result<T, CodecError> {
        T::from_bytes(bytes).ok_or_else(|| CodecError(format!("{} bytes, not 4", bytes.len())))
    }
}

macro_rules! payloads {
    ($($name:ident),*) => {$(
        /// A message with one field.
        #[derive(Clone, Debug, PartialEq, Eq, Default)]
        pub struct $name {
            /// The value.
            pub value: i32,
        }

        impl $crate::pb::Payload for $name {
            fn to_bytes(&self) -> Vec<u8> {
                self.value.to_le_bytes().to_vec()
            }

            fn from_bytes(b: &[u8]) -> Option<Self> {
                Some(Self { value: i32::from_le_bytes(b.try_into().ok()?) })
            }
        }
    )*};
}

/// The packages of the proto, as modules.
pub mod acme {
    /// The package acme.meter.
    pub mod meter {
        /// The package acme.meter.v1.
        pub mod v1 {
            payloads!(
                PublishReadingRequest,
                RaiseAlarmRequest,
                ConfigureReportingRequest,
                ConfigureReportingResponse,
                WaitReadingRequest,
                WaitReadingResponse,
                ReplayReadingsRequest,
                ReplayReadingsResponse,
                UploadReadingsRequest,
                UploadReadingsResponse,
                ExchangeReadingsRequest,
                ExchangeReadingsResponse,
                ReportUptimeRequest,
                ReportUptimeResponse
            );
        }
    }
}
