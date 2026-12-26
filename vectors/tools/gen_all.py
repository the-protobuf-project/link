"""Rewrites every vector file (python3 -I vectors/tools/gen_all.py); --check compares instead."""

import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.dirname(HERE)

import gen_bad  # noqa: E402
import gen_examples  # noqa: E402
import gen_frame  # noqa: E402
import lk_selfcheck  # noqa: E402

# One line per vector file: (file name, function that returns its text). Add new generators here.
GENERATORS = [
    ("frame.linkvec", gen_frame.build),
    ("examples.linkvec", gen_examples.build),
    ("bad_input.linkvec", gen_bad.build),
]


def main(argv):
    """Write every file, or with --check report files that differ and return 1."""
    lk_selfcheck.run()
    check = "--check" in argv
    bad = 0
    for name, build in GENERATORS:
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
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
