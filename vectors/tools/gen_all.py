"""Rewrites every vector file (python3 -I vectors/tools/gen_all.py); --check compares instead."""

import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.dirname(HERE)

import gen_bad  # noqa: E402
import gen_call  # noqa: E402
import gen_call_crc  # noqa: E402
import gen_examples  # noqa: E402
import gen_frame  # noqa: E402
import gen_hs_hello  # noqa: E402
import gen_hs_session  # noqa: E402
import gen_hs_setup  # noqa: E402
import gen_rel_fragments  # noqa: E402
import gen_rel_reliability  # noqa: E402
import gen_rel_scheduler  # noqa: E402
import gen_rel_sequence  # noqa: E402
import gen_stream  # noqa: E402
# --- security (vsec) ---
import gen_sec  # noqa: E402
import gen_sec_strm  # noqa: E402
import lk_selfcheck  # noqa: E402

import gen_strm  # noqa: E402  (streaming calls: the block of gen_strm*.py)

# One line per vector file: (file name, function that returns its text). Add new generators here.
# Each file is also written by its own generator (python3 -I vectors/tools/gen_NAME.py [--check]).
GENERATORS = [
    ("frame.linkvec", gen_frame.build),
    ("examples.linkvec", gen_examples.build),
    ("bad_input.linkvec", gen_bad.build),
    ("handshake.linkvec", gen_hs_hello.build),
    ("setup.linkvec", gen_hs_setup.build),
    ("session.linkvec", gen_hs_session.build),
    ("reliability.linkvec", gen_rel_reliability.build),
    ("sequence.linkvec", gen_rel_sequence.build),
    ("fragments.linkvec", gen_rel_fragments.build),
    ("scheduler.linkvec", gen_rel_scheduler.build),
    ("calls.linkvec", gen_call.build),
    ("crc_binding.linkvec", gen_call_crc.build),
    ("stream.linkvec", gen_stream.build),
    ("streaming.linkvec", gen_strm.build),   # streaming calls (spec 7.7)
    # --- security (vsec) ---
    ("security.linkvec", gen_sec.build),
    ("security_streaming.linkvec", gen_sec_strm.build),   # security with streaming calls (spec 3.7, 7.7, X8)
]


def main(argv, only=None):
    """Write every file (or only the named one), or with --check report files that differ and return 1."""
    lk_selfcheck.run()
    check = "--check" in argv
    bad = 0
    for name, build in GENERATORS:
        if only and name != only:
            continue
        text, path = build(), os.path.join(OUT, name)
        if check:
            try:
                with open(path, newline="") as f:
                    same = f.read() == text
            except OSError:
                same = False
            if not same:
                print("DIFFERS: " + path)
                bad = 1
        else:
            with open(path, "w", newline="\n") as f:
                f.write(text)
            print("wrote %s (%d lines)" % (path, text.count("\n")))
    known = {name for name, _ in GENERATORS}
    for name in sorted(f for f in os.listdir(OUT) if f.endswith(".linkvec")):
        if name not in known and not only:
            print("NO GENERATOR: " + name)
            bad = 1
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
