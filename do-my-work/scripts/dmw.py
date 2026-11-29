#!/usr/bin/env python3
"""Git helpers for the do-my-work skill. Needs Python 3.9+ and git.

Run from inside the checkout it should act on. Subcommands:

  snapshot [--save NAME]
      Commit the checkout as it is (tracked changes and untracked files that
      .gitignore does not exclude) on top of HEAD, leaving the index and files
      untouched. Prints the commit. With --save, also saves it as the ref
      refs/do-my-work/NAME, or NAME-2, NAME-3, ... if taken, and prints
      "<ref> <commit>".
  changed-paths BASELINE
      Snapshot the checkout and list the paths that differ from BASELINE, one
      per line. A path that also held the user's own uncommitted changes when
      BASELINE was taken ends with "\t[user-changed]".
  user-files SNAPSHOT
      List the files SNAPSHOT carries from the user's checkout (the diff from
      its parent). Names that look like secrets end with "\t[secret?]".
  fingerprint [--out FILE] [--against FILE] [--allow PATH ...]
      Record HEAD and every changed or untracked path's status and content
      (ignored paths are left out) as JSON, in FILE with --out, otherwise on
      stdout. With --against, compare the checkout with that saved record
      instead, list each difference outside the --allow paths, and exit 1 if
      there is any.
  patch-back BASE BRANCH [--carry-over COMMIT --paths PATH ...]
      Apply BRANCH to this checkout as a patch from BASE, leaving it
      uncommitted. With --carry-over, the --paths part comes from the
      carry-over commit and the rest from BASE. Checks every patch first and
      applies nothing unless all apply cleanly.
  carry-over BASELINE WORKTREE --paths PATH ... [-m MESSAGE]
      Copy the changes to PATHs since BASELINE from this checkout into
      WORKTREE, which must have no uncommitted changes to tracked files, and
      commit them there. Prints the commit.

Exit codes: 0 done; 1 a check failed (a difference found, a patch that does
not apply; nothing was changed); 2 usage error or unreadable input; 3 no
baseline is possible (not a git repository, or no commits yet); 4 git could
not write the snapshot or ref (git's error and a text baseline, HEAD and
`git status --porcelain`, are printed instead); 5 anything else failed (the
error is printed).
"""

import argparse
import fnmatch
import hashlib
import json
import os
import subprocess
import sys

REF_PREFIX = "refs/do-my-work/"
SECRET_PATTERNS = (".env*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*",
                   "id_ed25519*", "*credential*", "*secret*", ".npmrc", ".pypirc", ".netrc")


