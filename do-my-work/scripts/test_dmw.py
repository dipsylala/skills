"""Tests for dmw.py against throwaway repositories, run with:
python -m unittest do-my-work/scripts/test_dmw.py"""

import contextlib
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT = pathlib.Path(__file__).with_name("dmw.py")


class Repo(unittest.TestCase):
    """Each test gets a repository with one commit, isolated from the user's git config."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="dmw-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        empty = self.tmp / "empty.gitconfig"
        empty.write_text("")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=str(empty), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CEILING_DIRECTORIES=str(self.tmp))
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.write(".gitignore", "*.log\n")
        self.write("a.txt", "one\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "init")

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True).stdout.strip()

    def write(self, path, content, root=None):
        p = (root or self.repo) / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content.encode("utf-8"))  # LF on every OS; write_text(newline=) needs 3.10

    def read(self, path, root=None):
        return ((root or self.repo) / path).read_text()

    def dmw(self, *args, cwd=None, code=0):
        proc = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd or self.repo,
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return proc.stdout.strip(), proc.stderr.strip()

    def tree(self, commit):
        return set(self.git("ls-tree", "-r", "--name-only", commit).splitlines())


class Snapshot(Repo):
    def test_commits_the_checkout_and_leaves_index_and_files_alone(self):
        self.write("a.txt", "two\n")
        self.write("staged.txt", "s\n")
        self.git("add", "staged.txt")
        self.write("untracked.txt", "u\n")
        self.write("build.log", "ignored\n")
        status = self.git("status", "--porcelain")
        commit, _ = self.dmw("snapshot")
        self.assertEqual(self.git("status", "--porcelain"), status)
        self.assertEqual(self.git("rev-parse", commit + "^"), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.tree(commit), {".gitignore", "a.txt", "staged.txt", "untracked.txt"})
        self.assertEqual(self.git("show", commit + ":a.txt"), "two")

    def test_save_takes_the_next_free_name(self):
        first, _ = self.dmw("snapshot", "--save", "baseline")
        second, _ = self.dmw("snapshot", "--save", "baseline")
        self.assertTrue(first.startswith("refs/do-my-work/baseline "))
        self.assertTrue(second.startswith("refs/do-my-work/baseline-2 "))
        ref, commit = second.split()
        self.assertEqual(self.git("rev-parse", ref), commit)

    def test_works_from_a_subfolder(self):
        self.write("sub/new.txt", "n\n")
        commit, _ = self.dmw("snapshot", cwd=self.repo / "sub")
        self.assertIn("sub/new.txt", self.tree(commit))

    def test_not_a_repository(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        _, err = self.dmw("snapshot", cwd=plain, code=3)
        self.assertIn("not a git repository", err)

    def test_no_commits_yet(self):
        fresh = self.tmp / "fresh"
        fresh.mkdir()
        self.git("init", "-q", cwd=fresh)
        _, err = self.dmw("snapshot", cwd=fresh, code=3)
        self.assertIn("no commits", err)

    def test_works_in_a_linked_worktree(self):
        wt = self.tmp / "linked"
        self.git("worktree", "add", "-q", "--detach", str(wt))
        self.write("wt-only.txt", "w\n", wt)
        commit, _ = self.dmw("snapshot", "--save", "baseline", cwd=wt)
        ref, commit = commit.split()
        self.assertIn("wt-only.txt", self.tree(commit))
        self.assertEqual(self.git("rev-parse", ref), commit)  # refs are shared by every worktree

    def test_unusable_index_path_exits_4_and_leaves_it_alone(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import dmw
        blocker = self.repo / ".git" / "do-my-work-index-4242"
        blocker.mkdir()
        cwd = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, cwd)
        with mock.patch.object(dmw.os, "getpid", return_value=4242), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(dmw.main(["snapshot"]), 4)
        self.assertIn("TEXT BASELINE", err.getvalue())
        self.assertTrue(blocker.is_dir())

    def test_no_identity_prints_the_text_baseline(self):
        self.git("config", "--unset", "user.name")
        self.git("config", "--unset", "user.email")
        self.git("config", "user.useConfigOnly", "true")
        self.write("a.txt", "two\n")
        _, err = self.dmw("snapshot", "--save", "baseline", code=4)
        self.assertIn("TEXT BASELINE", err)
        self.assertIn("HEAD " + self.git("rev-parse", "HEAD"), err)
        self.assertIn(" M a.txt", err)
        self.assertEqual(self.git("for-each-ref", "refs/do-my-work/"), "")


class ChangedPaths(Repo):
    def test_lists_this_runs_paths_and_marks_the_users(self):
        self.write("users.txt", "mine\n")
        self.write("other.txt", "theirs, untouched by the run\n")
        ref = self.dmw("snapshot", "--save", "baseline")[0].split()[0]
        self.write("users.txt", "mine, then the run's\n")
        self.write("run.txt", "run\n")
        out, _ = self.dmw("changed-paths", ref)
        self.assertEqual(out.splitlines(), ["run.txt", "users.txt\t[user-changed]"])

    def test_deletions_and_awkward_names_from_a_subfolder(self):
        ref = self.dmw("snapshot", "--save", "baseline")[0].split()[0]
        (self.repo / "a.txt").unlink()
        self.write("sub/naïve file.txt", "n\n")
        out, _ = self.dmw("changed-paths", ref, cwd=self.repo / "sub")
        self.assertEqual(out.splitlines(), ["a.txt", "sub/naïve file.txt"])


class UserFiles(Repo):
    def test_lists_the_snapshots_files_and_flags_secret_looking_names(self):
        self.write(".env", "TOKEN=x\n")
        self.write("src/app.py", "pass\n")
        commit, _ = self.dmw("snapshot")
        out, _ = self.dmw("user-files", commit)
        self.assertEqual(sorted(out.splitlines()), [".env\t[secret?]", "src/app.py"])


class Fingerprint(Repo):
    def setUp(self):
        super().setUp()
        self.write("a.txt", "dirty\n")
        self.write("untracked.txt", "u\n")
        self.record = self.tmp / "fp.json"
        self.dmw("fingerprint", "--out", str(self.record))

    def check(self, *allow, code=0):
        args = ["fingerprint", "--against", str(self.record)]
        if allow:
            args += ["--allow", *allow]
        return self.dmw(*args, code=code)[0]

    def test_unchanged_checkout_passes(self):
        self.write("build.log", "ignored paths don't count\n")
        self.assertEqual(self.check(), "no differences")

    def test_each_kind_of_write_is_caught(self):
        cases = [
            ("changed: a.txt", lambda: self.write("a.txt", "dirtier\n")),
            ("added: new.txt", lambda: self.write("new.txt", "n\n")),
            ("changed: untracked.txt", lambda: self.git("add", "untracked.txt")),
            ("no longer changed: a.txt", lambda: self.git("checkout", "--", "a.txt")),
        ]
        for expected, act in cases:
            with self.subTest(expected):
                act()
                self.assertIn(expected, self.check(code=1))
                self.git("reset", "-q")  # back to the fingerprinted state
                self.write("a.txt", "dirty\n")
                (self.repo / "new.txt").unlink(missing_ok=True)

    def test_head_moving_is_caught(self):
        self.git("commit", "-q", "--allow-empty", "-m", "sneaky")
        self.assertIn("HEAD moved", self.check(code=1))

    def test_allowed_paths_are_skipped(self):
        self.write("report.md", "VERDICT: PASS\n")
        self.write("sub/report.md", "VERDICT: PASS\n")
        self.assertEqual(self.check("report.md", str(self.repo / "sub" / "report.md")),
                         "no differences")

    def test_reads_a_utf16_record_from_powershell_redirection(self):
        stdout_record = self.dmw("fingerprint")[0]
        self.record.write_bytes(b"\xff\xfe" + (stdout_record + "\r\n").encode("utf-16-le"))
        self.assertEqual(self.check(), "no differences")

    def test_unreadable_record_is_not_a_difference(self):
        self.record.write_text("")
        _, err = self.dmw("fingerprint", "--against", str(self.record), code=2)
        self.assertIn("not a fingerprint record", err)


class PatchBack(Repo):
    def effort_branch(self):
        """An effort branch in its own worktree, starting from a baseline of the user's changes."""
        self.write("users.txt", "mine\n")
        base = self.dmw("snapshot")[0]
        self.wt = self.tmp / "wt"
        self.git("worktree", "add", "-q", "-b", "effort", str(self.wt), base)
        return base

    def test_applies_the_branch_uncommitted(self):
        base = self.effort_branch()
        self.write("feature.txt", "feature\n", self.wt)
        self.write("a.txt", "one\nmore\n", self.wt)
        self.git("add", "-A", cwd=self.wt)
        self.git("commit", "-q", "-m", "work", cwd=self.wt)
        head = self.git("rev-parse", "HEAD")
        out, _ = self.dmw("patch-back", base, "effort")
        self.assertIn("applied the branch", out)
        self.assertEqual(self.read("feature.txt"), "feature\n")
        self.assertEqual(self.read("a.txt"), "one\nmore\n")
        self.assertEqual(self.read("users.txt"), "mine\n")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_plain_patch_that_does_not_apply_changes_nothing(self):
        base = self.effort_branch()
        self.write("a.txt", "branch\n", self.wt)
        self.git("commit", "-q", "-am", "work", cwd=self.wt)
        self.write("a.txt", "the user's edit\n")
        _, err = self.dmw("patch-back", base, "effort", code=1)
        self.assertIn("nothing applied", err)
        self.assertEqual(self.read("a.txt"), "the user's edit\n")

    def carry_over_setup(self):
        base = self.effort_branch()
        self.write("repro_test.txt", "repro\n")  # the run wrote this in the user's checkout
        carry = self.dmw("carry-over", base, str(self.wt), "--paths", "repro_test.txt")[0]
        self.write("repro_test.txt", "repro, extended\n", self.wt)
        self.write("feature.txt", "feature\n", self.wt)
        self.git("add", "-A", cwd=self.wt)
        self.git("commit", "-q", "-m", "work", cwd=self.wt)
        return base, carry

    def test_carry_over_commit_holds_only_the_named_paths(self):
        base, carry = self.carry_over_setup()
        self.assertEqual(self.git("rev-parse", carry + "^"), base)
        self.assertEqual(self.git("diff", "--name-only", base, carry), "repro_test.txt")

    def test_carried_paths_come_from_the_carry_over_commit(self):
        base, carry = self.carry_over_setup()
        self.dmw("patch-back", base, "effort", "--carry-over", carry, "--paths", "repro_test.txt")
        self.assertEqual(self.read("repro_test.txt"), "repro, extended\n")
        self.assertEqual(self.read("feature.txt"), "feature\n")

    def test_applies_nothing_when_one_patch_fails(self):
        base, carry = self.carry_over_setup()
        self.write("feature.txt", "the user made this meanwhile\n")
        _, err = self.dmw("patch-back", base, "effort", "--carry-over", carry,
                          "--paths", "repro_test.txt", code=1)
        self.assertIn("nothing applied", err)
        self.assertEqual(self.read("repro_test.txt"), "repro\n")
        self.assertEqual(self.read("feature.txt"), "the user made this meanwhile\n")

    def test_carry_over_warns_about_unchanged_paths_and_still_commits(self):
        base = self.effort_branch()
        self.write("repro_test.txt", "repro\n")
        carry, err = self.dmw("carry-over", base, str(self.wt), "--paths", "repro_test.txt", "typo.txt")
        self.assertIn("not carried: typo.txt", err)
        self.assertEqual(self.git("diff", "--name-only", base, carry), "repro_test.txt")

    def test_carry_over_refuses_a_worktree_with_changes(self):
        base = self.effort_branch()
        self.write("repro_test.txt", "repro\n")
        self.write("a.txt", "uncommitted\n", self.wt)
        _, err = self.dmw("carry-over", base, str(self.wt), "--paths", "repro_test.txt", code=1)
        self.assertIn("nothing carried over", err)
        self.assertFalse((self.wt / "repro_test.txt").exists())

    def test_carry_over_with_no_changes_fails(self):
        base = self.effort_branch()
        _, err = self.dmw("carry-over", base, str(self.wt), "--paths", "a.txt", code=1)
        self.assertIn("none of those paths changed", err)


if __name__ == "__main__":
    unittest.main()
