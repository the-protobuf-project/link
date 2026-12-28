"""Loads and checks the result files of docs/benchmarks-format.md and the known-issues file."""
import json
import os

FORMAT = "tpp-link-bench/1"
ISSUES_FORMAT = "tpp-link-known-issues/1"
BASELINES = ("mqtt_plain", "grpc", "connect")
LAYERS = ("gen", "raw", "codec", "size") + BASELINES
# transport -> the transport_label that benchmarks.md section 6 requires for it
LABELS = {
    "memory": "host", "udp": "host", "serial_pty": "host", "mqtt": "host",
    "loopback_h2": "host", "none": "host",
    "can_udp": "simulated", "bluetooth_fake": "fake radio",
    "bluetooth": "board", "serial_usb": "board", "udp_wifi": "board", "mqtt_wifi": "board",
}
TOP = ("format", "run", "machine", "software", "config", "results")
ENTRY = ("case", "layer", "transport", "transport_label", "fake", "role", "pair_id",
         "host_runtime", "device_runtime", "variant", "valid")
STATS = ("rtt_p50_us", "rtt_p90_us", "rtt_p99_us", "rtt_max_us", "calls_per_s",
         "payload_bytes_per_s", "items_per_s", "first_item_us", "encode_ns", "decode_ns")


class BadFile(Exception):
    """A result file, a known-issues file or a README that the script refuses."""


def _no_constant(name):
    """Refuses NaN and infinity, which the format does not allow."""
    raise ValueError("the number " + name + " is not allowed")


def _read(path):
    """Returns the parsed JSON of path, or raises BadFile naming the file by its base name."""
    name = os.path.basename(path)
    try:
        with open(path, encoding="utf-8") as f:
            return json.loads(f.read(), parse_constant=_no_constant)
    except (OSError, ValueError) as err:
        raise BadFile(name + ": " + str(err))


def _stat_ok(v):
    """True when v is null or a stat object of three numbers."""
    if v is None:
        return True
    return isinstance(v, dict) and all(isinstance(v.get(k), (int, float)) for k in ("median", "min", "max"))


def check_entry(e, doc):
    """Returns the reason why result entry e is refused, or None when it fits the format and the rules."""
    for k in ENTRY:
        if k not in e:
            return "entry has no field " + k
    if e["layer"] not in LAYERS:
        return "unknown layer " + str(e["layer"])
    want = LABELS.get(e["transport"])
    if want is None:
        return "unknown transport " + str(e["transport"])
    if e["transport_label"] != want:
        return "transport " + e["transport"] + " needs transport_label " + want
    if e["fake"] != (want == "fake radio"):
        return "fake must be true exactly for bluetooth_fake"
    for k in STATS:
        if not _stat_ok(e.get(k)):
            return k + " is not a stat object"
    if e.get("rtt_p50_us") and not (e.get("rtt_p99_us") and e.get("rtt_max_us")):
        return "rtt_p50_us without rtt_p99_us and rtt_max_us (benchmarks.md, section 6)"
    if e["valid"] is False and not e.get("invalid_reason"):
        return "valid is false without invalid_reason"
    if want == "board":
        if not doc["run"].get("delivered_by"):
            return "a board entry needs run.delivered_by"
        if not str(doc["machine"].get("os", "")).startswith("ESP-IDF"):
            return "a board entry needs an ESP-IDF machine.os"
    if e["layer"] in BASELINES:
        found = [b for b in (doc["software"].get("baseline") or []) if b.get("layer") == e["layer"]]
        if not found:
            return "layer " + e["layer"] + " needs software.baseline"
    return None


def load_result(path):
    """Loads one result file and returns its document; raises BadFile with the file and the reason."""
    name = os.path.basename(path)
    doc = _read(path)
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise BadFile(name + ": format is not " + FORMAT)
    for k in TOP:
        if k not in doc:
            raise BadFile(name + ": no field " + k)
    if not isinstance(doc["results"], list) or not doc["run"].get("run_id"):
        raise BadFile(name + ": results is not a list or run.run_id is missing")
    for i, e in enumerate(doc["results"]):
        why = check_entry(e, doc)
        if why:
            raise BadFile(name + ": results[" + str(i) + "]: " + why)
    return doc


def load_issues(path):
    """Loads the known-issues file and returns the list of issues, open and fixed."""
    doc = _read(path)
    if not isinstance(doc, dict) or doc.get("format") != ISSUES_FORMAT:
        raise BadFile(os.path.basename(path) + ": format is not " + ISSUES_FORMAT)
    for i in doc.get("issues", []):
        if i.get("status") not in ("open", "fixed") or not i.get("id") or not i.get("text"):
            raise BadFile(os.path.basename(path) + ": an issue needs id, text and status open or fixed")
    return doc.get("issues", [])
