#!/usr/bin/env python3
"""The requirement tracking table of a project: <main checkout>/.pm/reqc/INDEX.md.

    track.py set <id> [--title T] [--status S] [--handler H]
    track.py list

One row for each requirement: ID | Requirement | Status | Handler | Start | End.
`set` adds the row of a new ID (--title and --handler are necessary; the status is
`clarifying` if none is given) or changes the given fields of a known ID.
The script, not the caller, writes the times: Start when the row is made, End when
the status becomes `done` or `dropped`; End is removed when the row opens again.
All worktrees of a repository write to the table of the main checkout, one writer
at a time. Refused input and a damaged table give exit code 2 and change nothing.
The contract is in ../tests/test_track.py.
"""
import argparse
import contextlib
import fcntl
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

TIME_FORMAT = "%Y-%m-%d %H:%M"
COLUMNS = ["ID", "Requirement", "Status", "Handler", "Start", "End"]
STATUSES = ["clarifying", "confirmed", "designing", "building", "verifying", "done", "dropped"]
FIRST_STATUS = "clarifying"
FINAL_STATUSES = ("done", "dropped")
NO_VALUE = "-"


class Refused(Exception):
    """The input or the table is not acceptable. Nothing was written."""


def now_text():
    """Local time to the minute. REQC_TRACK_NOW replaces the clock in tests only."""
    fixed = os.environ.get("REQC_TRACK_NOW")
    if fixed:
        return datetime.strptime(fixed, TIME_FORMAT).strftime(TIME_FORMAT)
    return datetime.now().strftime(TIME_FORMAT)


def project_root():
    """The main checkout of the git repository, so that all worktrees and all
    subdirectories share one table. Outside a git repository: this directory."""
    try:
        listing = subprocess.run(
            ["git", "worktree", "list", "--porcelain"], capture_output=True, text=True
        )
    except FileNotFoundError:
        return Path.cwd()
    if listing.returncode != 0:
        return Path.cwd()
    first = listing.stdout.splitlines()[0]
    return Path(first.removeprefix("worktree "))


def table_path():
    return project_root() / ".pm" / "reqc" / "INDEX.md"


def render_table(rows):
    lines = ["| " + " | ".join(COLUMNS) + " |", "|" + "|".join("---" for _ in COLUMNS) + "|"]
    return lines + [render_row(row) for row in rows]


def render(rows):
    lines = [
        "# Requirement tracking",
        "",
        "<!-- Written by reqc/scripts/track.py. Do not edit by hand. -->",
        "",
    ]
    return "\n".join(lines + render_table(rows)) + "\n"


def render_row(row):
    return "| " + " | ".join(cell.replace("|", "\\|") for cell in row) + " |"


def parse_row(line):
    """The cells of one table line; "\\|" in the file is a "|" in the cell."""
    cells, current, i, body = [], "", 0, line[2:-2]
    while i < len(body):
        if body.startswith("\\|", i):
            current += "|"
            i += 2
        elif body.startswith(" | ", i):
            cells.append(current)
            current = ""
            i += 3
        else:
            current += body[i]
            i += 1
    cells.append(current)
    return cells


def clean(text):
    """One line of text: every run of white space becomes one space."""
    return " ".join(text.split())


def load(path):
    """The rows of the table, in file order. No file -> no rows."""
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    table = [(number, line) for number, line in enumerate(lines, 1) if line.startswith("|")]
    expected = render_table([])
    for (number, line), wanted in zip(table, expected):
        if line != wanted:
            raise Refused(f"{path}: line {number} is not the table header: expected {wanted!r}")
    if len(table) < len(expected):
        raise Refused(f"{path} has no table header; the table is damaged")
    rows = []
    for number, line in table[len(expected):]:
        row = parse_row(line) if line.startswith("| ") and line.endswith(" |") else []
        if len(row) != len(COLUMNS):
            raise Refused(f"{path}: line {number} does not have {len(COLUMNS)} cells: {line!r}")
        rows.append(row)
    return rows


def check_set(args, known):
    if not args.id or any(c.isspace() or c in "/|" for c in args.id):
        raise Refused(f"the ID {args.id!r} is not valid: no space, no '/', no '|'")
    if args.status is not None and args.status not in STATUSES:
        raise Refused(f"the status {args.status!r} is not known; use one of: {', '.join(STATUSES)}")
    for flag, value in (("--title", args.title), ("--handler", args.handler)):
        if value is not None and not value.strip():
            raise Refused(f"{flag} is empty")
        if value is None and not known:
            raise Refused(f"{args.id} is a new ID: {flag} is necessary")
    if known and args.title is None and args.status is None and args.handler is None:
        raise Refused("nothing to change: give --title, --status or --handler")


def command_list(args):
    path = table_path()
    rows = load(path)
    print(path)
    if not rows:
        print("no requirement is tracked yet")
        return 0
    print("\n".join(render_table(rows)))
    return 0


@contextlib.contextmanager
def locked(path):
    """One writer at a time for each table. Sessions wait for each other;
    a wait longer than REQC_TRACK_LOCK_WAIT seconds (default 10) is refused."""
    wait = float(os.environ.get("REQC_TRACK_LOCK_WAIT", "10"))
    lock_path = path.parent / ".INDEX.lock"
    deadline = time.monotonic() + wait
    with open(lock_path, "a") as lock_file:
        while True:
            try:
                fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Refused(
                        f"another session holds the lock {lock_path} for more than {wait:g} s; nothing was written"
                    ) from None
                time.sleep(0.05)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def write(path, rows):
    """Replace the table in one step, so that a reader never sees half a file."""
    draft = path.with_name(".INDEX.md.tmp")
    draft.write_text(render(rows), encoding="utf-8")
    os.replace(draft, path)


def command_set(args):
    path = table_path()
    if not path.is_file():
        check_set(args, known=False)  # refuse before the folder and the lock are made
    path.parent.mkdir(parents=True, exist_ok=True)
    with locked(path):
        row = update(path, args)
    print(path)
    print(render_row(row))
    return 0


def update(path, args):
    rows = load(path)
    row = next((r for r in rows if r[0] == args.id), None)
    check_set(args, known=row is not None)
    title = None if args.title is None else clean(args.title)
    handler = None if args.handler is None else clean(args.handler)
    if row is None:
        row = [args.id, title, FIRST_STATUS, handler, now_text(), NO_VALUE]
        rows.append(row)
    if title is not None:
        row[1] = title
    if handler is not None:
        row[3] = handler
    if args.status is not None:
        row[2] = args.status
        if args.status not in FINAL_STATUSES:
            row[5] = NO_VALUE
        elif row[5] == NO_VALUE:
            row[5] = now_text()
    write(path, rows)
    return row


def main(argv):
    parser = argparse.ArgumentParser(prog="track.py")
    commands = parser.add_subparsers(dest="command", required=True)
    set_parser = commands.add_parser("set")
    set_parser.add_argument("id")
    set_parser.add_argument("--title")
    set_parser.add_argument("--status")
    set_parser.add_argument("--handler")
    set_parser.set_defaults(run=command_set)
    list_parser = commands.add_parser("list")
    list_parser.set_defaults(run=command_list)
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except Refused as fault:
        print(f"track.py: {fault}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
