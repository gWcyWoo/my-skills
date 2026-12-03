"""Integration contract of reqc/scripts/track.py — the requirement tracking table.

Source: the user's request — reqc keeps one table per project that the user can
read at any time: the requirement, who handles it (which session), its status,
its start time and its end time.

Public interface: the command line of track.py, run in a project directory.
Owned state: <project root>/.pm/reqc/INDEX.md. Nothing is replaced by a substitute;
git is real. The only test control is the clock: REQC_TRACK_NOW="YYYY-MM-DD HH:MM".

Case map (Given / When / Then / Must not / Catches):

C1  new requirement
    Given an empty directory that is not a git repository, clock 2026-11-17 09:10.
    When  `set auto-recon --title 自动对账 --handler 需求讨论`.
    Then  exit 0; INDEX.md holds the header and one row:
          auto-recon | 自动对账 | clarifying | 需求讨论 | 2026-11-17 09:10 | -
          stdout names the table path and shows the row.
    Catches no default status, a wrong start time, a table in the wrong place.

C2  the real clock
    Given no REQC_TRACK_NOW.
    When  `set` adds a row.
    Then  Start is the local time of the call, to the minute.
    Catches a time that is a constant, or UTC in place of local time.

C3  update keeps identity and start
    Given the C1 row, clock 2026-11-18 10:00.
    When  `set auto-recon --status confirmed --handler 架构师`.
    Then  one row; title and Start unchanged; status confirmed; handler 架构师; End "-".
    Must not add a second row, must not move Start.
    Catches append in place of update; Start written again on each call.

C4  the end time
    Given a row in status building, started 2026-11-17 09:10.
    When  status becomes done (or dropped) at 2026-11-20 16:30, then the same
          status is set again at 2026-11-21 08:00.
    Then  End is 2026-11-20 16:30 after both calls.
    Catches End never written; End moved by a repeated call.

C5  open again
    Given a row that is done, End 2026-11-20 16:30.
    When  `set <id> --status building` at 2026-11-22 09:00.
    Then  status building, End "-", Start unchanged.
    Catches a stale End on a requirement that is open again.

C6  refused input changes nothing
    Given a table with one row.
    When  an unknown status | a new ID with no title | a new ID with no handler |
          a known ID with no field to change | an ID with a space, "/" or "|".
    Then  exit code not 0; stderr names the fault; INDEX.md is byte-identical.
          In a project with no table yet: no file and no folder is made.
          Each of the seven statuses of the list is accepted.
    Catches a row written before the check; a silent default for a missing field.

C7  text that would break the table
    Given clock fixed.
    When  a title contains "|" and a line break, then another field is updated.
    Then  the row has six cells both times and the title reads back the same.
    Catches an unescaped "|" that shifts the cells.

C8  two requirements
    Given rows a (older) and b.
    When  a is updated.
    Then  b is byte-identical; the order stays a, b.
    Catches an update that rewrites or reorders other rows.

C9  list
    Given two rows | no table.
    When  `list`.
    Then  two rows: exit 0, stdout has the path and both rows, the file is unchanged.
          no table: exit 0, stdout says there is none, no file and no folder is made.
    Catches a list that writes; a list that fails on a new project.

C10 one table per project
    Given a git repository with a linked worktree and a subdirectory.
    When  `set` runs in the worktree, then in the subdirectory.
    Then  both rows are in <main checkout>/.pm/reqc/INDEX.md.
    Must not make .pm in the worktree or in the subdirectory.
    Catches a table per worktree, which the user cannot follow.

C11 damaged table
    Given an INDEX.md with a row of five cells.
    When  `set` or `list`.
    Then  exit code not 0; stderr names the line; the file is byte-identical.
    Catches a rewrite that drops or shifts hand-damaged rows.

C12 the lock is obeyed
    Given another process holds the lock of the table; lock wait 0.3 s.
    When  `set`.
    Then  exit code not 0, stderr names the lock, the file is byte-identical;
          after the lock is released the same command succeeds.
    Catches a write with no lock.

C13 sessions at the same time
    Given an empty project.
    When  12 processes each add a different ID at the same time.
    Then  all exit 0; the table has 12 well-formed rows, one per ID.
    Catches a lost row or a torn file.

C14 a requirement that enters the table late
    Given an empty project.
    When  a new ID is set with --status building; another with --status done at 09:30.
    Then  the first row is building with End "-"; the second is done, End 09:30.
    Catches a status that is ignored for a new ID.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "track.py"
HEADER = [
    "| ID | Requirement | Status | Handler | Start | End |",
    "|---|---|---|---|---|---|",
]


def run(cwd, *argv, now=None, env_extra=None):
    """Run track.py in cwd through its command line. Returns the finished process."""
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("REQC_TRACK_") and not k.startswith("GIT_")
    }
    if now is not None:
        env["REQC_TRACK_NOW"] = now
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *argv],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env=env,
    )


def index_path(root):
    return Path(root) / ".pm" / "reqc" / "INDEX.md"


def table_lines(root):
    """The table lines of INDEX.md, as written."""
    text = index_path(root).read_text(encoding="utf-8")
    return [line for line in text.splitlines() if line.startswith("|")]


def cells(line):
    """The cells of one table line. A "|" inside a cell is written as "\\|"."""
    assert line.startswith("| ") and line.endswith(" |"), line
    parts, current, i = [], "", 0
    body = line[2:-2]
    while i < len(body):
        if body[i] == "\\" and i + 1 < len(body) and body[i + 1] == "|":
            current += "|"
            i += 2
        elif body.startswith(" | ", i):
            parts.append(current)
            current = ""
            i += 3
        else:
            current += body[i]
            i += 1
    parts.append(current)
    return parts


class TrackCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()

    def ok(self, proc):
        self.assertEqual(proc.returncode, 0, f"stdout={proc.stdout!r} stderr={proc.stderr!r}")
        return proc


class NewRequirement(TrackCase):
    def test_c1_new_requirement_gets_a_row_with_start_and_default_status(self):
        proc = self.ok(
            run(
                self.root,
                "set", "auto-recon", "--title", "自动对账", "--handler", "需求讨论",
                now="2026-11-17 09:10",
            )
        )
        row = "| auto-recon | 自动对账 | clarifying | 需求讨论 | 2026-11-17 09:10 | - |"
        self.assertTrue(index_path(self.root).is_file(), "the table was not made")
        self.assertEqual(table_lines(self.root), HEADER + [row])
        self.assertIn(str(index_path(self.root)), proc.stdout)
        self.assertIn(row, proc.stdout)

    def test_c14_a_new_requirement_can_enter_with_a_later_status(self):
        self.ok(run(self.root, "set", "late-one", "--title", "补录", "--handler", "实现者 2", "--status", "building", now="2026-11-17 09:10"))
        self.ok(run(self.root, "set", "old-one", "--title", "旧需求", "--handler", "调度", "--status", "done", now="2026-11-17 09:30"))
        self.assertEqual(
            table_lines(self.root),
            HEADER
            + [
                "| late-one | 补录 | building | 实现者 2 | 2026-11-17 09:10 | - |",
                "| old-one | 旧需求 | done | 调度 | 2026-11-17 09:30 | 2026-11-17 09:30 |",
            ],
        )

    def test_c2_start_comes_from_the_local_clock(self):
        from datetime import datetime

        before = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.ok(run(self.root, "set", "clock-check", "--title", "t", "--handler", "h"))
        after = datetime.now().strftime("%Y-%m-%d %H:%M")
        start = cells(table_lines(self.root)[2])[4]
        self.assertRegex(start, r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
        self.assertTrue(before <= start <= after, f"{before} <= {start} <= {after}")


class Update(TrackCase):
    def add(self, rid="auto-recon", title="自动对账", handler="需求讨论", now="2026-11-17 09:10"):
        self.ok(run(self.root, "set", rid, "--title", title, "--handler", handler, now=now))

    def test_c3_update_changes_only_the_given_fields_and_keeps_start(self):
        self.add()
        proc = self.ok(
            run(
                self.root,
                "set", "auto-recon", "--status", "confirmed", "--handler", "架构师",
                now="2026-11-18 10:00",
            )
        )
        row = "| auto-recon | 自动对账 | confirmed | 架构师 | 2026-11-17 09:10 | - |"
        self.assertEqual(table_lines(self.root), HEADER + [row])
        self.assertIn(row, proc.stdout)

    def end_is_stamped_once(self, final_status):
        self.add()
        self.ok(run(self.root, "set", "auto-recon", "--status", "building", now="2026-11-18 10:00"))
        self.ok(run(self.root, "set", "auto-recon", "--status", final_status, now="2026-11-20 16:30"))
        row = f"| auto-recon | 自动对账 | {final_status} | 需求讨论 | 2026-11-17 09:10 | 2026-11-20 16:30 |"
        self.assertEqual(table_lines(self.root), HEADER + [row])
        self.ok(run(self.root, "set", "auto-recon", "--status", final_status, now="2026-11-21 08:00"))
        self.assertEqual(table_lines(self.root), HEADER + [row])

    def test_c4_done_stamps_the_end_time_once(self):
        self.end_is_stamped_once("done")

    def test_c4_dropped_stamps_the_end_time_once(self):
        self.end_is_stamped_once("dropped")

    def test_c5_a_requirement_that_opens_again_has_no_end_time(self):
        self.add()
        self.ok(run(self.root, "set", "auto-recon", "--status", "done", now="2026-11-20 16:30"))
        self.assertEqual(cells(table_lines(self.root)[2])[5], "2026-11-20 16:30")
        self.ok(run(self.root, "set", "auto-recon", "--status", "building", now="2026-11-22 09:00"))
        row = "| auto-recon | 自动对账 | building | 需求讨论 | 2026-11-17 09:10 | - |"
        self.assertEqual(table_lines(self.root), HEADER + [row])

    def test_c7_a_bar_or_a_line_break_in_a_cell_does_not_break_the_table(self):
        self.ok(
            run(
                self.root,
                "set", "export-fix", "--title", "导出 A|B\n第二行", "--handler", "实现者 1|2",
                now="2026-11-17 09:10",
            )
        )
        expected = ["export-fix", "导出 A|B 第二行", "clarifying", "实现者 1|2", "2026-11-17 09:10", "-"]
        lines = table_lines(self.root)
        self.assertEqual(len(lines), 3)
        self.assertEqual(cells(lines[2]), expected)
        self.ok(run(self.root, "set", "export-fix", "--status", "confirmed", now="2026-11-18 10:00"))
        expected[2] = "confirmed"
        lines = table_lines(self.root)
        self.assertEqual(len(lines), 3)
        self.assertEqual(cells(lines[2]), expected)

    def test_c8_an_update_leaves_the_other_rows_and_the_order_unchanged(self):
        self.add("aaa-first", "第一个", "会话 A", now="2026-11-17 09:10")
        self.add("bbb-second", "第二个", "会话 B", now="2026-11-17 11:00")
        self.ok(run(self.root, "set", "aaa-first", "--status", "done", now="2026-11-19 12:00"))
        self.assertEqual(
            table_lines(self.root),
            HEADER
            + [
                "| aaa-first | 第一个 | done | 会话 A | 2026-11-17 09:10 | 2026-11-19 12:00 |",
                "| bbb-second | 第二个 | clarifying | 会话 B | 2026-11-17 11:00 | - |",
            ],
        )

    def test_c9_list_shows_the_path_and_every_row_and_writes_nothing(self):
        self.add("aaa-first", "第一个", "会话 A", now="2026-11-17 09:10")
        self.add("bbb-second", "第二个", "会话 B", now="2026-11-17 11:00")
        before = index_path(self.root).read_bytes()
        proc = self.ok(run(self.root, "list", now="2026-11-19 12:00"))
        self.assertIn(str(index_path(self.root)), proc.stdout)
        shown = [line for line in proc.stdout.splitlines() if line.startswith("|")]
        self.assertEqual(
            shown,
            HEADER
            + [
                "| aaa-first | 第一个 | clarifying | 会话 A | 2026-11-17 09:10 | - |",
                "| bbb-second | 第二个 | clarifying | 会话 B | 2026-11-17 11:00 | - |",
            ],
        )
        self.assertEqual(index_path(self.root).read_bytes(), before)

    def test_c9_list_with_no_table_says_so_and_makes_nothing(self):
        proc = self.ok(run(self.root, "list"))
        self.assertIn("no requirement", proc.stdout)
        self.assertIn(str(index_path(self.root)), proc.stdout)
        self.assertEqual(list(self.root.iterdir()), [])


def git(cwd, *argv):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(
        ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", *argv],
        cwd=str(cwd), check=True, capture_output=True, text=True, env=env,
    )


class OneTablePerProject(TrackCase):
    def test_c10_a_worktree_and_a_subdirectory_write_to_the_main_checkout(self):
        main = self.root / "main"
        worktree = self.root / "wt"
        deep = main / "src" / "deep"
        deep.mkdir(parents=True)
        git(main, "init", "-q", "-b", "main")
        git(main, "commit", "-q", "--allow-empty", "-m", "init")
        git(main, "worktree", "add", "-q", "-b", "feature", str(worktree))

        first = self.ok(run(worktree, "set", "from-worktree", "--title", "一", "--handler", "实现者 1", now="2026-11-17 09:10"))
        second = self.ok(run(deep, "set", "from-subdir", "--title", "二", "--handler", "实现者 2", now="2026-11-17 09:20"))

        self.assertTrue(index_path(main).is_file(), "no table in the main checkout")
        self.assertEqual(
            table_lines(main),
            HEADER
            + [
                "| from-worktree | 一 | clarifying | 实现者 1 | 2026-11-17 09:10 | - |",
                "| from-subdir | 二 | clarifying | 实现者 2 | 2026-11-17 09:20 | - |",
            ],
        )
        self.assertIn(str(index_path(main)), first.stdout)
        self.assertIn(str(index_path(main)), second.stdout)
        self.assertFalse((worktree / ".pm").exists(), "a table was made in the worktree")
        self.assertFalse((deep / ".pm").exists(), "a table was made in the subdirectory")
        self.assertFalse((main / "src" / ".pm").exists())


class DamagedTable(unittest.TestCase):
    GOOD_ROW = "| auto-recon | 自动对账 | clarifying | 需求讨论 | 2026-11-17 09:10 | - |"
    DAMAGED = [
        (
            "a row of five cells",
            "\n".join(["# Requirement tracking", ""] + HEADER + [GOOD_ROW, "| export-fix | 导出 | building | 实现者 1 | - |"]) + "\n",
            "line 6",
        ),
        (
            "a header with other columns",
            "\n".join(["| ID | 任务 | 处理人 | 状态 | 备注 |", "|---|---|---|---|---|", "| 1 | x | y | z | - |"]) + "\n",
            "line 1",
        ),
    ]
    COMMANDS = [
        ["set", "auto-recon", "--status", "confirmed"],
        ["set", "new-one", "--title", "t", "--handler", "h"],
        ["list"],
    ]

    def test_c11_a_damaged_table_is_refused_and_not_rewritten(self):
        for name, content, where in self.DAMAGED:
            for argv in self.COMMANDS:
                with self.subTest(name, argv=argv), tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp).resolve()
                    index_path(root).parent.mkdir(parents=True)
                    index_path(root).write_text(content, encoding="utf-8")
                    before = index_path(root).read_bytes()
                    proc = run(root, *argv, now="2026-11-18 10:00")
                    self.assertNotEqual(proc.returncode, 0, proc.stdout)
                    self.assertIn(where, proc.stderr)
                    self.assertNotIn("Traceback", proc.stderr)
                    self.assertEqual(index_path(root).read_bytes(), before)


class Lock(TrackCase):
    def test_c12_a_held_lock_stops_the_write_until_it_is_free(self):
        import fcntl

        self.ok(run(self.root, "set", "auto-recon", "--title", "自动对账", "--handler", "需求讨论", now="2026-11-17 09:10"))
        before = index_path(self.root).read_bytes()
        lock_path = index_path(self.root).parent / ".INDEX.lock"
        argv = ["set", "auto-recon", "--status", "confirmed"]
        with open(lock_path, "a") as holder:
            fcntl.flock(holder, fcntl.LOCK_EX)
            proc = run(self.root, *argv, now="2026-11-18 10:00", env_extra={"REQC_TRACK_LOCK_WAIT": "0.3"})
            self.assertNotEqual(proc.returncode, 0, proc.stdout)
            self.assertIn("lock", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertEqual(index_path(self.root).read_bytes(), before)
            fcntl.flock(holder, fcntl.LOCK_UN)
        self.ok(run(self.root, *argv, now="2026-11-18 10:00", env_extra={"REQC_TRACK_LOCK_WAIT": "0.3"}))
        self.assertEqual(
            table_lines(self.root),
            HEADER + ["| auto-recon | 自动对账 | confirmed | 需求讨论 | 2026-11-17 09:10 | - |"],
        )

    def test_c13_sessions_that_write_at_the_same_time_lose_no_row(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("REQC_TRACK_", "GIT_"))}
        env["REQC_TRACK_NOW"] = "2026-11-17 09:10"
        ids = [f"req-{n:02d}" for n in range(12)]
        procs = [
            subprocess.Popen(
                [sys.executable, str(SCRIPT), "set", rid, "--title", f"需求 {rid}", "--handler", f"会话 {rid}"],
                cwd=str(self.root), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            for rid in ids
        ]
        for proc in procs:
            _, err = proc.communicate(timeout=60)
            self.assertEqual(proc.returncode, 0, err)
        lines = table_lines(self.root)
        self.assertEqual(lines[:2], HEADER)
        expected = sorted(
            f"| {rid} | 需求 {rid} | clarifying | 会话 {rid} | 2026-11-17 09:10 | - |" for rid in ids
        )
        self.assertEqual(sorted(lines[2:]), expected)
        self.assertEqual(
            sorted(p.name for p in index_path(self.root).parent.iterdir()), [".INDEX.lock", "INDEX.md"]
        )


STATUSES = ["clarifying", "confirmed", "designing", "building", "verifying", "done", "dropped"]


class RefusedInput(unittest.TestCase):
    REFUSED = [
        ("unknown status", ["set", "auto-recon", "--status", "finished"], ["finished"] + STATUSES),
        ("new ID with unknown status", ["set", "new-one", "--title", "t", "--handler", "h", "--status", "finished"], ["finished"]),
        ("new ID with no title", ["set", "new-one", "--handler", "h"], ["--title"]),
        ("new ID with no handler", ["set", "new-one", "--title", "t"], ["--handler"]),
        ("known ID with no field", ["set", "auto-recon"], ["nothing to change"]),
        ("ID with a space", ["set", "bad id", "--title", "t", "--handler", "h"], ["ID"]),
        ("ID with a slash", ["set", "a/b", "--title", "t", "--handler", "h"], ["ID"]),
        ("ID with a bar", ["set", "a|b", "--title", "t", "--handler", "h"], ["ID"]),
        ("empty title", ["set", "new-one", "--title", " ", "--handler", "h"], ["--title"]),
        ("empty handler", ["set", "auto-recon", "--handler", ""], ["--handler"]),
    ]

    def test_c6_refused_input_changes_nothing(self):
        for name, argv, words in self.REFUSED:
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                first = run(root, "set", "auto-recon", "--title", "自动对账", "--handler", "需求讨论", now="2026-11-17 09:10")
                self.assertEqual(first.returncode, 0, first.stderr)
                before = index_path(root).read_bytes()
                proc = run(root, *argv, now="2026-11-18 10:00")
                self.assertNotEqual(proc.returncode, 0, proc.stdout)
                for word in words:
                    self.assertIn(word, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertEqual(index_path(root).read_bytes(), before)

    def test_c6_refused_input_in_a_new_project_makes_no_file_and_no_folder(self):
        for argv in (["set", "new-one", "--handler", "h"], ["set", "new-one", "--title", "t", "--handler", "h", "--status", "finished"]):
            with self.subTest(argv=argv), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                proc = run(root, *argv, now="2026-11-18 10:00")
                self.assertNotEqual(proc.returncode, 0, proc.stdout)
                self.assertEqual(list(root.iterdir()), [])

    def test_c6_every_status_of_the_list_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            run(root, "set", "auto-recon", "--title", "自动对账", "--handler", "需求讨论", now="2026-11-17 09:10")
            for status in STATUSES:
                proc = run(root, "set", "auto-recon", "--status", status, now="2026-11-18 10:00")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(cells(table_lines(root)[2])[2], status)


if __name__ == "__main__":
    unittest.main()
