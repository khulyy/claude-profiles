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
    NEW may be inside OLD (turn a project into "group/project"); a transcript folder that Claude shares
    between two folders whose names differ only in non-Latin letters is split session by session.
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
MAX_WALK = 50000     # sub-folders looked at when matching transcript folders
NEST_TMP = ".cp-nest-tmp"   # temporary name while a folder is moved into a sub-folder of itself
MAX_NAME = 200       # Claude shortens longer transcript folder names in a way this tool has not verified


class Fail(Exception):
    pass


def enc(path):
    """How Claude names a project's transcript folder: every character that is not a letter or digit becomes '-'."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def under(s, root):
    return s == root or s.startswith(root + "/")


def clean(p):
    return os.path.abspath(os.path.expanduser(p)).rstrip("/") or "/"


def same_file(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def collides(dst, src):
    """True when dst exists and is a different thing than src (on a case-insensitive volume 'Foo' and 'foo' are the same)."""
    return os.path.lexists(dst) and not same_file(src, dst)


def safe_rename(src, dst):
    """os.rename that also works when src and dst differ only by letter case."""
    if src != dst and os.path.lexists(dst) and same_file(src, dst):
        tmp = src + ".cp-rename-tmp"
        os.rename(src, tmp)
        os.rename(tmp, dst)
    else:
        os.rename(src, dst)


def unsupported_name(path):
    """Paths whose transcript-folder name this tool cannot predict: characters outside the BMP (emoji) and very long paths."""
    return any(ord(c) > 0xFFFF for c in path) or len(enc(path)) > MAX_NAME


def nearest_existing(path):
    while path and not os.path.exists(path):
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
    return path


def same_device(a, b):
    try:
        return os.stat(a).st_dev == os.stat(nearest_existing(b)).st_dev
    except OSError:
        return True


def map_owner(path, entries):
    """Profile of the longest map rule that contains path (None = no rule, i.e. the default)."""
    best, best_len = None, -1
    for folder, profile in entries:
        if under(path, folder) and len(folder) > best_len:
            best, best_len = profile, len(folder)
    return best


def session_id(item):
    return item[:-6] if item.endswith(".jsonl") else item


def unnest(old, new):
    """Undo a move of old into old/<something> (new): works from either half-done or finished state."""
    tmp = old + NEST_TMP

    def drop_empty_group():
        d = os.path.dirname(new)
        while under(d, old) and os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
            d = os.path.dirname(d)
    if os.path.isdir(tmp):                       # stopped before the folder reached NEW
        drop_empty_group()
    elif os.path.isdir(new):
        os.rename(new, tmp)
        drop_empty_group()
    else:
        return
    if not os.path.exists(old):
        os.rename(tmp, old)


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
        self.items = []      # (src, dst): single sessions split out of a transcript folder shared with another folder
        self.nested = False  # NEW is inside OLD
        self.folder_move = None
        self.profiles = set()
        self.warnings = []


def profile_dirs():
    """(data_dir, config_dir) of every profile. `claude-profiles move` passes them in CLAUDE_PROFILES_DIRS
    (one "data<TAB>config" line per profile), so the shell code stays the only reader of the profile files."""
    out = []
    for line in os.environ.get("CLAUDE_PROFILES_DIRS", "").split("\n"):
        data, _, config = line.partition("\t")
        if data or config:
            out.append((data, config))
    return out


def session_roots(support, base):
    """Every Claude Desktop data folder that may hold conversation records."""
    roots = sorted(glob.glob(os.path.join(support, "Claude*")))
    roots += [d for d, _ in profile_dirs() if d and d not in roots]
    return roots


def default_projects_dirs(home, base):
    dirs = [os.path.join(home, ".claude", "projects")]
    dirs += [os.path.join(c, "projects") for _, c in profile_dirs() if c]
    return [d for d in dirs if os.path.isdir(d)]


def default_claude_json(home, base):
    files = [os.path.join(home, ".claude.json"), os.path.join(home, ".claude", ".claude.json")]
    files += [os.path.join(c, ".claude.json") for _, c in profile_dirs() if c]
    return [f for f in files if os.path.isfile(f)]


def enumerate_old_paths(root_on_disk, root_old, extra):
    """Every folder path (as it is called under OLD) whose transcript folder may need renaming.
    Returns (paths, truncated); truncated is True when the folder has more than MAX_WALK sub-folders."""
    found = set(extra)
    found.add(root_old)
    walked = 0
    if os.path.isdir(root_on_disk):
        for cur, dirs, _ in os.walk(root_on_disk):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            found.add(root_old + cur[len(root_on_disk):])
            walked += 1
            if walked >= MAX_WALK:
                return found, True
    return found, False


def build_plan(a):
    home = os.path.expanduser("~")
    base = os.environ.get("CLAUDE_PROFILES_HOME") or os.path.join(home, ".claude-profiles")
    support = clean(a.support or os.environ.get("CLAUDE_PROFILES_DATA_ROOT")
                    or os.path.join(home, "Library", "Application Support"))
    old, new = clean(a.old), clean(a.new)
    if old == new:
        raise Fail("OLD and NEW are the same")
    if under(old, new):
        raise Fail("NEW is a parent folder of OLD")
    plan = Plan()
    plan.old, plan.new, plan.base, plan.support = old, new, base, support

    plan.case_only = False
    plan.nested = under(new, old)
    if plan.nested and a.refs_only:
        raise Fail("--refs-only cannot be used when NEW is inside OLD")
    if a.refs_only:
        if not os.path.isdir(new):
            plan.warnings.append("--refs-only but %s does not exist (yet)" % new)
        if os.path.exists(old):
            raise Fail("--refs-only: %s still exists; the folder was not moved yet" % old)
    else:
        if not os.path.isdir(old):
            raise Fail("not a folder: %s" % old)
        plan.case_only = old != new and old.lower() == new.lower() and same_file(old, new)
        if os.path.exists(new) and not plan.case_only:
            raise Fail("already exists: %s" % new)
        if not plan.case_only and not same_device(old, new):
            raise Fail("%s is on another disk or volume. Move the folder yourself, then run this again with --refs-only." % new)
        plan.folder_move = (old, new)

    pairs = [(old, new)]
    real_old = os.path.realpath(old) if os.path.exists(old) else old
    if real_old != old:
        pairs.append((real_old, os.path.realpath(os.path.dirname(new)) + "/" + os.path.basename(new)))

    seen = set()
    owners = {}          # session id -> folder it ran in, from every conversation record (not only the moved ones)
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
            if isinstance(obj, dict) and isinstance(obj.get("cliSessionId"), str) and isinstance(obj.get("cwd"), str):
                owners[obj["cliSessionId"]] = obj["cwd"]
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
        rules = [(ln.partition("\t")[0], ln.partition("\t")[2]) for ln in lines if ln and not ln.startswith("#") and "\t" in ln]
        after = [(n + p[len(o):] if under(p, o) else p, prof) for p, prof in rules for o, n in pairs[:1]]
        was, will = map_owner(old, rules), map_owner(new, after)
        if was != will:
            plan.warnings.append("profile changes: %s is mapped to %s, but after the move %s is mapped to %s. The conversations stay in "
                                 "the history of %s; Claude run in the new folder will not see them. Map the new folder to %s first "
                                 "if that is not what you want."
                                 % (old, was or "default", new, will or "default", was or "default", was or "default"))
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
    cands, truncated = enumerate_old_paths(root_on_disk, old, seen)
    if truncated:
        plan.warnings.append("the folder has more than %d sub-folders; only the first ones were matched to transcript folders" % MAX_WALK)
    cands = {c for c in cands if under(c, old)}
    skipped_names = unsupported_name(old) or unsupported_name(new)
    if skipped_names:
        plan.warnings.append("the path has emoji or is longer than %d characters; Claude names transcript folders for such paths in a way "
                             "this tool has not verified, so they are NOT renamed (conversation records and .claude.json are still updated)" % MAX_NAME)
    taken = set()
    for pd in pdirs:
        matched = set()
        for c in sorted(cands):
            if skipped_names or unsupported_name(c):
                continue
            src = os.path.join(pd, enc(c))
            dst = os.path.join(pd, enc(new + c[len(old):]))
            matched.add(os.path.basename(src))
            if src == dst or not os.path.isdir(src):
                continue
            mine, foreign, unknown = [], [], []
            for item in sorted(os.listdir(src)):
                owner = owners.get(session_id(item))
                (unknown if owner is None else mine if under(owner, old) else foreign).append((item, owner))
            if foreign:
                # Claude gave this folder to more than one project (their names differ only in letters that
                # become '-'). Move only the sessions that belong to this project.
                for item, owner in mine:
                    target = os.path.join(pd, enc(new + owner[len(old):]), item)
                    if os.path.lexists(target) or target in taken:
                        raise Fail("session already exists, would be overwritten: %s" % target)
                    taken.add(target)
                    plan.items.append((os.path.join(src, item), target))
                plan.warnings.append("%s is shared with another folder: %d session(s) of this project are moved out of it%s"
                                     % (os.path.basename(src), len(mine),
                                        ("; %d item(s) with no conversation record stay where they are" % len(unknown)) if unknown else ""))
                continue
            if collides(dst, src) or dst in taken:
                raise Fail("transcript folder already exists, would be overwritten: %s" % dst)
            taken.add(dst)
            plan.renames.append((src, dst))
        # transcript folders that start like this project's but match no sub-folder on disk: could be a deleted
        # sub-folder or a sibling such as "<project>-v2". The name alone cannot tell, so they are left alone.
        prefix = enc(old)
        left = sorted(n for n in (os.listdir(pd) if os.path.isdir(pd) else [])
                      if (n == prefix or n.startswith(prefix + "-")) and n not in matched)
        if left and not skipped_names:
            plan.warnings.append("%d transcript folder(s) in %s start like this project's but match no existing sub-folder; left untouched: %s%s"
                                 % (len(left), pd, ", ".join(left[:3]), " ..." if len(left) > 3 else ""))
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


def cwd_users(root):
    """(pid, command) of every program of this user whose current folder is inside root, or None if lsof can't tell."""
    try:
        out = subprocess.run(["lsof", "+c", "0", "-nP", "-a", "-d", "cwd", "-Fpcn"],
                             capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    roots = {root, os.path.realpath(root)}
    found, pid, cmd = [], "", ""
    for line in out.splitlines():
        if line.startswith("p"):
            pid, cmd = line[1:], ""
        elif line.startswith("c"):
            cmd = line[1:]
        elif line.startswith("n") and pid != str(os.getpid()) and any(under(line[1:], r) for r in roots):
            found.append((pid, cmd))
    return found


def is_claude(cmd):
    return cmd.lower().startswith("claude")


# ---------------------------------------------------------------- apply / undo / verify

def apply_plan(plan, backup_root, force):
    running = running_profiles(plan.support)
    busy = sorted(os.path.basename(p) for p in plan.profiles if os.path.normpath(p) in running)
    if busy and not force:
        raise Fail("Claude Desktop is running for: %s. Quit it first (or use --force)." % ", ".join(busy))

    users = cwd_users(plan.old if plan.folder_move else plan.new)
    claude_here = sorted({"%s (pid %s)" % (c, p) for p, c in (users or []) if is_claude(c)})
    if claude_here and not force:
        raise Fail("Claude Code is running inside this folder: %s. Quit it first (or use --force)." % ", ".join(claude_here))

    stamp = time.strftime("%Y%m%d-%H%M%S")
    bdir = os.path.join(backup_root, "move-" + stamp)
    n = 0
    while os.path.exists(bdir):
        n += 1
        bdir = os.path.join(backup_root, "move-%s-%d" % (stamp, n))
    os.makedirs(bdir)
    manifest = {"old": plan.old, "new": plan.new, "folder_moved": False, "nested": plan.nested,
                "renames": [], "items": [], "made_dirs": [], "files": []}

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
        if plan.folder_move and plan.nested:
            tmp = plan.old + NEST_TMP
            if os.path.lexists(tmp):
                raise Fail("temporary name is in use: %s" % tmp)
            os.rename(plan.old, tmp)
            os.makedirs(os.path.dirname(plan.new), exist_ok=True)
            os.rename(tmp, plan.new)
            manifest["folder_moved"] = True
            save()
        elif plan.folder_move:
            os.makedirs(os.path.dirname(plan.new), exist_ok=True)
            safe_rename(plan.old, plan.new)
            manifest["folder_moved"] = True
            save()
        for src, dst in plan.renames:
            safe_rename(src, dst)
            manifest["renames"].append([src, dst])
            save()
        for src, dst in plan.items:
            if not os.path.isdir(os.path.dirname(dst)):
                os.makedirs(os.path.dirname(dst))
                manifest["made_dirs"].append(os.path.dirname(dst))
            os.rename(src, dst)
            manifest["items"].append([src, dst])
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
        if {x for x in s if not under(x, plan.new)}:      # (when NEW is inside OLD, strings under NEW are the new ones)
            problems.append("still points at the old path: %s" % path)
        cwd = obj.get("cwd")
        if isinstance(cwd, str) and under(cwd, plan.new) and not os.path.isdir(cwd):
            problems.append("folder missing for %s: %s" % (os.path.basename(path), cwd))
    for _, dst in plan.renames:
        if not os.path.isdir(dst):
            problems.append("transcript folder missing: %s" % dst)
    for _, dst in plan.items:
        if not os.path.exists(dst):
            problems.append("session missing: %s" % dst)
    return problems


def undo(bdir):
    with open(os.path.join(bdir, "manifest.json"), encoding="utf-8") as fh:
        m = json.load(fh)
    for item in m["files"]:
        if os.path.exists(item["backup"]):
            shutil.copy2(item["backup"], item["path"])
    for src, dst in reversed(m.get("items", [])):
        if os.path.exists(dst) and not os.path.exists(src):
            os.rename(dst, src)
    for d in reversed(m.get("made_dirs", [])):
        if os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
    for src, dst in reversed(m["renames"]):
        if os.path.isdir(dst) and (not os.path.exists(src) or same_file(src, dst)):
            safe_rename(dst, src)
    if m.get("nested"):
        unnest(m["old"], m["new"])
    elif m["folder_moved"] and os.path.isdir(m["new"]) and (not os.path.exists(m["old"]) or same_file(m["old"], m["new"])):
        safe_rename(m["new"], m["old"])
    return m


# ---------------------------------------------------------------- command line

def describe(plan, a):
    p = print
    p("%s -> %s" % (plan.old, plan.new))
    p("  folder:           %s" % (("move into a sub-folder of itself (through a temporary name)" if plan.nested else "move")
                                    if plan.folder_move else "already moved (--refs-only)"))
    p("  conversations:    %d record(s) in profile(s): %s" % (len(plan.metas), ", ".join(sorted(os.path.basename(x) for x in plan.profiles)) or "-"))
    p("  transcript dirs:  %d to rename%s" % (len(plan.renames), (", %d session(s) split out of shared folders" % len(plan.items)) if plan.items else ""))
    p("  .claude.json:     %d file(s)" % len(plan.claude_json))
    p("  map.tsv:          %s" % ("updated" if plan.map_file else "no change"))
    for w in plan.warnings:
        p("  note: " + w)
    busy = sorted(os.path.basename(x) for x in plan.profiles if os.path.normpath(x) in running_profiles(plan.support))
    if busy:
        p("  WARNING: Claude Desktop is running for: %s. Quit it before --apply." % ", ".join(busy))
    users = cwd_users(plan.old if plan.folder_move else plan.new)
    if users is None:
        p("  note: could not check which programs are using the folder (lsof failed)")
    else:
        claude_here = sorted({"%s (pid %s)" % (c, pid) for pid, c in users if is_claude(c)})
        others = sorted({c for _, c in users if not is_claude(c)})
        if claude_here:
            p("  WARNING: Claude Code is running inside the folder: %s. Quit it before --apply." % ", ".join(claude_here))
        if others:
            p("  note: these programs have the folder as their current folder and may break when it moves: %s" % ", ".join(others))
    if plan.case_only:
        p("  note: the names differ only by letter case; the folder is renamed in two steps")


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
