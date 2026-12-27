# The syntax of the CAN function lines of a .linkvec file (docs/vectors.md, "Function cases of the CAN binding", spec 4.8).
# Read by check_vectors.sh, which puts this text in front of its own awk program: it uses err, isnum, ishex, ish8, kvs
# and the line state (n, T) of that program. It checks the words and the shape of the lines, not the values of 4.8.
BEGIN { split("8 12 16 20 24 32 48 64", TXDLS, " "); for (i in TXDLS) TXDL[TXDLS[i]] = 1 }
# The value types of kvs that only the can_ lines use: k, the frame format; l, frames=HEX,HEX,... (a - is an empty frame).
function cantype(t, v,   m, j, P) {
  if (t == "k") return v == "classic" || v == "fd"
  m = split(v, P, ",")
  for (j = 1; j <= m; j++) if (!ishex(P[j])) return 0
  return 1
}
# The frames after the arrow of can_split: tokens from "from" on, one or more, each hex bytes.
function canframes(from,   i) {
  if (n < from) err("frames after -> expected")
  for (i = from; i <= n; i++) if (T[i] == "-" || !ishex(T[i])) err("a frame is hex bytes: " T[i])
}
# The result INVALID_ARGUMENT alone after the arrow, at token position from (a split that 4.8 refuses).
function caninv(from) { return n == from && T[from] == "INVALID_ARGUMENT" }
# "frame=classic|fd txdl=N" in this order: the frame data length of the first frame; a classic frame has 8.
function cantxdl(   v) {
  v = T[3]; sub(/^txdl=/, "", v)
  if (!(v in TXDL)) err("txdl is 8, 12, 16, 20, 24, 32, 48 or 64")
  else if (T[2] == "frame=classic" && v != "8") err("classic frames have txdl=8")
}
# The items after the arrow of can_rx (T[8] on): a single -, or any of fc:HEX (3 bytes), unit:HEX, and ctr=LIST last.
function canrx(   i, v) {
  if (n == 8 && T[8] == "-") return
  if (n < 8) err("can_rx: -> and one or more of fc:HEX unit:HEX ctr=LIST, or -")
  for (i = 8; i <= n; i++) {
    v = T[i]
    if (v ~ /^fc:/) { sub(/^fc:/, "", v); if (!ishex(v) || v == "-" || length(v) != 6) err("fc:HEX of 3 bytes: " T[i]) }
    else if (v ~ /^unit:/) { sub(/^unit:/, "", v); if (!ishex(v) || v == "-") err("unit:HEX with at least one byte: " T[i]) }
    else if (v ~ /^ctr=/) {
      sub(/^ctr=/, "", v)
      if (i != n) err("ctr= is the last item")
      if (v != "-" && v !~ /^CAN_[A-Z_]+(,CAN_[A-Z_]+)*$/) err("ctr=- or ctr=CAN_NAME,CAN_NAME: " T[i])
    } else err("unknown item " T[i])
  }
}
# The items after the arrow of can_fc_seq (T[4] on): cts:BS:MS any number of times, then abort or waiting or neither, ctr=LIST last.
function canseq(   i, v, e) {
  for (i = 4; i <= n; i++) {
    v = T[i]
    if (v ~ /^cts:[0-9]+:[0-9]+$/ && !e) continue
    if ((v == "abort" || v == "waiting") && !e) { e = 1; continue }
    if (v ~ /^ctr=(-|CAN_[A-Z_]+(,CAN_[A-Z_]+)*)$/ && i == n) continue
    err("can_fc_seq item: cts:BS:MS, abort or waiting, then ctr= last: " v)
  }
  if (T[n] !~ /^ctr=/) err("can_fc_seq: ctr= is the last item")
}
# One can_ line, by its keyword.
function cancheck() {
  if (kw == "can_split") { kvs(2, "frame:k txdl:n unit:x", 0); cantxdl(); if (T[5] != "->") err("expected ->"); else if (!caninv(6)) canframes(6) }
  else if (kw == "can_shape") { kvs(2, "frame:k txdl:n len:n", 0); cantxdl(); if (T[5] != "->" || (n != 11 && !caninv(6))) err("can_shape ... -> first=HEX f=N n1=N cfs=N lastseq=N|- lastf=N|- or INVALID_ARGUMENT"); else if (n == 11) kvs(6, "first:x f:n n1:n cfs:n lastseq:o lastf:o", 0) }
  else if (kw == "can_fd_len") { kvs(2, "n:n", 0); if (n != 4 || T[3] != "->" || !isnum(T[4])) err("can_fd_len n=N -> N") }
  else if (kw == "can_rx") { kvs(2, "max_packet:n bs:n stmin:n room:b frames:l", 0); if (T[7] != "->") err("expected ->"); else canrx() }
  else if (kw == "can_fc") { kvs(2, "bs:n stmin:n", 0); if (n != 5 || T[4] != "->" || (T[5] != "INVALID_ARGUMENT" && (T[5] == "-" || !ishex(T[5]) || length(T[5]) != 6))) err("can_fc bs=N stmin=N -> HEX (3 bytes) | INVALID_ARGUMENT") }
  else if (kw == "can_fc_parse") {
    kvs(2, "frame:x", 0)
    if (T[3] != "->") err("expected ->")
    else if (!((n == 4 && T[4] ~ /^(wait|ovflw|abort|bad_frame)$/) || (n == 6 && T[4] == "cts" && T[5] ~ /^bs=[0-9]+$/ && T[6] ~ /^stmin=[0-9]+$/))) err("can_fc_parse frame=BYTES -> cts bs=N stmin=N | wait | ovflw | abort | bad_frame")
  }
  else if (kw == "can_fc_seq") { kvs(2, "frames:l", 0); if (T[3] != "->" || n < 5) err("can_fc_seq frames=F,F,... -> cts:BS:MS ... abort|waiting ctr=LIST"); else canseq() }
  else if (kw == "can_id_fixed") { kvs(2, "p:n ta:n sa:n", 0); if (n != 6 || T[5] != "->" || (T[6] != "INVALID_ARGUMENT" && !ish8(T[6]))) err("can_id_fixed p=N ta=N sa=N -> HEX8 | INVALID_ARGUMENT") }
  else if (kw == "can_id_pair") { kvs(2, "own:n peer:n p:n q:n", 0); if (T[6] != "->" || (n != 8 && !caninv(7))) err("can_id_pair own=N peer=N p=N q=N -> tx=HEX8 rx=HEX8 | INVALID_ARGUMENT"); else if (n == 8) kvs(7, "tx:h rx:h", 0) }
  else if (kw == "can_id_explicit") { kvs(2, "tx:h rx:h bits:n", 0); if (n != 6 || T[5] != "->" || T[6] !~ /^(ok|INVALID_ARGUMENT)$/ || (T[4] != "bits=11" && T[4] != "bits=29")) err("can_id_explicit tx=HEX8 rx=HEX8 bits=11|29 -> ok | INVALID_ARGUMENT") }
  else if (kw == "can_id_accept") { kvs(2, "own:n peer:n id:h", 0); if (n != 6 || T[5] != "->" || T[6] !~ /^(yes|no|INVALID_ARGUMENT)$/) err("can_id_accept own=N peer=N id=HEX8 -> yes|no|INVALID_ARGUMENT") }
  else if (kw == "can_unit_size") { kvs(2, "u:n peer:n", 0); if (n != 5 || T[4] != "->" || !(isnum(T[5]) || T[5] == "INVALID_ARGUMENT")) err("can_unit_size u=N peer=N -> N | INVALID_ARGUMENT") }
  else if (kw == "can_max_packet") { kvs(2, "u:n", 0); if (n != 4 || T[3] != "->" || !(isnum(T[4]) || T[4] == "INVALID_ARGUMENT")) err("can_max_packet u=N -> N | INVALID_ARGUMENT") }
  else err("unknown keyword " kw)
}
