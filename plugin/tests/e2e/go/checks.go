package main

import (
	"context"
	"errors"
	"io"
	"time"

	devlink "example.test/gen/device/link"
	devtable "example.test/gen/device/table"
	hostlink "example.test/gen/host/link"
	hosttable "example.test/gen/host/table"
	"example.test/gen/pb"

	"github.com/the-protobuf-project/runtime-go/link"
)

// checkTable: both ends use the whole table and the two roles write the same ids.
func checkTable(e *env) {
	must(devtable.Check(e.dev))
	must(hosttable.Check(e.host))
	check(devtable.NamesCount == hosttable.NamesCount && devtable.SchemaDigest == hosttable.SchemaDigest, "the tables differ")
	check(devlink.MeterPublishReadingID == hostlink.MeterPublishReadingID, "the ids of the roles differ")
	check(devlink.MeterConfigureReportingDeadline == hostlink.MeterConfigureReportingDeadline, "the deadlines of the roles differ")
}

// checkTopic: the device publishes, the host subscribes.
func checkTopic(e *env) {
	ctx, cancel := context.WithCancel(e.ctx)
	defer cancel()
	sub, err := e.hostMeter.PublishReading.Subscribe(ctx)
	must(err)
	must(e.devMeter.PublishReading.Publish(e.ctx, &pb.PublishReadingRequest{Value: 7}))
	check(recv(sub).Value == 7, "the reading is not 7")
}

// checkAcknowledged: the publish of an acknowledged topic returns when the peer took it.
func checkAcknowledged(e *env) {
	ctx, cancel := context.WithCancel(e.ctx)
	defer cancel()
	sub, err := e.hostMeter.RaiseAlarm.Subscribe(ctx)
	must(err)
	check(devlink.MeterRaiseAlarmAcknowledged, "the topic is not acknowledged")
	must(e.devMeter.RaiseAlarm.Publish(e.ctx, &pb.RaiseAlarmRequest{Value: 3}))
	check(recv(sub).Value == 3, "the alarm is not 3")
}

// checkCall: the host calls, the device serves.
func checkCall(e *env) {
	r, err := e.hostMeter.ConfigureReporting.Call(e.ctx, &pb.ConfigureReportingRequest{Value: 21})
	must(err)
	check(r.Value == 42, "the reply is %d", r.Value)
}

// checkStatus: a status of the handler reaches the caller with its code.
func checkStatus(e *env) {
	_, err := e.hostMeter.ConfigureReporting.Call(e.ctx, &pb.ConfigureReportingRequest{Value: -1})
	check(errors.Is(err, link.ErrFailedPrecondition), "the error is %v", err)
}

// checkServerStream: one request, five replies in order.
func checkServerStream(e *env) {
	s, err := e.hostMeter.ReplayReadings.Call(e.ctx, &pb.ReplayReadingsRequest{Value: 5})
	must(err)
	defer s.Close()
	var got []int32
	for r, err := range s.All(e.ctx) {
		must(err)
		got = append(got, r.Value)
	}
	check(len(got) == 5 && got[0] == 1 && got[4] == 5, "the replies are %v", got)
}

// checkClientStream: three requests, one reply.
func checkClientStream(e *env) {
	s, err := e.hostMeter.UploadReadings.Call(e.ctx)
	must(err)
	defer s.Close()
	for i := int32(1); i <= 3; i++ {
		must(s.Send(e.ctx, &pb.UploadReadingsRequest{Value: i}))
	}
	r, err := s.CloseAndRecv(e.ctx)
	must(err)
	check(r.Value == 6, "the sum is %d", r.Value)
}

// checkBidiStream: each request is answered, and the end of the requests ends the replies.
func checkBidiStream(e *env) {
	s, err := e.hostMeter.ExchangeReadings.Call(e.ctx)
	must(err)
	defer s.Close()
	for i := int32(1); i <= 3; i++ {
		must(s.Send(e.ctx, &pb.ExchangeReadingsRequest{Value: i}))
		r, err := s.Recv(e.ctx)
		must(err)
		check(r.Value == i*10, "the reply is %d", r.Value)
	}
	must(s.CloseSend(e.ctx))
	_, err = s.Recv(e.ctx)
	check(errors.Is(err, io.EOF), "the end is %v", err)
}

// checkDeadline: a call that the handler never answers ends with the deadline, on both ends.
func checkDeadline(e *env) {
	ctx, cancel := context.WithTimeout(e.ctx, 300*time.Millisecond)
	defer cancel()
	_, err := e.hostMeter.WaitReading.Call(ctx, &pb.WaitReadingRequest{})
	check(errors.Is(err, context.DeadlineExceeded), "the error is %v", err)
	check(errors.Is(recv(e.handlerEnds), context.DeadlineExceeded), "the handler was not ended by the deadline")
}

// checkCancel: the cancel of the caller reaches the handler as its context.
func checkCancel(e *env) {
	ctx, cancel := context.WithCancel(e.ctx)
	time.AfterFunc(100*time.Millisecond, cancel)
	_, err := e.hostMeter.WaitReading.Call(ctx, &pb.WaitReadingRequest{})
	check(errors.Is(err, context.Canceled), "the error is %v", err)
	check(errors.Is(recv(e.handlerEnds), context.Canceled), "the handler was not ended by the cancel")
}

// checkTwoServices: a second service on the same link, with ids of its own.
func checkTwoServices(e *env) {
	check(devlink.DeviceReportUptimeID != devlink.MeterWaitReadingID, "the ids meet")
	r, err := e.hostDevice.ReportUptime.Call(e.ctx, &pb.ReportUptimeRequest{Value: 5})
	must(err)
	check(r.Value == 1005, "the reply is %d", r.Value)
}
