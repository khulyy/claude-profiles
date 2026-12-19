# SPDX-License-Identifier: MIT
"""Tests for lib/move-project.py. They run on a throwaway HOME with made-up conversations. They never touch real Claude data."""
import importlib.machinery
import importlib.util
import json
import os
import io
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("cmp", os.path.join(HERE, "..", "lib", "move-project.py"))
spec = importlib.util.spec_from_loader("cmp", loader)
cmp = importlib.util.module_from_spec(spec)
loader.exec_module(cmp)


def enc(p):
    return re.sub(r"[^A-Za-z0-9]", "-", p)


def put(path, text, **kw):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def slurp(path, mode="r"):
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        return f.read()


def jload(path):
    return json.loads(slurp(path))


def jput(path, obj, **kw):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, **kw)


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.realpath(self.tmp.name)
        self.old_env = dict(os.environ)
        os.environ["HOME"] = self.home
        os.environ["CLAUDE_PROFILES_HOME"] = os.path.join(self.home, "acc")
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(self.old_env)))
        real_users = cmp.cwd_users
        cmp.cwd_users = lambda root: []            # tests that care about running programs set their own
        self.addCleanup(setattr, cmp, "cwd_users", real_users)
        self.real_cwd_users = real_users
        self.support = os.path.join(self.home, "Support")
        self.projects = os.path.join(self.home, ".claude", "projects")
        self.cj = os.path.join(self.home, ".claude.json")
        self.map = os.path.join(self.home, "map.tsv")
        self.bk = os.path.join(self.home, "bk")
        self.old = os.path.join(self.home, "WS", "شركة", "my proj")
        self.new = os.path.join(self.home, "WS", "tm", "code", "my-proj")
        self.sub = self.old + "/app"
        self.sibling = self.old + "-two"          # shares a prefix; must stay untouched
        for d in (self.old, self.sub, self.sibling):
            os.makedirs(d)
        put(os.path.join(self.old, "f.txt"), "data")
        os.makedirs(self.projects)
        for p in (self.old, self.sub, self.sibling):
            os.makedirs(os.path.join(self.projects, enc(p)))
            put(os.path.join(self.projects, enc(p), "s.jsonl"), "{}")
        self.m1 = self.meta("Claude", "a", "local_1", self.old, compact=True)
        self.m2 = self.meta("Claude-Other", "b", "local_2", self.sub, compact=False)
        self.m3 = self.meta("Claude", "a", "local_3", self.sibling, compact=True)
        jput(self.cj, {"x": 1, "projects": {self.old: {"t": 1}, self.sibling: {"t": 2}}})
        put(self.map, "# comment\n%s\twork\n%s\tother\n" % (self.old, self.sibling))

    def meta(self, prof, acct, name, cwd, compact):
        d = os.path.join(self.support, prof, "claude-code-sessions", acct, "org")
        os.makedirs(d, exist_ok=True)
        o = {"sessionId": name, "cwd": cwd, "originCwd": cwd, "title": "عنوان",
             "folderPlace": {"cwd": cwd, "realPath": cwd}, "n": [cwd + "/x", "keep"]}
        p = os.path.join(d, name + ".json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(json.dumps(o, ensure_ascii=False, separators=(",", ":") if compact else (", ", ": ")))
        return p

    def run_tool(self, *extra, old=None, new=None):
        return cmp.main([old or self.old, new or self.new, "--support", self.support,
                         "--projects", self.projects, "--claude-json", self.cj,
                         "--map", self.map, "--backup-dir", self.bk, *extra])

    def read(self, p):
        return slurp(p)

    def snapshot(self):
        out = {}
        for root in (self.support, self.projects, self.old, self.home + "/WS"):
            for cur, _, files in os.walk(root):
                for f in files:
                    out[os.path.join(cur, f)] = slurp(os.path.join(cur, f), "rb")
        for f in (self.cj, self.map):
            out[f] = slurp(f, "rb")
        return out


class Tests(Env):
    def test_dry_run_changes_nothing(self):
        before = self.snapshot()
        self.assertEqual(self.run_tool(), 0)
        self.assertEqual(before, self.snapshot())
        self.assertFalse(os.path.exists(self.new))

    def test_apply_moves_everything(self):
        self.assertEqual(self.run_tool("--apply"), 0)
        self.assertTrue(os.path.isfile(os.path.join(self.new, "f.txt")))
        self.assertFalse(os.path.exists(self.old))
        d1 = json.loads(self.read(self.m1))
        self.assertEqual((d1["cwd"], d1["originCwd"], d1["folderPlace"]["realPath"]), (self.new,) * 3)
        self.assertEqual(d1["title"], "عنوان")
        d2 = json.loads(self.read(self.m2))
        self.assertEqual(d2["cwd"], self.new + "/app")          # another profile, a sub-folder
        self.assertEqual(d2["n"], [self.new + "/app/x", "keep"])
        self.assertEqual(json.loads(self.read(self.m3))["cwd"], self.sibling)   # unrelated, same prefix
        for p in (self.new, self.new + "/app"):
            self.assertTrue(os.path.isdir(os.path.join(self.projects, enc(p))))
        self.assertFalse(os.path.exists(os.path.join(self.projects, enc(self.old))))
        self.assertTrue(os.path.isdir(os.path.join(self.projects, enc(self.sibling))))
        cj = jload(self.cj)
        self.assertEqual(set(cj["projects"]), {self.new, self.sibling})
        self.assertEqual(cj["x"], 1)
        self.assertEqual(self.read(self.map), "# comment\n%s\twork\n%s\tother\n" % (self.new, self.sibling))

    def test_format_is_kept(self):
        self.run_tool("--apply")
        self.assertNotIn(", ", self.read(self.m1))     # compact file stays compact
        self.assertIn('": ', self.read(self.m2))       # spaced file stays spaced

    def test_undo_restores_everything(self):
        before = self.snapshot()
        self.run_tool("--apply")
        b = os.path.join(self.bk, sorted(os.listdir(self.bk))[0])
        self.assertEqual(cmp.main(["--undo", b]), 0)
        self.assertEqual(before, self.snapshot())

    def test_refs_only_after_manual_move(self):
        os.makedirs(os.path.dirname(self.new))
        os.rename(self.old, self.new)
        self.assertEqual(self.run_tool("--apply", "--refs-only"), 0)
        self.assertEqual(json.loads(self.read(self.m1))["cwd"], self.new)
        self.assertTrue(os.path.isdir(os.path.join(self.projects, enc(self.new + "/app"))))

    def test_refuses_existing_destination(self):
        os.makedirs(self.new)
        before = self.snapshot()
        self.assertEqual(self.run_tool("--apply"), 1)
        self.assertEqual(before, self.snapshot())

    def test_refuses_when_transcript_folder_would_be_overwritten(self):
        os.makedirs(os.path.join(self.projects, enc(self.new)))
        before = self.snapshot()
        self.assertEqual(self.run_tool("--apply"), 1)
        self.assertEqual(before, self.snapshot())
        self.assertTrue(os.path.isdir(self.old))

    def test_rolls_back_when_a_step_fails(self):
        real = cmp.verify
        cmp.verify = lambda plan: ["forced failure"]
        self.addCleanup(setattr, cmp, "verify", real)
        before = self.snapshot()
        self.assertEqual(self.run_tool("--apply"), 1)
        self.assertEqual(before, self.snapshot())
        self.assertTrue(os.path.isdir(self.old))
        self.assertFalse(os.path.exists(self.new))

    def test_refuses_when_new_is_a_parent_of_old(self):
        self.assertEqual(self.run_tool(new=os.path.dirname(self.old)), 1)

    def test_refs_only_cannot_be_used_for_a_move_into_a_sub_folder(self):
        os.makedirs(self.old + "/code")
        self.assertEqual(self.run_tool("--refs-only", new=self.old + "/code"), 1)

    def test_refuses_while_claude_runs(self):
        real = cmp.running_profiles
        cmp.running_profiles = lambda support: {os.path.join(self.support, "Claude")}
        self.addCleanup(setattr, cmp, "running_profiles", real)
        before = self.snapshot()
        self.assertEqual(self.run_tool("--apply"), 1)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.run_tool("--apply", "--force"), 0)


    def test_finds_adopted_profiles_passed_in_by_the_shell(self):
        # a profile that adopted folders outside the usual places (claude-profiles add --data-dir/--config-dir);
        # `claude-profiles move` reads the profile files and hands the folders over in CLAUDE_PROFILES_DIRS
        data = os.path.join(self.home, "elsewhere", "data")
        cfg = os.path.join(self.home, "elsewhere", "cfg")
        os.environ["CLAUDE_PROFILES_DIRS"] = "%s\t%s\n" % (data, cfg)
        d = os.path.join(data, "claude-code-sessions", "a", "org")
        os.makedirs(d)
        rec = os.path.join(d, "local_9.json")
        jput(rec, {"cwd": self.old, "n": 1}, ensure_ascii=False, separators=(",", ":"))
        os.makedirs(os.path.join(cfg, "projects", enc(self.old)))
        jput(os.path.join(cfg, ".claude.json"), {"projects": {self.old: {}}})
        os.environ["CLAUDE_PROFILES_DATA_ROOT"] = self.support
        self.assertEqual(cmp.main([self.old, self.new, "--apply", "--backup-dir", self.bk]), 0)
        self.assertEqual(jload(rec)["cwd"], self.new)
        self.assertTrue(os.path.isdir(os.path.join(cfg, "projects", enc(self.new))))
        self.assertEqual(list(jload(os.path.join(cfg, ".claude.json"))["projects"]), [self.new])
        # and the default places were found as well, with no overrides given
        self.assertEqual(json.loads(self.read(self.m1))["cwd"], self.new)
        self.assertTrue(os.path.isdir(os.path.join(self.projects, enc(self.new))))

    # ---- sub-folders at any depth, and what the tool cannot match ---------------------------------

    def test_deep_subfolders_are_found(self):
        deep = self.old + "/a/b/c/d/e/f"
        os.makedirs(deep)
        os.makedirs(os.path.join(self.projects, enc(deep)))        # CLI-only history: no Desktop record mentions it
        self.assertEqual(self.run_tool("--apply"), 0)
        self.assertTrue(os.path.isdir(os.path.join(self.projects, enc(self.new + "/a/b/c/d/e/f"))))
        self.assertFalse(os.path.isdir(os.path.join(self.projects, enc(deep))))

    def test_unmatched_transcript_folders_are_reported_and_left_alone(self):
        gone = self.old + "/deleted-long-ago"                      # no such folder on disk any more
        os.makedirs(os.path.join(self.projects, enc(gone)))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.run_tool("--apply"), 0)
        self.assertIn("left untouched", out.getvalue())
        self.assertTrue(os.path.isdir(os.path.join(self.projects, enc(gone))))

    # ---- letter-case renames -----------------------------------------------------------------------

    def test_rename_that_only_changes_letter_case(self):
        new = os.path.join(os.path.dirname(self.old), "My Proj")
        if not os.path.exists(os.path.join(os.path.dirname(self.old), "MY PROJ")):
            self.skipTest("this volume is case-sensitive")
        self.assertEqual(self.run_tool("--apply", new=new), 0)
        self.assertIn("My Proj", os.listdir(os.path.dirname(self.old)))
        self.assertNotIn("my proj", os.listdir(os.path.dirname(self.old)))
        self.assertEqual(jload(self.m1)["cwd"], new)
        names = os.listdir(self.projects)
        self.assertIn(enc(new), names)
        self.assertNotIn(enc(self.old), names)

    def test_case_only_rename_can_be_undone(self):
        new = os.path.join(os.path.dirname(self.old), "My Proj")
        if not os.path.exists(os.path.join(os.path.dirname(self.old), "MY PROJ")):
            self.skipTest("this volume is case-sensitive")
        self.run_tool("--apply", new=new)
        b = os.path.join(self.bk, sorted(os.listdir(self.bk))[0])
        self.assertEqual(cmp.main(["--undo", b]), 0)
        self.assertIn("my proj", os.listdir(os.path.dirname(self.old)))
        self.assertIn(enc(self.old), os.listdir(self.projects))

    # ---- programs that are using the folder --------------------------------------------------------

    def test_refuses_while_claude_code_runs_in_the_folder(self):
        cmp.cwd_users = lambda root: [("4242", "claude")]
        before = self.snapshot()
        self.assertEqual(self.run_tool("--apply"), 1)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.run_tool("--apply", "--force"), 0)

    def test_other_programs_only_get_a_warning(self):
        cmp.cwd_users = lambda root: [("4242", "zsh")]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.run_tool("--apply"), 0)
        self.assertIn("may break", out.getvalue())

    def test_real_lsof_sees_a_program_running_in_the_folder(self):
        # a real process with its current folder inside the project: lsof must report it (as "sleep", so only a warning)
        proc = subprocess.Popen(["/bin/sleep", "30"], cwd=self.old)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.terminate)
        time.sleep(0.5)
        cmp.cwd_users = self.real_cwd_users
        self.assertIn(("%d" % proc.pid, "sleep"), cmp.cwd_users(self.old))
        self.assertEqual(self.run_tool("--apply"), 0)

    # ---- paths the tool cannot predict, and other disks ---------------------------------------------

    def test_emoji_paths_update_records_but_not_transcript_folders(self):
        old = os.path.join(self.home, "WS", "proj \U0001F600")
        os.makedirs(old)
        rec = self.meta("Claude", "a", "local_emoji", old, compact=True)
        os.makedirs(os.path.join(self.projects, enc(old)))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.run_tool("--apply", old=old, new=os.path.join(self.home, "WS", "proj-plain")), 0)
        self.assertEqual(jload(rec)["cwd"], os.path.join(self.home, "WS", "proj-plain"))
        self.assertTrue(os.path.isdir(os.path.join(self.projects, enc(old))))     # left where it was
        self.assertIn("NOT renamed", out.getvalue())

    def test_refuses_another_volume(self):
        real = cmp.same_device
        cmp.same_device = lambda a, b: False
        self.addCleanup(setattr, cmp, "same_device", real)
        before = self.snapshot()
        self.assertEqual(self.run_tool("--apply"), 1)
        self.assertEqual(before, self.snapshot())


    # ---- grouping: NEW inside OLD ------------------------------------------------------------------

    def test_move_a_project_into_a_sub_folder_of_itself(self):
        new = self.old + "/code"
        self.assertEqual(self.run_tool("--apply", new=new), 0)
        self.assertTrue(os.path.isfile(new + "/f.txt"))
        self.assertTrue(os.path.isdir(new + "/app"))                  # its own sub-folder came along
        self.assertEqual(os.listdir(self.old), ["code"])
        self.assertEqual(jload(self.m1)["cwd"], new)
        self.assertEqual(jload(self.m2)["cwd"], new + "/app")
        self.assertEqual(jload(self.m3)["cwd"], self.sibling)
        names = os.listdir(self.projects)
        self.assertIn(enc(new), names)
        self.assertIn(enc(new + "/app"), names)
        self.assertNotIn(enc(self.old), names)
        self.assertEqual(set(jload(self.cj)["projects"]), {new, self.sibling})

    def test_move_into_a_sub_folder_can_be_undone(self):
        before = self.snapshot()
        self.run_tool("--apply", new=self.old + "/code")
        b = os.path.join(self.bk, sorted(os.listdir(self.bk))[0])
        self.assertEqual(cmp.main(["--undo", b]), 0)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(sorted(os.listdir(self.old)), ["app", "f.txt"])

    def test_move_into_a_sub_folder_rolls_back_when_the_check_fails(self):
        real = cmp.verify
        cmp.verify = lambda plan: ["forced failure"]
        self.addCleanup(setattr, cmp, "verify", real)
        before = self.snapshot()
        self.assertEqual(self.run_tool("--apply", new=self.old + "/code"), 1)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(sorted(os.listdir(self.old)), ["app", "f.txt"])

    # ---- profile change warning --------------------------------------------------------------------

    def test_warns_when_the_move_changes_the_profile_of_the_folder(self):
        # self.sub inherits "work" from the rule on its parent; under the sibling it would inherit "other"
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.run_tool(old=self.sub, new=self.sibling + "/inner"), 0)
        self.assertIn("profile changes", out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.run_tool(old=self.sub, new=self.old + "/inner"), 0)      # stays under "work"
            self.assertEqual(self.run_tool(), 0)                                          # the rule itself moves along
        self.assertNotIn("profile changes", out.getvalue())