class Fail(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def git(*args, cwd=None, env=None, data=None, check=True):
    """Run git and return stdout as bytes."""
    proc = subprocess.run(["git", *args], cwd=cwd, env=env, input=data,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(proc.returncode, ["git", *args],
                                            proc.stdout, proc.stderr)
    return proc.stdout


def text(out):
    return out.decode("utf-8", "surrogateescape").strip()


def zsplit(out):
    return [p.decode("utf-8", "surrogateescape") for p in out.split(b"\0") if p]


def toplevel():
    try:
        top = text(git("rev-parse", "--show-toplevel"))
    except subprocess.CalledProcessError:
        raise Fail(3, "not a git repository; there is no baseline")
    if not top:
        raise Fail(3, "not inside a working tree; there is no baseline")
    if git("rev-parse", "--verify", "-q", "HEAD", cwd=top, check=False).strip() == b"":
        raise Fail(3, "the repository has no commits yet; there is no baseline")
    return top


def text_baseline(top):
    head = text(git("rev-parse", "HEAD", cwd=top))
    status = git("status", "--porcelain", cwd=top).decode("utf-8", "surrogateescape")
    return "TEXT BASELINE\nHEAD " + head + "\n" + status


def snapshot(top):
    """Commit the working tree on top of HEAD through a throwaway index."""
    git_dir = os.path.join(top, text(git("rev-parse", "--git-dir", cwd=top)))
    # Not tempfile.mkstemp: on Windows it retries for ever in a folder it may not write to.
    index = os.path.join(git_dir, "do-my-work-index-%d" % os.getpid())
    env = dict(os.environ, GIT_INDEX_FILE=index)
    try:
        git("read-tree", "HEAD", cwd=top, env=env)
        git("add", "-A", cwd=top, env=env)
        tree = text(git("write-tree", cwd=top, env=env))
        return text(git("commit-tree", tree, "-p", "HEAD", "-m", "do-my-work snapshot", cwd=top))
    except (subprocess.CalledProcessError, OSError) as e:
        detail = text(e.stderr) if isinstance(e, subprocess.CalledProcessError) else str(e)
        raise Fail(4, "git could not write the snapshot: " + detail + "\n" + text_baseline(top))
    finally:
        try:
            os.remove(index)
        except OSError:
            pass


def save_ref(top, name, commit):
    zeros = "0" * len(commit)  # 40 for SHA-1, 64 for SHA-256: fails if the ref exists
    for n in range(1, 100):
        ref = REF_PREFIX + (name if n == 1 else "%s-%d" % (name, n))
        proc = subprocess.run(["git", "update-ref", ref, commit, zeros], cwd=top,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode == 0:
            return ref
        if not git("rev-parse", "-q", "--verify", ref, cwd=top, check=False).strip():
            break  # the ref is free, so git cannot write refs at all
    raise Fail(4, "could not save a ref under %s%s\n%s" % (REF_PREFIX, name, text_baseline(top)))


def diff_names(top, a, b, *pathspec):
    return zsplit(git("diff", "--no-renames", "--name-only", "-z", a, b, "--", *pathspec, cwd=top))


def resolve(top, rev):
    try:
        return text(git("rev-parse", "--verify", rev + "^{commit}", cwd=top))
    except subprocess.CalledProcessError:
        raise Fail(2, "not a commit: " + rev)


def looks_secret(path):
    name = path.rsplit("/", 1)[-1].lower()
    return any(fnmatch.fnmatch(name, p) for p in SECRET_PATTERNS)


def literal(path):
    return ":(literal)" + path


def cmd_snapshot(args):
    top = toplevel()
    commit = snapshot(top)
    print("%s %s" % (save_ref(top, args.save, commit), commit) if args.save else commit)


def cmd_changed_paths(args):
    top = toplevel()
    baseline = resolve(top, args.baseline)
    users = set(diff_names(top, baseline + "^", baseline))
    for path in diff_names(top, baseline, snapshot(top)):
        print(path + ("\t[user-changed]" if path in users else ""))


def cmd_user_files(args):
    top = toplevel()
    commit = resolve(top, args.snapshot)
    for path in diff_names(top, commit + "^", commit):
        print(path + ("\t[secret?]" if looks_secret(path) else ""))


def fingerprint(top):
    entries = {}
    out = git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames", cwd=top)
    for item in zsplit(out):
        code, path = item[:2], item[3:]
        full = os.path.join(top, path)
        if os.path.islink(full):
            content = "link:" + os.readlink(full)
        elif os.path.isfile(full):
            with open(full, "rb") as f:
                content = hashlib.sha256(f.read()).hexdigest()
        else:
            content = "missing"
        entries[path] = code + " " + content
    head = text(git("rev-parse", "HEAD", cwd=top))
    return {"head": head, "paths": entries}


def read_record(path):
    try:
        with open(path, "rb") as f:
            raw = f.read()
        # A record redirected with > in Windows PowerShell 5.1 is UTF-16.
        encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
        record = json.loads(raw.decode(encoding))
        if not isinstance(record.get("head"), str) or not isinstance(record.get("paths"), dict):
            raise ValueError("missing head or paths")
        return record
    except (OSError, ValueError, AttributeError) as e:
        raise Fail(2, "%s is not a fingerprint record (%s); record a new one with --out" % (path, e))


def cmd_fingerprint(args):
    top = toplevel()
    now = fingerprint(top)
    if not args.against:
        out = json.dumps(now, indent=1, sort_keys=True)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(out + "\n")
            print("recorded " + args.out)
        else:
            print(out)
        return
    before = read_record(args.against)
    real_top = os.path.realpath(top)  # git resolves symlinks and junctions in the top folder
    allowed = set()
    for p in args.allow:
        try:
            rel = os.path.relpath(os.path.realpath(p), real_top)
        except ValueError:  # on another drive, so outside the checkout anyway
            continue
        allowed.add(os.path.normcase(rel).replace(os.sep, "/"))
    diffs = []
    if now["head"] != before["head"]:
        diffs.append("HEAD moved: %s -> %s" % (before["head"], now["head"]))
    for path in sorted(set(before["paths"]) | set(now["paths"])):
        if os.path.normcase(path).replace(os.sep, "/") in allowed:
            continue
        old, new = before["paths"].get(path), now["paths"].get(path)
        if old != new:
            what = "added" if old is None else "no longer changed" if new is None else "changed"
            diffs.append("%s: %s" % (what, path))
    for line in diffs:
        print(line)
    if diffs:
        raise Fail(1, "%d difference(s) since the fingerprint" % len(diffs))
    print("no differences")


def cmd_patch_back(args):
    top = toplevel()
    base, branch = resolve(top, args.base), resolve(top, args.branch)
    if args.carry_over and not args.paths:
        raise Fail(2, "--carry-over needs --paths")
    if args.carry_over:
        carry = resolve(top, args.carry_over)
        parts = [("carried paths", git("diff", "--binary", carry, branch, "--",
                                       *map(literal, args.paths), cwd=top)),
                 ("the rest", git("diff", "--binary", base, branch, "--", ".",
                                  *(":(exclude,literal)" + p for p in args.paths), cwd=top))]
    else:
        parts = [("the branch", git("diff", "--binary", base, branch, cwd=top))]
    parts = [(name, patch) for name, patch in parts if patch.strip()]
    if not parts:
        print("nothing to apply")
        return
    for name, patch in parts:
        proc = subprocess.run(["git", "apply", "--check", "-"], cwd=top, input=patch,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            raise Fail(1, "the patch for %s does not apply cleanly; nothing applied\n%s"
                       % (name, text(proc.stderr)))
    for name, patch in parts:
        git("apply", "-", cwd=top, data=patch)
        print("applied " + name)


def cmd_carry_over(args):
    top = toplevel()
    baseline = resolve(top, args.baseline)
    snap = snapshot(top)
    pathspec = list(map(literal, args.paths))
    changed = diff_names(top, baseline, snap, *pathspec)
    if not changed:
        raise Fail(1, "none of those paths changed since the baseline")
    worktree = os.path.abspath(args.worktree)
    if git("status", "--porcelain", "--untracked-files=no", cwd=worktree).strip():
        raise Fail(1, "%s has uncommitted changes to tracked files; nothing carried over" % worktree)
    for path in args.paths:
        if not any(c == path or c.startswith(path.rstrip("/") + "/") for c in changed):
            print("unchanged since the baseline, so not carried: " + path, file=sys.stderr)
    patch = git("diff", "--binary", baseline, snap, "--", *pathspec, cwd=top)
    proc = subprocess.run(["git", "apply", "--index", "-"], cwd=worktree, input=patch,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode != 0:
        raise Fail(1, "the carry-over patch does not apply in %s; nothing carried over\n%s"
                   % (worktree, text(proc.stderr)))
    # The index held no other changes, so the commit takes exactly the applied patch.
    try:
        git("commit", "-q", "-m", args.message, cwd=worktree)
    except subprocess.CalledProcessError as e:
        raise Fail(5, "the changes are applied and staged in %s, but the commit failed:\n%s"
                   % (worktree, text(e.stderr)))
    print(text(git("rev-parse", "HEAD", cwd=worktree)))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("snapshot")
    p.add_argument("--save", metavar="NAME")
    p.set_defaults(func=cmd_snapshot)
    p = sub.add_parser("changed-paths")
    p.add_argument("baseline")
    p.set_defaults(func=cmd_changed_paths)
    p = sub.add_parser("user-files")
    p.add_argument("snapshot")
    p.set_defaults(func=cmd_user_files)
    p = sub.add_parser("fingerprint")
    p.add_argument("--out", metavar="FILE")
    p.add_argument("--against", metavar="FILE")
    p.add_argument("--allow", nargs="*", default=[], metavar="PATH")
    p.set_defaults(func=cmd_fingerprint)
    p = sub.add_parser("patch-back")
    p.add_argument("base")
    p.add_argument("branch")
    p.add_argument("--carry-over", metavar="COMMIT")
    p.add_argument("--paths", nargs="+", default=[])
    p.set_defaults(func=cmd_patch_back)
    p = sub.add_parser("carry-over")
    p.add_argument("baseline")
    p.add_argument("worktree")
    p.add_argument("--paths", nargs="+", required=True)
    p.add_argument("-m", "--message", default="Carry over this run's files from the checkout")
    p.set_defaults(func=cmd_carry_over)
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except Fail as e:
        print(str(e), file=sys.stderr)
        return e.code
    except subprocess.CalledProcessError as e:
        print("git failed: %s\n%s" % (" ".join(e.cmd), text(e.stderr or b"")), file=sys.stderr)
        return 5
    except Exception as e:  # report, rather than let a traceback's exit 1 read as a failed check
        print("dmw.py failed: %r" % e, file=sys.stderr)
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())
