// Command e2e runs the device and the host that protoc-gen-link wrote from one proto, each with its own role, over the memory
// transport of runtime-go: the payload types are written by hand (package pb) and the codec is the JSON codec of the runtime.
package main

import (
	"context"
	"fmt"
	"log"
	"time"

	devlink "example.test/gen/device/link"
	devtable "example.test/gen/device/table"
	hostlink "example.test/gen/host/link"
	hosttable "example.test/gen/host/table"

	"github.com/the-protobuf-project/runtime-go/link"
	"github.com/the-protobuf-project/runtime-go/link/memory"
)

// env is the two ends of the link and the service objects of each.
type env struct {
	ctx         context.Context
	dev, host   link.Link
	devMeter    *devlink.Meter
	hostMeter   *hostlink.Meter
	devDevice   *devlink.Device
	hostDevice  *hostlink.Device
	handlerEnds chan error
}

func main() {
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	w := memory.NewWire()
	defer w.Close()
	base := link.NewConfig(link.WithCodecs(link.JSON))
	dc, hc := devtable.Config(base), hosttable.Config(base)
	// The JSON of a message is longer than its protobuf size, which is what the table counts.
	dc.MaxMessage, hc.MaxMessage = 256, 256
	dev, err := memory.Use(w.A(), dc)
	must(err)
	defer dev.Close()
	host, err := memory.Use(w.B(), hc)
	must(err)
	defer host.Close()
	must(dev.WaitOpen(ctx))
	must(host.WaitOpen(ctx))
	e := &env{ctx: ctx, dev: dev, host: host, handlerEnds: make(chan error, 4)}
	e.devMeter, e.hostMeter = devlink.UseMeter(dev), hostlink.UseMeter(host)
	e.devDevice, e.hostDevice = devlink.UseDevice(dev), hostlink.UseDevice(host)
	e.serve()
	for _, c := range []struct {
		name string
		run  func(*env)
	}{
		{"table", checkTable},
		{"publish and subscribe", checkTopic},
		{"acknowledged topic", checkAcknowledged},
		{"call and serve", checkCall},
		{"a status of the handler", checkStatus},
		{"server stream", checkServerStream},
		{"client stream", checkClientStream},
		{"bidi stream", checkBidiStream},
		{"deadline", checkDeadline},
		{"cancel", checkCancel},
		{"two services on one link", checkTwoServices},
	} {
		c.run(e)
		fmt.Println("ok", c.name)
	}
	fmt.Println("all ok")
}

// must stops the program on an error.
func must(err error) {
	if err != nil {
		log.Fatalf("e2e: %v", err)
	}
}

// check stops the program when ok is false.
func check(ok bool, format string, args ...any) {
	if !ok {
		log.Fatalf("e2e: "+format, args...)
	}
}

// recv takes the next value of ch, or stops the program after five seconds.
func recv[T any](ch <-chan T) T {
	select {
	case v, ok := <-ch:
		check(ok, "the channel closed")
		return v
	case <-time.After(5 * time.Second):
		log.Fatal("e2e: nothing arrived in 5 seconds")
	}
	panic("unreachable")
}