class SharedTranscriptFolder(Env):
    """Claude turns every non-Latin letter into '-', so two folders can share one transcript folder."""

    def record(self, name, sid, cwd):
        d = os.path.join(self.support, "Claude", "claude-code-sessions", "a", "org")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, name + ".json")
        jput(p, {"sessionId": name, "cliSessionId": sid, "cwd": cwd, "originCwd": cwd}, ensure_ascii=False)
        return p

    def setUp(self):
        super().setUp()
        self.a = os.path.join(self.home, "WS", "\u0627\u0628\u062c")
        self.b = os.path.join(self.home, "WS", "\u062f\u0647\u0648")
        for d in (self.a, self.b):
            os.makedirs(d)
        self.assertEqual(enc(self.a), enc(self.b))
        self.shared = os.path.join(self.projects, enc(self.a))
        os.makedirs(self.shared)
        for sid in ("sa", "sb"):
            put(os.path.join(self.shared, sid + ".jsonl"), "{}")
            os.makedirs(os.path.join(self.shared, sid))
        put(os.path.join(self.shared, "sa", "x"), "1")
        os.makedirs(os.path.join(self.shared, "memory"))
        self.ra = self.record("local_a", "sa", self.a)
        self.rb = self.record("local_b", "sb", self.b)
        self.new = os.path.join(self.home, "WS", "grp", "a-new")

    def test_only_the_sessions_of_the_moved_folder_leave_the_shared_folder(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.run_tool("--apply", old=self.a, new=self.new), 0)
        self.assertIn("shared with another folder", out.getvalue())
        moved = os.path.join(self.projects, enc(self.new))
        self.assertTrue(os.path.isfile(moved + "/sa.jsonl"))
        self.assertTrue(os.path.isfile(moved + "/sa/x"))                      # the session's own sub-folder too
        self.assertFalse(os.path.exists(self.shared + "/sa.jsonl"))
        self.assertTrue(os.path.isfile(self.shared + "/sb.jsonl"))             # the other folder keeps its session
        self.assertTrue(os.path.isdir(self.shared + "/memory"))                # no record: stays, and is reported
        self.assertEqual(jload(self.ra)["cwd"], self.new)
        self.assertEqual(jload(self.rb)["cwd"], self.b)

    def test_split_can_be_undone(self):
        before = self.snapshot2()
        self.run_tool("--apply", old=self.a, new=self.new)
        b = os.path.join(self.bk, sorted(os.listdir(self.bk))[0])
        self.assertEqual(cmp.main(["--undo", b]), 0)
        self.assertEqual(before, self.snapshot2())
        self.assertFalse(os.path.exists(os.path.join(self.projects, enc(self.new))))

    def snapshot2(self):
        out = {}
        for root in (self.support, self.projects):
            for cur, dirs, files in os.walk(root):
                for d in dirs:
                    out[os.path.join(cur, d)] = None
                for f in files:
                    out[os.path.join(cur, f)] = slurp(os.path.join(cur, f), "rb")
        return out

    def test_a_folder_that_shares_nothing_is_still_renamed_whole(self):
        # sanity: the normal path is unchanged when no other folder owns a session in the transcript folder
        os.rename(self.b, self.b + "-gone")
        self.rb = self.record("local_b", "sb", self.b + "-gone")
        self.assertEqual(self.run_tool("--apply", old=self.a, new=self.new), 0)
        self.assertTrue(os.path.isdir(os.path.join(self.projects, enc(self.new))))


if __name__ == "__main__":
    unittest.main()
