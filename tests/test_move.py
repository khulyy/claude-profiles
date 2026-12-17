# SPDX-License-Identifier: MIT
"""Tests for lib/move-project.py. They run on a throwaway HOME with made-up conversations. They never touch real Claude data."""
import importlib.machinery
import importlib.util
import json
import os
import re
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("cmp", os.path.join(HERE, "..", "lib", "move-project.py"))
spec = importlib.util.spec_from_loader("cmp", loader)
cmp = importlib.util.module_from_spec(spec)
loader.exec_module(cmp)


def enc(p):
    return re.sub(r"[^A-Za-z0-9]", "-", p)


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.realpath(self.tmp.name)
        self.old_env = dict(os.environ)
        os.environ["HOME"] = self.home
        os.environ["CLAUDE_PROFILES_HOME"] = os.path.join(self.home, "acc")
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(self.old_env)))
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
        open(os.path.join(self.old, "f.txt"), "w").write("data")
        os.makedirs(self.projects)
        for p in (self.old, self.sub, self.sibling):
            os.makedirs(os.path.join(self.projects, enc(p)))
            open(os.path.join(self.projects, enc(p), "s.jsonl"), "w").write("{}")
        self.m1 = self.meta("Claude", "a", "local_1", self.old, compact=True)
        self.m2 = self.meta("Claude-Other", "b", "local_2", self.sub, compact=False)
        self.m3 = self.meta("Claude", "a", "local_3", self.sibling, compact=True)
        json.dump({"x": 1, "projects": {self.old: {"t": 1}, self.sibling: {"t": 2}}}, open(self.cj, "w"))
        open(self.map, "w").write("# comment\n%s\twork\n%s\tother\n" % (self.old, self.sibling))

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
        return open(p, encoding="utf-8").read()

    def snapshot(self):
        out = {}
        for root in (self.support, self.projects, self.old, self.home + "/WS"):
            for cur, _, files in os.walk(root):
                for f in files:
                    out[os.path.join(cur, f)] = open(os.path.join(cur, f), "rb").read()
        for f in (self.cj, self.map):
            out[f] = open(f, "rb").read()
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
        cj = json.load(open(self.cj))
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

    def test_refuses_nested_paths(self):
        self.assertEqual(self.run_tool(new=self.old + "/inner"), 1)

    def test_refuses_while_claude_runs(self):
        real = cmp.running_profiles
        cmp.running_profiles = lambda support: {os.path.join(self.support, "Claude")}
        self.addCleanup(setattr, cmp, "running_profiles", real)
        before = self.snapshot()
        self.assertEqual(self.run_tool("--apply"), 1)
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.run_tool("--apply", "--force"), 0)


    def test_finds_adopted_profiles_through_their_meta_file(self):
        # a profile that adopted folders outside the usual places (claude-profiles add --data-dir/--config-dir)
        data = os.path.join(self.home, "elsewhere", "data")
        cfg = os.path.join(self.home, "elsewhere", "cfg")
        pdir = os.path.join(self.home, "acc", "profiles", "x")
        os.makedirs(pdir)
        with open(os.path.join(pdir, "meta"), "w") as f:
            f.write("title=X\ndata_dir=%s\nconfig_dir=%s\n" % (data, cfg))
        d = os.path.join(data, "claude-code-sessions", "a", "org")
        os.makedirs(d)
        rec = os.path.join(d, "local_9.json")
        json.dump({"cwd": self.old, "n": 1}, open(rec, "w"), ensure_ascii=False, separators=(",", ":"))
        os.makedirs(os.path.join(cfg, "projects", enc(self.old)))
        json.dump({"projects": {self.old: {}}}, open(os.path.join(cfg, ".claude.json"), "w"))
        os.environ["CLAUDE_PROFILES_DATA_ROOT"] = self.support
        self.assertEqual(cmp.main([self.old, self.new, "--apply", "--backup-dir", self.bk]), 0)
        self.assertEqual(json.load(open(rec))["cwd"], self.new)
        self.assertTrue(os.path.isdir(os.path.join(cfg, "projects", enc(self.new))))
        self.assertEqual(list(json.load(open(os.path.join(cfg, ".claude.json")))["projects"]), [self.new])
        # and the default places were found as well, with no overrides given
        self.assertEqual(json.loads(self.read(self.m1))["cwd"], self.new)
        self.assertTrue(os.path.isdir(os.path.join(self.projects, enc(self.new))))


if __name__ == "__main__":
    unittest.main()
