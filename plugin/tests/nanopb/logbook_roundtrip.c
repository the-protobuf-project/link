/* Round trip of acme.logbook.v1.PublishEntryRequest with every bounded field full, through nanopb structs made with the options file
   of the plugin. MAX_PUBLISH_ENTRY is the NAME_MAX_SIZE of the plugin (the test passes it with -D). */
#include <stdio.h>
#include <string.h>
#include <pb_decode.h>
#include <pb_encode.h>
#include "acme/logbook/v1/logbook.pb.h"

#define CHECK(c) do { if (!(c)) { fprintf(stderr, "line %d: %s\n", __LINE__, #c); return 1; } } while (0)

/* Fills text with n copies of c and the terminating zero; the array holds n + 1 bytes. */
static void fill(char *text, size_t n, char c) {
  memset(text, c, n);
  text[n] = 0;
}

static void full_sample(acme_logbook_v1_Sample *s, char c) {
  fill(s->channel, sizeof s->channel - 1, c);
  s->value = INT32_MIN;
}

static void full_entry(acme_logbook_v1_Entry *e) {
  size_t i;
  fill(e->title, sizeof e->title - 1, 't');
  e->raw.size = sizeof e->raw.bytes;
  memset(e->raw.bytes, 0xab, e->raw.size);
  e->values_count = sizeof e->values / sizeof e->values[0];
  for (i = 0; i < e->values_count; i++) e->values[i] = INT32_MIN;
  e->samples_count = sizeof e->samples / sizeof e->samples[0];
  for (i = 0; i < e->samples_count; i++) full_sample(&e->samples[i], (char)('a' + i));
  e->tags_count = sizeof e->tags / sizeof e->tags[0];
  for (i = 0; i < e->tags_count; i++) fill(e->tags[i], sizeof e->tags[i] - 1, (char)('x' + i));
  e->labels_count = sizeof e->labels / sizeof e->labels[0];
  for (i = 0; i < e->labels_count; i++) {
    fill(e->labels[i].key, sizeof e->labels[i].key - 1, (char)('k' + i));
    fill(e->labels[i].value, sizeof e->labels[i].value - 1, (char)('v' + i));
  }
  e->numbered_samples_count = sizeof e->numbered_samples / sizeof e->numbered_samples[0];
  for (i = 0; i < e->numbered_samples_count; i++) {
    e->numbered_samples[i].key = -1;
    e->numbered_samples[i].has_value = true;
    full_sample(&e->numbered_samples[i].value, (char)('n' + i));
  }
  e->has_origin = true;
  fill(e->origin.sensor, sizeof e->origin.sensor - 1, 's');
  e->severity = acme_logbook_v1_Severity_SEVERITY_ALERT;
  e->chunks_count = sizeof e->chunks / sizeof e->chunks[0];
  for (i = 0; i < e->chunks_count; i++) {
    e->chunks[i].size = sizeof e->chunks[i].bytes;
    memset(e->chunks[i].bytes, 0x40 + (int)i, e->chunks[i].size);
  }
  e->which_detail = acme_logbook_v1_Entry_note_tag;
  fill(e->detail.note, sizeof e->detail.note - 1, 'n');
}

int main(void) {
  static uint8_t buf[MAX_PUBLISH_ENTRY];
  static acme_logbook_v1_PublishEntryRequest in = acme_logbook_v1_PublishEntryRequest_init_zero;
  static acme_logbook_v1_PublishEntryRequest out = acme_logbook_v1_PublishEntryRequest_init_zero;
  pb_ostream_t w = pb_ostream_from_buffer(buf, sizeof buf);
  pb_ostream_t small;
  pb_istream_t r;
  size_t n, i;
  in.has_entry = true;
  full_entry(&in.entry);
  CHECK(pb_encode(&w, &acme_logbook_v1_PublishEntryRequest_msg, &in));
  n = w.bytes_written;
  /* Every bounded field full fills the bound exactly: the bytes written are NAME_MAX_SIZE. */
  CHECK(n == MAX_PUBLISH_ENTRY);
  /* One byte less fails to encode, it never writes past the end. */
  small = pb_ostream_from_buffer(buf, n - 1);
  CHECK(!pb_encode(&small, &acme_logbook_v1_PublishEntryRequest_msg, &in));
  r = pb_istream_from_buffer(buf, n);
  CHECK(pb_decode(&r, &acme_logbook_v1_PublishEntryRequest_msg, &out));
  CHECK(out.has_entry && !strcmp(out.entry.title, in.entry.title));
  CHECK(out.entry.raw.size == in.entry.raw.size && !memcmp(out.entry.raw.bytes, in.entry.raw.bytes, in.entry.raw.size));
  CHECK(out.entry.values_count == 4 && out.entry.values[3] == INT32_MIN);
  CHECK(out.entry.samples_count == 3 && !strcmp(out.entry.samples[2].channel, in.entry.samples[2].channel));
  CHECK(out.entry.tags_count == 2 && !strcmp(out.entry.tags[1], in.entry.tags[1]));
  CHECK(out.entry.labels_count == 2 && !strcmp(out.entry.labels[1].key, in.entry.labels[1].key));
  CHECK(!strcmp(out.entry.labels[1].value, in.entry.labels[1].value));
  CHECK(out.entry.numbered_samples_count == 2 && out.entry.numbered_samples[1].key == -1);
  CHECK(!strcmp(out.entry.origin.sensor, in.entry.origin.sensor));
  CHECK(out.entry.severity == acme_logbook_v1_Severity_SEVERITY_ALERT);
  CHECK(out.entry.chunks_count == 2 && out.entry.chunks[1].bytes[5] == 0x41);
  CHECK(out.entry.which_detail == acme_logbook_v1_Entry_note_tag && !strcmp(out.entry.detail.note, in.entry.detail.note));
  for (i = 0; i < 4; i++) CHECK(out.entry.values[i] == INT32_MIN);
  printf("logbook: %u bytes written, bound %u\n", (unsigned)n, (unsigned)MAX_PUBLISH_ENTRY);
  return 0;
}
