// Package pb holds the payload types of the end-to-end test, written by hand: the generated code needs no .pb.go for them.
package pb

// PublishReadingRequest is a message of one int32, encoded by the JSON codec of the runtime.
type PublishReadingRequest struct{ Value int32 }

// RaiseAlarmRequest is a message of one int32, encoded by the JSON codec of the runtime.
type RaiseAlarmRequest struct{ Value int32 }

// ConfigureReportingRequest is a message of one int32, encoded by the JSON codec of the runtime.
type ConfigureReportingRequest struct{ Value int32 }

// ConfigureReportingResponse is a message of one int32, encoded by the JSON codec of the runtime.
type ConfigureReportingResponse struct{ Value int32 }

// WaitReadingRequest is a message of one int32, encoded by the JSON codec of the runtime.
type WaitReadingRequest struct{ Value int32 }

// WaitReadingResponse is a message of one int32, encoded by the JSON codec of the runtime.
type WaitReadingResponse struct{ Value int32 }

// ReplayReadingsRequest is a message of one int32, encoded by the JSON codec of the runtime.
type ReplayReadingsRequest struct{ Value int32 }

// ReplayReadingsResponse is a message of one int32, encoded by the JSON codec of the runtime.
type ReplayReadingsResponse struct{ Value int32 }

// UploadReadingsRequest is a message of one int32, encoded by the JSON codec of the runtime.
type UploadReadingsRequest struct{ Value int32 }

// UploadReadingsResponse is a message of one int32, encoded by the JSON codec of the runtime.
type UploadReadingsResponse struct{ Value int32 }

// ExchangeReadingsRequest is a message of one int32, encoded by the JSON codec of the runtime.
type ExchangeReadingsRequest struct{ Value int32 }

// ExchangeReadingsResponse is a message of one int32, encoded by the JSON codec of the runtime.
type ExchangeReadingsResponse struct{ Value int32 }

// ReportUptimeRequest is a message of one int32, encoded by the JSON codec of the runtime.
type ReportUptimeRequest struct{ Value int32 }

// ReportUptimeResponse is a message of one int32, encoded by the JSON codec of the runtime.
type ReportUptimeResponse struct{ Value int32 }

// PublishReadingResponse is the empty reply of the topic; no payload travels in it.
type PublishReadingResponse struct{}

// RaiseAlarmResponse is the empty reply of the acknowledged topic.
type RaiseAlarmResponse struct{}
