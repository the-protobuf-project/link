package main

import (
	"context"

	"example.test/gen/pb"
	"github.com/the-protobuf-project/runtime-go/link"
)

// serve installs the handlers of the device, with the Serve of each member of its service objects.
func (e *env) serve() {
	m, d := e.devMeter, e.devDevice
	_, err := m.ConfigureReporting.Serve(func(_ context.Context, q *pb.ConfigureReportingRequest) (*pb.ConfigureReportingResponse, error) {
		if q.Value < 0 {
			return nil, &link.StatusError{Code: link.CodeFailedPrecondition}
		}
		return &pb.ConfigureReportingResponse{Value: q.Value * 2}, nil
	})
	must(err)
	_, err = m.WaitReading.Serve(func(ctx context.Context, _ *pb.WaitReadingRequest) (*pb.WaitReadingResponse, error) {
		<-ctx.Done()
		e.handlerEnds <- context.Cause(ctx)
		return nil, ctx.Err()
	})
	must(err)
	_, err = m.ReplayReadings.Serve(func(ctx context.Context, q *pb.ReplayReadingsRequest, out *link.Sender[*pb.ReplayReadingsResponse]) error {
		for i := int32(1); i <= q.Value; i++ {
			if err := out.Send(ctx, &pb.ReplayReadingsResponse{Value: i}); err != nil {
				return err
			}
		}
		return nil
	})
	must(err)
	_, err = m.UploadReadings.Serve(func(ctx context.Context, in *link.Receiver[*pb.UploadReadingsRequest]) (*pb.UploadReadingsResponse, error) {
		var sum int32
		for q, err := range in.All(ctx) {
			if err != nil {
				return nil, err
			}
			sum += q.Value
		}
		return &pb.UploadReadingsResponse{Value: sum}, nil
	})
	must(err)
	_, err = m.ExchangeReadings.Serve(func(ctx context.Context, in *link.Receiver[*pb.ExchangeReadingsRequest], out *link.Sender[*pb.ExchangeReadingsResponse]) error {
		for q, err := range in.All(ctx) {
			if err != nil {
				return err
			}
			if err := out.Send(ctx, &pb.ExchangeReadingsResponse{Value: q.Value * 10}); err != nil {
				return err
			}
		}
		return nil
	})
	must(err)
	_, err = d.ReportUptime.Serve(func(_ context.Context, q *pb.ReportUptimeRequest) (*pb.ReportUptimeResponse, error) {
		return &pb.ReportUptimeResponse{Value: q.Value + 1000}, nil
	})
	must(err)
}
