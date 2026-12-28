"""The table of whole calls of one transport: typical, p99, max, throughput."""
from bt_fmt import NA, WHOLE_CALL, TRANSPORTS, case_key, data_len, fixed, med, num, pair, layer_name, table

HEAD = ("Pair (host/device)", "Case", "Layer", "p50 us", "p99 us", "max us", "half p50 us (3.1)",
        "calls/s", "payload Mbit/s", "wire B/call")


def wire_per_call(e, devices):
    """Returns wire bytes per call: both ends' bytes at the transport over calls, or None."""
    own, calls = e.get("tx_bytes_total"), e.get("calls_total")
    if own is None or not calls:
        return None
    if e["role"] == "both":
        return own / calls
    other = devices.get((e["pair_id"], e["case"], e["layer"], e["transport"], e["variant"], e.get("in_flight", 1)))
    return None if other is None else (own + other) / calls


def row(e, devices):
    """Returns the cells of one entry; an invalid entry prints INVALID and keeps its other cells n/a."""
    if e["valid"] is False:
        return [pair(e), e["case"], layer_name(e), "INVALID"] + [NA] * 6
    p50 = med(e.get("rtt_p50_us"))
    half = num(p50 / 2) if p50 is not None and data_len(e["case"]) in (12, 128, 1024) else NA
    mb = med(e.get("payload_bytes_per_s"))
    way = " one way" if e["case"].startswith(("feed.", "sink.")) else " both ways"
    cells = [num(p50) + ("~" if e.get("noisy") else ""), num(med(e.get("rtt_p99_us"))), num(med(e.get("rtt_max_us"))),
             half, num(med(e.get("calls_per_s")), 0), NA if mb is None else fixed(mb * 8 / 1e6, 2) + way,
             num(wire_per_call(e, devices), 0)]
    name = e["case"] + ("" if e.get("in_flight", 1) == 1 else " x" + str(e["in_flight"]) + " in flight")
    return [pair(e), name, layer_name(e)] + cells


def issues_for(transport, entries, issues):
    """Returns the open issues that name this transport and a device runtime of these entries."""
    devs = {e["device_runtime"] for e in entries}
    return [i for i in issues if i["status"] == "open" and i.get("transport") == transport
            and (not i.get("device_runtimes") or devs & set(i["device_runtimes"]))]


def transport_tables(entries, devices, issues):
    """Returns the lines of one table for each transport that has whole-call entries."""
    out = []
    for t in TRANSPORTS:
        rows = [e for e in entries if e["transport"] == t and e["layer"] in WHOLE_CALL and e["role"] != "device"]
        if not rows:
            continue
        rows.sort(key=lambda e: (pair(e), e.get("in_flight", 1), case_key(e["case"]), WHOLE_CALL.index(e["layer"]), e["variant"]))
        out += ["", "##### " + t + " (" + rows[0]["transport_label"] + ")", ""]
        for i in issues_for(t, rows, issues):
            out += ["Known issue, open (" + i.get("issue", "no issue number") + "): " + i["text"], ""]
        out += table(HEAD, [row(e, devices) for e in rows])
        bad = ["- `" + e["case"] + " " + layer_name(e) + " " + pair(e) + "`: " + e["invalid_reason"] for e in rows if e["valid"] is False]
        if bad:
            out += ["", "Invalid entries, kept:"] + bad
    return out
