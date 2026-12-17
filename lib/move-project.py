#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""claude-profiles move: move a project folder and keep every Claude conversation attached to it.

Claude Desktop (Code tab) and the Claude Code CLI remember a conversation by the absolute path of the
folder it ran in. Move the folder by hand and the conversations still point at the old place. This tool
moves the folder and rewrites those references in one step, with a dry run first, a backup, a check
afterwards and an undo.

    claude-profiles move OLD NEW             show what would change (changes nothing)
    claude-profiles move OLD NEW --apply     do it
    claude-profiles move OLD NEW --apply --refs-only
                                            the folder is already at NEW; only fix the references
    claude-profiles move --undo BACKUP_DIR   put everything back from a backup this tool made

Close Claude Desktop (the profiles that hold conversations of that folder) before --apply.
Not affiliated with Anthropic. It edits file formats Claude does not document; a Claude update can
change them, so read the dry run and keep the backup.
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", ".next", "dist", "build", ".cache"}
ENUM_DEPTH = 3


class Fail(Exception):
    pass


def enc(path):
    """How Claude names a project's transcript folder: every character that is not a letter or digit becomes '-'."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def under(s, root):
    return s == root or s.startswith(root + "/")


def clean(p):
    return os.path.abspath(os.path.expanduser(p)).rstrip("/") or "/"


# ---------------------------------------------------------------- rewriting values

def rewrite(obj, pairs, seen):
    """Return obj with every string under an OLD path moved under its NEW path. seen collects the OLD strings."""
    if isinstance(obj, str):
        for old, new in pairs:
            if under(obj, old):
                seen.add(obj)
                return new + obj[len(old):]
        return obj
    if isinstance(obj, list):
        return [rewrite(v, pairs, seen) for v in obj]
    if isinstance(obj, dict):
        return {k: rewrite(v, pairs, seen) for k, v in obj.items()}
    return obj


def dump_like(text, obj):
    """Serialise obj the way text was written, so only the changed values differ."""
    for ascii_, kw in ((False, {"separators": (",", ":")}), (False, {"separators": (", ", ": ")}),
                       (True, {"separators": (", ", ": ")}), (True, {"separators": (",", ":")}),
                       (False, {"indent": 2}), (True, {"indent": 2})):
        if json.dumps(json.loads(text), ensure_ascii=ascii_, **kw) == text.rstrip("\n"):
            return json.dumps(obj, ensure_ascii=ascii_, **kw) + ("\n" if text.endswith("\n") else "")
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def write_atomic(path, text):
    tmp = path + ".cmp-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    st = os.stat(path)
    os.chmod(tmp, st.st_mode & 0o777)
    os.replace(tmp, path)


# ---------------------------------------------------------------- planning

class Plan:
    def __init__(self):
        self.metas = []      # (path, new_text)
        self.claude_json = []  # (path, new_text)
        self.map_file = None  # (path, new_text)
        self.renames = []    # (src_dir, dst_dir)
        self.folder_move = None
        self.profiles = set()
        self.warnings = []


def meta_value(meta_file, key):
    try:
        with open(meta_file, encoding="utf-8") as fh:
            for line in fh:
                if line.startswith(key + "="):
                    return line[len(key) + 1:].rstrip("\n")
    except OSError:
        pass
    return ""


def profile_dirs(base):
    """(data_dir, config_dir) of every profile made by claude-profiles; its meta file is the source of truth."""
    out = []
    for meta in sorted(glob.glob(os.path.join(base, "profiles", "*", "meta"))):
        pdir = os.path.dirname(meta)
        out.append((meta_value(meta, "data_dir"), meta_value(meta, "config_dir") or os.path.join(pdir, "config")))
    return out


def session_roots(support, base):
    """Every Claude Desktop data folder that may hold conversation records."""
    roots = sorted(glob.glob(os.path.join(support, "Claude*")))
    roots += [d for d, _ in profile_dirs(base) if d and d not in roots]
    return roots


def default_projects_dirs(home, base):
    dirs = [os.path.join(home, ".claude", "projects")]
    dirs += [os.path.join(c, "projects") for _, c in profile_dirs(base)]
    return [d for d in dirs if os.path.isdir(d)]


def default_claude_json(home, base):
    files = [os.path.join(home, ".claude.json"), os.path.join(home, ".claude", ".claude.json")]
    files += [os.path.join(c, ".claude.json") for _, c in profile_dirs(base)]
    return [f for f in files if os.path.isfile(f)]


def enumerate_old_paths(root_on_disk, root_old, extra):
    """Every folder path (as it is called under OLD) whose transcript folder may need renaming."""
    found = set(extra)
    found.add(root_old)
    if os.path.isdir(root_on_disk):
        base_depth = root_on_disk.rstrip("/").count("/")
        for cur, dirs, _ in os.walk(root_on_disk):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            if cur.count("/") - base_depth >= ENUM_DEPTH:
                dirs[:] = []
            found.add(root_old + cur[len(root_on_disk):])
    return found


def build_plan(a):
    home = os.path.expanduser("~")
    base = os.environ.get("CLAUDE_PROFILES_HOME") or os.path.join(home, ".claude-profiles")
    support = clean(a.support or os.environ.get("CLAUDE_PROFILES_DATA_ROOT")
                    or os.path.join(home, "Library", "Application Support"))
    old, new = clean(a.old), clean(a.new)
    if old == new:
        raise Fail("OLD and NEW are the same")
    if under(new, old) or under(old, new):
        raise Fail("one path is inside the other")
    plan = Plan()
    plan.old, plan.new, plan.base, plan.support = old, new, base, support

    if a.refs_only:
        if not os.path.isdir(new):
            plan.warnings.append("--refs-only but %s does not exist (yet)" % new)
        if os.path.exists(old):
            raise Fail("--refs-only: %s still exists; the folder was not moved yet" % old)
    else:
        if not os.path.isdir(old):
            raise Fail("not a folder: %s" % old)
        if os.path.exists(new):
            raise Fail("already exists: %s" % new)
        plan.folder_move = (old, new)

    pairs = [(old, new)]
    real_old = os.path.realpath(old) if os.path.exists(old) else old
    if real_old != old:
        pairs.append((real_old, os.path.realpath(os.path.dirname(new)) + "/" + os.path.basename(new)))

    seen = set()
    # 1. conversation records of every Claude Desktop profile
    for root in session_roots(support, base):
        for f in sorted(glob.glob(os.path.join(root, "claude-code-sessions", "*", "*", "local_*.json"))):
            try:
                with open(f, encoding="utf-8") as fh:
                    text = fh.read()
                obj = json.loads(text)
            except (OSError, ValueError):
                plan.warnings.append("unreadable, skipped: %s" % f)
                continue
            s = set()
            new_obj = rewrite(obj, pairs, s)
            if s:
                seen |= s
                plan.metas.append((f, dump_like(text, new_obj)))
                plan.profiles.add(root)

    # 2. path-keyed state in .claude.json files (trust and per-project settings)
    cj = a.claude_json if a.claude_json else default_claude_json(home, base)
    for f in cj:
        try:
            with open(f, encoding="utf-8") as fh:
                text = fh.read()
            obj = json.loads(text)
        except (OSError, ValueError):
            plan.warnings.append("unreadable, skipped: %s" % f)
            continue
        projects = obj.get("projects")
        if not isinstance(projects, dict):
            continue
        moved, changed = {}, False
        for k, v in projects.items():
            nk = k
            for o, n in pairs:
                if under(k, o):
                    nk = n + k[len(o):]
                    changed = True
                    seen.add(k)
                    break
            if nk in moved:
                plan.warnings.append("%s: %s already has an entry; keeping the existing one" % (f, nk))
                continue
            moved[nk] = v
        if changed:
            obj["projects"] = moved
            plan.claude_json.append((f, dump_like(text, obj)))

    # 3. folder map (map.tsv)
    mf = a.map if a.map else os.path.join(base, "map.tsv")
    if os.path.isfile(mf):
        with open(mf, encoding="utf-8") as fh:
            lines = fh.read().split("\n")
        out, changed = [], False
        for ln in lines:
            if ln and not ln.startswith("#"):
                p, _, rest = ln.partition("\t")
                for o, n in pairs:
                    if under(p, o):
                        ln = n + p[len(o):] + ("\t" + rest if rest else "")
                        changed = True
                        break
            out.append(ln)
        if changed:
            plan.map_file = (mf, "\n".join(out))

    # 4. transcript folders (~/.claude/projects/<encoded path>)
    pdirs = a.projects if a.projects else default_projects_dirs(home, base)
    root_on_disk = new if a.refs_only else old
    cands = enumerate_old_paths(root_on_disk, old if not a.refs_only else old, seen)
    cands = {c for c in cands if under(c, old)}
    taken = set()
    for pd in pdirs:
        for c in sorted(cands):
            src = os.path.join(pd, enc(c))
            dst = os.path.join(pd, enc(new + c[len(old):]))
            if src == dst or not os.path.isdir(src):
                continue
            if os.path.exists(dst) or dst in taken:
                raise Fail("transcript folder already exists, would be overwritten: %s" % dst)
            taken.add(dst)
            plan.renames.append((src, dst))
    return plan


# ---------------------------------------------------------------- running Claude

def running_profiles(support):
    """Profile folders of Claude Desktop instances that are running right now."""
    try:
        out = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True).stdout
    except OSError:
        return set()
    default = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Claude")
    found = set()
    for line in out.splitlines():
        if "/Contents/MacOS/Claude" not in line or "Helper" in line or " --type=" in line:
            continue
        m = re.search(r"--user-data-dir=(.*?)(?= --|$)", line)
        found.add(os.path.normpath(m.group(1)) if m else default)
    return found


# ---------------------------------------------------------------- apply / undo / verify

def apply_plan(plan, backup_root, force):
    running = running_profiles(plan.support)
    busy = sorted(os.path.basename(p) for p in plan.profiles if os.path.normpath(p) in running)
    if busy and not force:
        raise Fail("Claude Desktop is running for: %s. Quit it first (or use --force)." % ", ".join(busy))

    stamp = time.strftime("%Y%m%d-%H%M%S")
    bdir = os.path.join(backup_root, "move-" + stamp)
    n = 0
    while os.path.exists(bdir):
        n += 1
        bdir = os.path.join(backup_root, "move-%s-%d" % (stamp, n))
    os.makedirs(bdir)
    manifest = {"old": plan.old, "new": plan.new, "folder_moved": False, "renames": [], "files": []}

    def save():
        with open(os.path.join(bdir, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=2)

    for i, (path, _) in enumerate(plan.metas + plan.claude_json + ([plan.map_file] if plan.map_file else [])):
        dst = os.path.join(bdir, "files", str(i))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(path, dst)
        manifest["files"].append({"path": path, "backup": dst})
    save()
    try:
        if plan.folder_move:
            os.makedirs(os.path.dirname(plan.new), exist_ok=True)
            shutil.move(plan.old, plan.new)
            manifest["folder_moved"] = True
            save()
        for src, dst in plan.renames:
            os.rename(src, dst)
            manifest["renames"].append([src, dst])
            save()
        for path, text in plan.metas + plan.claude_json + ([plan.map_file] if plan.map_file else []):
            write_atomic(path, text)
        problems = verify(plan)
        if problems:
            raise Fail("check failed after the change:\n  " + "\n  ".join(problems))
    except BaseException as e:
        sys.stderr.write("claude-profiles move: %s\nRolling back...\n" % e)
        undo(bdir)
        raise Fail("rolled back; nothing changed (backup kept in %s)" % bdir)
    return bdir


def verify(plan):
    problems = []
    for path, _ in plan.metas:
        with open(path, encoding="utf-8") as fh:
            obj = json.load(fh)
        s = set()
        rewrite(obj, [(plan.old, plan.new)], s)
        if s:
            problems.append("still points at the old path: %s" % path)
        cwd = obj.get("cwd")
        if isinstance(cwd, str) and under(cwd, plan.new) and not os.path.isdir(cwd):
            problems.append("folder missing for %s: %s" % (os.path.basename(path), cwd))
    for _, dst in plan.renames:
        if not os.path.isdir(dst):
            problems.append("transcript folder missing: %s" % dst)
    return problems


def undo(bdir):
    with open(os.path.join(bdir, "manifest.json"), encoding="utf-8") as fh:
        m = json.load(fh)
    for item in m["files"]:
        if os.path.exists(item["backup"]):
            shutil.copy2(item["backup"], item["path"])
    for src, dst in reversed(m["renames"]):
        if os.path.isdir(dst) and not os.path.exists(src):
            os.rename(dst, src)
    if m["folder_moved"] and os.path.isdir(m["new"]) and not os.path.exists(m["old"]):
        shutil.move(m["new"], m["old"])
    return m


# ---------------------------------------------------------------- command line

def describe(plan, a):
    p = print
    p("%s -> %s" % (plan.old, plan.new))
    p("  folder:           %s" % ("move" if plan.folder_move else "already moved (--refs-only)"))
    p("  conversations:    %d record(s) in profile(s): %s" % (len(plan.metas), ", ".join(sorted(os.path.basename(x) for x in plan.profiles)) or "-"))
    p("  transcript dirs:  %d to rename" % len(plan.renames))
    p("  .claude.json:     %d file(s)" % len(plan.claude_json))
    p("  map.tsv:          %s" % ("updated" if plan.map_file else "no change"))
    for w in plan.warnings:
        p("  note: " + w)
    busy = sorted(os.path.basename(x) for x in plan.profiles if os.path.normpath(x) in running_profiles(plan.support))
    if busy:
        p("  WARNING: Claude Desktop is running for: %s. Quit it before --apply." % ", ".join(busy))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="claude-profiles move", description="Move a project folder and keep its Claude conversations attached.")
    ap.add_argument("old", nargs="?")
    ap.add_argument("new", nargs="?")
    ap.add_argument("--apply", action="store_true", help="do it (default: dry run)")
    ap.add_argument("--refs-only", action="store_true", help="the folder is already at NEW; only fix references")
    ap.add_argument("--force", action="store_true", help="do not stop when Claude Desktop is running")
    ap.add_argument("--undo", metavar="BACKUP_DIR", help="restore from a backup made by this tool")
    ap.add_argument("--support", help="Application Support folder (default ~/Library/Application Support or CLAUDE_PROFILES_DATA_ROOT)")
    ap.add_argument("--projects", action="append", help="transcript root(s); default ~/.claude/projects and every profile's config/projects")
    ap.add_argument("--claude-json", action="append", help=".claude.json file(s) to update")
    ap.add_argument("--map", help="map.tsv to update (default ~/.claude-profiles/map.tsv)")
    ap.add_argument("--backup-dir", help="where backups go (default ~/.claude-profiles/backups)")
    a = ap.parse_args(argv)
    try:
        if a.undo:
            m = undo(clean(a.undo))
            print("restored from %s (%s -> %s)" % (a.undo, m["new"], m["old"]))
            return 0
        if not a.old or not a.new:
            ap.error("OLD and NEW are required")
        plan = build_plan(a)
        describe(plan, a)
        if not a.apply:
            print("\nDry run only. Add --apply to do it.")
            return 0
        broot = clean(a.backup_dir) if a.backup_dir else os.path.join(plan.base, "backups")
        bdir = apply_plan(plan, broot, a.force)
        print("\nDone. Checked afterwards: OK.\nBackup: %s\nUndo:   claude-profiles move --undo '%s'" % (bdir, bdir))
        print("Now reopen Claude Desktop. If a conversation does not appear, restart the app once.")
        return 0
    except Fail as e:
        sys.stderr.write("claude-profiles move: %s\n" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
