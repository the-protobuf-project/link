#!/usr/bin/env bash
# Syntax check of .linkvec files against the format "linkvec 1" (docs/vectors.md): known keywords,
# block structure, hex tokens, unique names, links to macros. It does not run any case.
#
# Usage: check_vectors.sh [FILE...]   (without FILE: every vectors/*.linkvec of this repository, and first the
# Noise test vectors of vectors/noise/ through check_noise_vectors.sh; they are data, not .linkvec files, and are
# not counted in the "OK: N files" line)
set -euo pipefail

if [ "$#" -eq 0 ]; then "$(dirname "${BASH_SOURCE[0]}")/check_noise_vectors.sh"; fi

files=("$@")
if [ "${#files[@]}" -eq 0 ]; then
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  while IFS= read -r f; do files+=("$f"); done < <(find "$root/vectors" -name '*.linkvec' | sort)
fi
[ "${#files[@]}" -gt 0 ] || { echo "FAIL: no .linkvec file found" >&2; exit 1; }

exec awk "$(cat "$(dirname "${BASH_SOURCE[0]}")/check_vectors_can.awk")"'
function err(m) { printf "%s:%d: %s\n", FILENAME, FNR, m > "/dev/stderr"; bad = 1 }
function isnum(s) { return s ~ /^[0-9]+$/ }
function ishex(s) { return s == "-" || (s ~ /^[0-9A-F]+$/ && length(s) % 2 == 0) }
function ish8(s) { return s ~ /^[0-9A-F]+$/ && length(s) == 8 }
function ge(a, b) { a = a ""; b = b ""; sub(/^0+/, "", a); sub(/^0+/, "", b); return length(a) != length(b) ? length(a) > length(b) : a >= b }
function when(   t) {   # now MS and clock MS: a u64, never less than the time of the case so far
  t = T[2]
  if (n != 2 || !isnum(t) || length(t) > 20) err(kw " MS (a u64)")
  else if (!ge(t, tm)) err(kw " " t " is less than the time of the case: " tm)
  else tm = t
}
function okval(t, v) {
  if (t == "n") return isnum(v)
  if (t == "b") return v == "0" || v == "1"
  if (t == "x") return ishex(v)
  if (t == "h") return ish8(v)
  if (t == "r") return v in RES
  if (t == "w") return v ~ /^[A-Z][A-Z_0-9]*$/
  if (t == "e") return v in EVT
  if (t == "d") return v == "-" || ish8(v) || v ~ /^[0-9A-F]+(,[0-9A-F]+)*$/
  if (t == "c") return v ~ /^[0-9]+(,[0-9]+)*$/
  if (t == "s") return v == "caller" || v == "callee"   # streaming calls: the side of consume
  if (t == "q") return v == "from-device" || v == "to-device"   # mqtt functions: the direction of a topic
  if (t == "o") return v == "-" || isnum(v)   # mqtt and can functions: a number, or - when absent
  if (t == "k" || t == "l") return cantype(t, v)   # can functions (tools/check_vectors_can.awk)
  return 0
}
# kvs(from, "key:type ...", allowmissing, allowtwice): tokens from index "from" must be key=value of the listed keys.
# A key twice is an error unless allowtwice (the link line: the later value replaces the earlier one, docs/vectors.md 2).
function kvs(from, spec, opt, twice,   i, k, v, p, m, a, b, seen, last) {
  m = split(spec, a, " "); last = n
  for (i = 1; i <= m; i++) { split(a[i], b, ":"); TY[b[1]] = b[2] }
  for (i = from; i <= n; i++) if (T[i] == "->") { last = i - 1; break }
  for (i = from; i <= last; i++) {
    p = index(T[i], "="); k = substr(T[i], 1, p - 1); v = substr(T[i], p + 1)
    if (p == 0 || !(k in TY)) err("unknown or malformed argument: " T[i])
    else if (!okval(TY[k], v)) err("bad value for " k ": " v)
    else if ((k in seen) && !twice) err("argument twice: " k)
    seen[k] = 1
  }
  if (!opt) for (i = 1; i <= m; i++) { split(a[i], b, ":"); if (!(b[1] in seen)) err("missing argument " b[1]) }
  for (k in TY) delete TY[k]
}
function arrow(from, withcall,   p) {   # tokens from "from": -> RESULT, or for call -> OK call=N
  if (T[from] != "->") { err("expected ->"); return }
  if (!(T[from + 1] in RES) && !((kw == "on_message" || kw == "on_request" || kw == "on_item") && T[from + 1] == "MALFORMED")) err("unknown result " T[from + 1])
  if (n == from + 1) return
  if (withcall && n == from + 2 && T[from + 1] == "OK" && T[from + 2] ~ /^call=[0-9]+$/) return
  err("junk after the result")
}
function finish(   k) {
  if (!file) return
  if (blk != "") err("block " name " is not closed")
  for (k in RUNS) if (!(RUNS[k] in MAC)) { printf "%s: run of unknown macro %s\n", file, RUNS[k] > "/dev/stderr"; bad = 1 }
  printf "%s: %d cases, %d macros\n", file, ncase, nmac
  delete NAMES; delete MAC; delete RUNS
}
# --- security (vsec): the link keys security, key_id and keys are checked here and taken out of the link line ---
function seclink(   i, j, p, k, v, m, a, b, c) {
  m = 1
  for (i = 2; i <= n; i++) {
    p = index(T[i], "="); k = substr(T[i], 1, p - 1); v = substr(T[i], p + 1)
    if (p == 0 || (k != "security" && k != "key_id" && k != "keys")) { T[++m] = T[i]; continue }
    if (k == "security" && v != "off" && v != "required") err("security=off|required")
    if (k == "key_id" && (!isnum(v) || v + 0 > 255)) err("key_id 0..255")
    if (k == "keys") {
      c = split(v, a, ",")
      for (j = 1; j <= c; j++) if (split(a[j], b, ":") != 2 || !isnum(b[1]) || b[1] + 0 > 255 || length(b[2]) != 64 || b[2] !~ /^[0-9A-F]+$/) err("keys=ID:KEY,... (ID 0..255, KEY 64 hex digits)")
    }
  }
  n = m
}
function header(  k) {
  if (kw == "ref") { if (n < 2) err("ref needs a text"); return }
  if (kw == "ignore") { if (n != 3 || T[2] != "event" || !(T[3] in EVT)) err("ignore event NAME"); return }
  if (kw == "link") seclink()
  if (kw == "link") {
    if (fn) err("a function case has no link")
    kvs(2, "max_packet:n mtu:n channels:n max_message:n rx_slots:n tx_slots:n max_calls:n frag_window:n ack_timeout:n retries:n reassembly_timeout:n setup_timeout:n boundaries:b integrity:b ordered:b reliable:b names:n digests:d schema:h codecs:c stream_window:n", 1, 1)
  }
}
function got(  k) {
  k = T[2]
  if (k == "message") kvs(3, "ch:n id:n ack:b payload:x", 1)
  else if (k == "request") kvs(3, "ch:n id:n call:n deadline:n payload:x", 1)
  else if (k == "result") kvs(3, "call:n status:n payload:x", 1)
  else if (k == "item" || k == "ritem") kvs(3, "call:n payload:x", 0)   # streaming calls (docs/vectors.md "Streaming calls")
  else if (k == "event" && T[3] == "STREAM_FAILED") { if (n != 5 || T[4] !~ /^arg=[0-9]+$/ || T[5] !~ /^status=[0-9]+$/) err("STREAM_FAILED takes arg=CALL status=N") }
  else if (k == "event") { if (!(T[3] in EVT)) err("unknown event " T[3]); else if (n > 4 || (n == 4 && T[4] !~ /^arg=[A-Za-z0-9_]+$/)) err("event takes arg=VALUE") }
  else err("got message|request|result|event")
}
function step(   i, p, v) {
  if (kw == "now" || kw == "clock") when()
  else if (kw == "set_mtu") { if (n != 2 || !isnum(T[2])) err(kw " N") }
  else if (kw == "up" || kw == "nonce") { if (n != 2 || !ish8(T[2])) err(kw " NONCE (8 hex digits)") }
  else if (kw == "down") { if (n != 1) err("down takes nothing") }
  else if (kw == "rx" || kw == "tx") { if (n != 2 || !ishex(T[2])) err(kw " BYTES") }
  else if (kw == "publish") { kvs(2, "ch:n id:n ack:b payload:x", 0); arrow(6, 0) }
  else if (kw == "call") { kvs(2, "ch:n id:n deadline:n payload:x", 0); arrow(6, 1) }
  else if (kw == "cancel") { kvs(2, "call:n", 0); arrow(3, 0) }
  else if (kw == "reply") { kvs(2, "call:n status:n payload:x", 0); arrow(5, 0) }
  else if (kw == "close") { kvs(2, "reason:n", 0); arrow(3, 0) }
  else if (kw == "ping" || kw == "on_message") arrow(2, 0)
  else if (kw == "on_request") { if (T[2] == "reply") { kvs(3, "status:n payload:x", 0); arrow(5, 0) } else arrow(2, 0) }
  else if (kw == "item" || kw == "ritem") { kvs(2, "call:n payload:x", 0); arrow(4, 0) }   # streaming calls
  else if (kw == "end") { kvs(2, "call:n", 0); arrow(3, 0) }
  else if (kw == "consume") { kvs(2, "side:s call:n n:n", 0); arrow(5, 0) }
  else if (kw == "on_item") arrow(2, 0)
  else if (kw == "got") got()
  else if (kw == "state") { if (n != 2 || T[2] !~ /^(CLOSED|HELLO|ESTABLISHED|OPEN)$/) err("state CLOSED|HELLO|ESTABLISHED|OPEN") }
  else if (kw == "count") { if (n < 2) err("count NAME=N"); for (i = 2; i <= n; i++) if (T[i] !~ /^[A-Z][A-Z_]*=[0-9]+$/) err("count NAME=N: " T[i]) }
  else if (kw == "deadline") { if (n != 2 || (T[2] != "-" && !isnum(T[2]))) err("deadline MS|-") }
  else if (kw == "run") { if (blk == "macro") err("macros do not nest"); else if (n != 2) err("run NAME"); else RUNS[FNR] = T[2] }
  else if (kw == "crc") { kvs(2, "prefix:x packet:x", 0); if (n != 5 || T[4] != "->" || !ish8(T[5])) err("crc ... -> CRC (8 hex digits)") }
  else if (kw == "cobs_encode") { if (n != 4 || !ishex(T[2]) || T[3] != "->" || !ishex(T[4])) err("cobs_encode BYTES -> BYTES") }
  else if (kw == "mqtt_topic") { kvs(2, "prefix:x device:x dir:q", 0); if (n != 6 || T[5] != "->" || !(ishex(T[6]) || T[6] == "ERROR")) err("mqtt_topic prefix=BYTES device=BYTES dir=DIR -> BYTES|ERROR") }
  else if (kw == "mqtt_parse_topic") { kvs(2, "prefix:x topic:x dir:q", 0); if (n != 6 || T[5] != "->" || !(ishex(T[6]) || T[6] == "ERROR")) err("mqtt_parse_topic prefix=BYTES topic=BYTES dir=DIR -> BYTES|ERROR") }
  else if (kw == "mqtt_unit_size") { kvs(2, "c:n p:o topic:n props:n", 0); if (n != 7 || T[6] != "->" || !(isnum(T[7]) || T[7] == "DOWN" || T[7] == "INVALID_ARGUMENT")) err("mqtt_unit_size c=N p=N|- topic=N props=N -> N|DOWN|INVALID_ARGUMENT") }
  else if (kw == "mqtt_inflight") { kvs(2, "rm:o", 0); if (n != 4 || T[3] != "->" || !(isnum(T[4]) || T[4] == "PROTOCOL_ERROR")) err("mqtt_inflight rm=N|- -> N|PROTOCOL_ERROR") }
  else if (kw ~ /^can_/) cancheck()   # tools/check_vectors_can.awk
  else if (kw == "cobs_decode") { if (n != 4 || !ishex(T[2]) || T[3] != "->" || !(ishex(T[4]) || T[4] == "ERROR")) err("cobs_decode BYTES -> BYTES|ERROR") }
  # --- security (vsec): steps that only set something ---
  else if (kw == "ephemeral") { if (n != 2 || length(T[2]) != 64 || T[2] !~ /^[0-9A-F]+$/) err("ephemeral KEY (64 hex digits)") }
  else if (kw == "send_counter") { if (n != 2 || !ish8(T[2])) err("send_counter HEX8") }
  else err("unknown keyword " kw)
}
BEGIN {
  split("OK WOULD_BLOCK NOT_OPEN TOO_LARGE UNKNOWN_ID NO_CODEC INVALID_ARGUMENT NOT_FOUND BUSY NO_HANDLER UNSUPPORTED", a, " "); for (i in a) RES[a[i]] = 1
  split("OPEN ESTABLISHED_NOT_OPEN INCOMPATIBLE_VERSION SESSION_LOST NAMES_DIFFER SCHEMAS_DIFFER NO_COMMON_CODEC CAN_SEND CALL_CANCELLED CALL_EXPIRED REQUEST_END STREAM_FAILED", a, " "); for (i in a) EVT[a[i]] = 1
  # --- security (vsec): events of a build with security ---
  split("SECURITY_REFUSED SECURITY_DIFFERS", a, " "); for (i in a) EVT[a[i]] = 1
}
FNR == 1 { finish(); file = FILENAME; blk = ""; hdr = 0; ncase = nmac = 0 }
{
  if ($0 ~ /\r/) err("CR in line end: LF only")
  if ($0 ~ /[^ -~]/) err("only printable ASCII and spaces")
  n = split($0, T, " "); long = 0
  for (i = 1; i <= n; i++) { v = T[i]; sub(/^[^=]*=/, "", v); if (length(v) >= 64 && v ~ /^[0-9A-F]+$/) long = 1 }
  if (length($0) > 120 && !long && $0 !~ /^ *(mqtt|can)_/) err("line over 120 columns (only a byte string of 32 bytes or more may exceed it)")
  sub(/#.*/, ""); n = split($0, T, " "); kw = T[1]
  if (n == 0) next
  if (!hdr) { hdr = 1; if ($0 !~ /^ *linkvec 1 *$/) err("the first line must be: linkvec 1"); next }
  if (kw == "case" || kw == "macro") {
    if (blk != "") err("blocks do not nest"); else if (n != 2 || T[2] !~ /^[a-z0-9_]+$/) err(kw " NAME (lower case, digits, _)")
    else if (T[2] in NAMES) err("name used twice: " T[2])
    blk = kw; name = T[2]; NAMES[name] = 1; started = 0; fn = 0; tm = "0"
    if (kw == "case") ncase++; else { nmac++; MAC[name] = 1 }
  } else if (kw == "end" && (n == 1 || blk == "")) { if (blk == "" || n != 1) err("misplaced end"); blk = "" }   # "end call=N" is a step (streaming)
  else if (blk == "") err("outside a block: " kw)
  else if (kw == "ref" || kw == "link" || kw == "ignore") {
    if (blk == "macro") err(kw " is not allowed in a macro"); else if (started) err(kw " must come before any step")
    header()
  } else { started = 1; if (kw ~ /^(crc|cobs_encode|cobs_decode|mqtt_topic|mqtt_parse_topic|mqtt_unit_size|mqtt_inflight)$/ || kw ~ /^can_/) fn = 1; step() }
}
END { finish(); if (bad) { print "FAIL: syntax errors" > "/dev/stderr"; exit 1 } print "OK: " (ARGC - 1) " files" }
' "${files[@]}"
