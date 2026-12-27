/* Round trip of acme.thermo.v1.PublishReadingRequest with every bounded field at its bound, and of ReplayReadingsRequest. The macros
   are the NAME_MAX_SIZE of the plugin (the test passes them with -D). */
#include <stdio.h>
#include <string.h>
#include <pb_decode.h>
#include <pb_encode.h>
#include "acme/thermo/v1/thermo.pb.h"

#define CHECK(c) do { if (!(c)) { fprintf(stderr, "line %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main(void) {
  static uint8_t buf[MAX_PUBLISH_READING];
  acme_thermo_v1_PublishReadingRequest in = acme_thermo_v1_PublishReadingRequest_init_zero;
  acme_thermo_v1_PublishReadingRequest out = acme_thermo_v1_PublishReadingRequest_init_zero;
  acme_thermo_v1_ReplayReadingsRequest rin = acme_thermo_v1_ReplayReadingsRequest_init_zero;
  pb_ostream_t w = pb_ostream_from_buffer(buf, sizeof buf);
  pb_ostream_t small;
  pb_istream_t r;
  size_t n;
  in.has_reading = true;
  in.reading.centi_celsius = 15000;      /* the buf.validate maximum */
  in.reading.has_uptime = true;
  in.reading.uptime.seconds = -1;        /* a Duration has no bound: ten bytes each */
  in.reading.uptime.nanos = -1;
  CHECK(pb_encode(&w, &acme_thermo_v1_PublishReadingRequest_msg, &in));
  n = w.bytes_written;
  CHECK(n == MAX_PUBLISH_READING);
  small = pb_ostream_from_buffer(buf, n - 1);
  CHECK(!pb_encode(&small, &acme_thermo_v1_PublishReadingRequest_msg, &in));
  r = pb_istream_from_buffer(buf, n);
  CHECK(pb_decode(&r, &acme_thermo_v1_PublishReadingRequest_msg, &out));
  CHECK(out.reading.centi_celsius == 15000 && out.reading.uptime.seconds == -1 && out.reading.uptime.nanos == -1);
  rin.count = 60;                        /* the buf.validate maximum: two bytes, nanopb's size says eleven */
  w = pb_ostream_from_buffer(buf, sizeof buf);
  CHECK(pb_encode(&w, &acme_thermo_v1_ReplayReadingsRequest_msg, &rin));
  CHECK(w.bytes_written == MAX_REPLAY_REQUEST);
  printf("starter: %u bytes written, bound %u\n", (unsigned)n, (unsigned)MAX_PUBLISH_READING);
  return 0;
}
