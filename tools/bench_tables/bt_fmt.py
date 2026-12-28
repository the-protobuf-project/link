"""Formatting helpers: numbers, stat cells, sort keys and Markdown tables."""
import re

NA = "n/a"
TRANSPORTS = ("memory", "udp", "serial_pty", "mqtt", "can_udp", "bluetooth_fake", "loopback_h2",
              "bluetooth", "serial_usb", "udp_wifi", "mqtt_wifi")
WHOLE_CALL = ("gen", "raw", "mqtt_plain", "grpc", "connect")
CASE_RE = re.compile(r"^(echo|feed|sink)\.(\d+)(\..+)?$")


def num(v, digits=1):
    """Prints a number with at most digits decimals, without a trailing zero; null is n/a, never 0."""
    if v is None:
        return NA
    s = ("%." + str(digits) + "f") % v
    return s.rstrip("0").rstrip(".") if "." in s else s


def fixed(v, digits):
    """Prints v with exactly digits decimals; null is n/a, never 0."""
    return NA if v is None else ("%." + str(digits) + "f") % v


def med(stat):
    """Returns the median of a stat object, or None for null."""
    return None if stat is None else stat["median"]


def table(head, rows):
    """Returns a Markdown table of the header cells and the rows of cells."""
    out = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out


def case_key(case):
    """Sort key of a case name: thermo first, then echo, feed and sink by data length."""
    m = CASE_RE.match(case)
    if not m:
        return (0, 0, case)
    return (("echo", "feed", "sink").index(m.group(1)) + 1, int(m.group(2)), m.group(3) or "")


def data_len(case):
    """Returns the data length N of echo.N (without a suffix), else None."""
    m = CASE_RE.match(case)
    return int(m.group(2)) if m and m.group(1) == "echo" and not m.group(3) else None


def pair(e):
    """Returns the pair of an entry as host/device runtimes."""
    return e["host_runtime"] + "/" + e["device_runtime"]


def layer_name(e):
    """Returns the layer of an entry, with the variant when it is not plain."""
    return e["layer"] if e["variant"] == "plain" else e["layer"] + " / " + e["variant"]
