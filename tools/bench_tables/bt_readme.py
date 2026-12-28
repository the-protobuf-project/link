"""Replaces the text between the two marker lines of a README and nothing else."""
from bt_load import BadFile

BEGIN = "<!-- bench-tables:begin -->"
END = "<!-- bench-tables:end -->"


def splice(text, body):
    """Returns text with everything between the marker lines replaced by body.

    Each marker must be alone on its line, once, the begin line before the end line.
    """
    lines = text.split("\n")
    marks = [(i, l.strip()) for i, l in enumerate(lines) if l.strip() in (BEGIN, END)]
    if [m for _, m in marks] != [BEGIN, END]:
        raise BadFile("README: needs exactly one line " + BEGIN + " and then one line " + END)
    first, last = marks[0][0], marks[1][0]
    return "\n".join(lines[:first + 1] + body.split("\n") + lines[last:])
