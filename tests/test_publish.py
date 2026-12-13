"""Exercise publication against private, disposable file-protocol Git repositories."""

from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/publish.py"
MAIN = "refs/heads/main"
FILES = ("README.md", "mix.svg", "rhythm.svg", "work.svg", "pulse.svg", "year.svg")


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True, timeout=30).strip()


class PublishTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        env = {
            "PATH": os.environ["PATH"], "HOME": str(root), "TMPDIR": str(root),
            "GIT_ALLOW_PROTOCOL": "file", "GIT_NO_LAZY_FETCH": "1",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TERMINAL_PROMPT": "0", "GIT_AUTHOR_NAME": "Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid", "GIT_COMMITTER_NAME": "Fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.remote, self.seed, self.checkout = root / "bare", root / "seed", root / "checkout"
        git(root, "init", "-q", "--bare", "-b", "main", str(self.remote))
        git(root, "init", "-q", "-b", "main", str(self.seed))
        (self.seed / "README.md").write_text("Original profile\n")
        (self.seed / "docs").mkdir()
        (self.seed / "docs/note").write_text("Keep the whole subtree")
        (self.seed / "read me").symlink_to("README.md")
        (self.seed / "tool").write_text("Keep executable")
        (self.seed / "tool").chmod(0o755)
        git(self.seed, "add", ".")
        git(self.seed, "commit", "-qm", "Initial profile")
        git(self.seed, "push", "-q", str(self.remote), "main")
        self.main = git(self.remote, "rev-parse", "main")
        git(root, "clone", "-q", "--no-local", "--depth=1", str(self.remote), str(self.checkout))
        self.output = root / "output"
        self.output.mkdir()
        self.namespace = runpy.run_path(str(SCRIPT))
        self.assertCountEqual(self.namespace["FILES"], FILES)
        for filename in FILES:
            (self.output / filename).write_text(f"First {filename}\n")

        # Keep a staged change, a distinct working copy and an untracked file.
        (self.checkout / "README.md").write_text("Staged\n")
        git(self.checkout, "add", "README.md")
        (self.checkout / "README.md").write_text("Unstaged\n")
        (self.checkout / "local.txt").write_text("Keep\n")
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.checkout)
        self.addCleanup(self.assert_checkout_unchanged)

    def assert_checkout_unchanged(self):
        self.assertEqual(git(self.checkout, "symbolic-ref", "HEAD"), "refs/heads/main")
        self.assertEqual(git(self.checkout, "rev-parse", "HEAD"), self.main)
        self.assertEqual(git(self.checkout, "show", ":README.md"), "Staged")
        self.assertEqual(git(self.checkout, "status", "--porcelain"), "MM README.md\n?? local.txt")
        self.assertEqual((self.checkout / "README.md").read_text(), "Unstaged\n")
        self.assertEqual((self.checkout / "local.txt").read_text(), "Keep\n")

    def publish(self, expected=None, after_commit=None, before_push=None):
        publish = self.namespace["publish"]
        self.commands = []

        def observed(*args, **kwargs):
            self.commands.append(args[0])
            if args[0] == "push" and before_push:
                before_push()
            result = self.namespace["git"](*args, **kwargs)
            if args[0] == "commit-tree" and after_commit:
                after_commit()
            return result

        with patch.dict(publish.__globals__, git=observed), redirect_stdout(io.StringIO()):
            return publish(self.output, self.main if expected is None else expected)

    def assert_tip(self, commit, parent):
        self.assertEqual(git(self.remote, "show-ref"), f"{commit} {MAIN}")
        self.assertEqual(git(self.remote, "rev-list", "--parents", "-1", commit), f"{commit} {parent}")
        paths = git(self.remote, "ls-tree", "-r", "--name-only", commit + ":figures").splitlines()
        self.assertCountEqual(paths, FILES)
        for path in paths:
            blob = git(self.checkout, "hash-object", "--no-filters", str(self.output / path))
            self.assertEqual(git(self.remote, "rev-parse", f"{commit}:figures/{path}"), blob)
        # Compare all other blobs, subtrees, executable bits and symlinks.
        self.assertEqual(git(self.remote, "diff", "--raw", self.main, commit, "--", ".", ":(exclude)figures/"), "")

    def test_initial_publish_no_change_and_fast_forward(self):
        first = self.publish()
        self.assert_tip(first, self.main)
        self.assertEqual(self.publish(first), first)
        self.assertNotIn("commit-tree", self.commands)
        self.assertNotIn("push", self.commands)

        (self.output / "pulse.svg").write_text("Updated figure\n")
        second = self.publish(first)
        self.assert_tip(second, first)
        self.assertEqual(git(self.remote, "diff", "--name-only", first, second), "figures/pulse.svg")
        self.assertEqual(self.publish(second), second)
        self.assertNotIn("commit-tree", self.commands)
        self.assertNotIn("push", self.commands)

    def test_unexpected_files_in_output(self):
        (self.output / "foreign.txt").write_text("Keep out of publication\n")
        with self.assertRaisesRegex(ValueError, "Unexpected output files"):
            self.publish()
        self.assertFalse(self.commands)

    def test_rejects_foreign_paths_and_symlinks_in_main(self):
        first = self.publish()
        git(self.seed, "pull", "-q", "--ff-only", str(self.remote), "main")
        folder = self.seed / "figures"
        for case in ("foreign", "symlink", "directory link"):
            with self.subTest(case=case):
                if case == "foreign":
                    (folder / "someone-else.txt").write_text("Leave this alone")
                elif case == "symlink":
                    (folder / "someone-else.txt").unlink()
                    (folder / "year.svg").unlink()
                    (folder / "year.svg").symlink_to("../README.md")
                else:
                    folder.rename(self.seed / "archive")
                    folder.symlink_to("archive")
                git(self.seed, "add", "-A")
                git(self.seed, "commit", "-qm", "Independent edit")
                git(self.seed, "push", "-q", str(self.remote), "main")
                git(self.checkout, "fetch", "-q", "--depth=1", "origin", MAIN)
                current = git(self.checkout, "rev-parse", "FETCH_HEAD")
                self.assertNotEqual(first, current)
                with self.assertRaisesRegex(ValueError, "figures"):
                    self.publish(current)
                self.assertNotIn("push", self.commands)
                self.assertEqual(git(self.remote, "show-ref"), f"{current} {MAIN}")

    def test_missing_empty_oversized_and_symlink_outputs(self):
        path = self.output / "pulse.svg"
        path.unlink()
        with self.assertRaisesRegex(ValueError, "Unexpected output files"):
            self.publish()
        for case in ("empty", "oversized", "symlink"):
            with self.subTest(case=case):
                if case == "symlink":
                    path.symlink_to(self.output / "mix.svg")
                else:
                    path.write_bytes(b"x" * (100_001 if case == "oversized" else 0))
                with self.assertRaisesRegex(ValueError, "Unexpected generated file"):
                    self.publish()
                self.assertNotIn("commit-tree", self.commands)
                self.assertNotIn("push", self.commands)
                path.unlink()
        self.assertEqual(git(self.remote, "show-ref"), self.main + " refs/heads/main")

    def test_changed_main_before_and_during_publication(self):
        def advance_main():
            git(self.seed, "commit", "--allow-empty", "-qm", "Independent profile edit")
            git(self.seed, "push", "-q", str(self.remote), "main")

        with self.assertRaisesRegex(ValueError, "Remote changed"):
            self.publish(after_commit=advance_main)
        self.assertNotIn("push", self.commands)
        with self.assertRaisesRegex(ValueError, "profile changed"):
            self.publish()
        self.assertNotIn("commit-tree", self.commands)
        self.assertNotIn("push", self.commands)
        self.assertEqual(git(self.remote, "rev-parse", "main"), git(self.seed, "rev-parse", "main"))

    def test_rewind_between_final_read_and_push(self):
        first = self.publish()
        (self.output / "README.md").write_text("Obsolete update")

        def rewind():
            # The proposed commit is still a descendant of the rewound tip.
            # Only an exact comparison on push can reject it.
            git(self.remote, "update-ref", MAIN, self.main, first)

        with self.assertRaises(subprocess.CalledProcessError):
            self.publish(first, before_push=rewind)
        self.assertIn("push", self.commands)
        self.assertEqual(git(self.remote, "show-ref"), f"{self.main} {MAIN}")

    def test_profile_remote_allows_only_repository_case_changes(self):
        allowed = self.namespace["is_profile_remote"]
        for prefix in ("https://github.com/", "git@github.com:"):
            self.assertTrue(allowed(prefix + "ClaudiuSchuster-Capgemini/claudiuschuster-capgemini.git"))
            self.assertTrue(allowed(prefix + "claudiuschuster-capgemini/ClaudiuSchuster-Capgemini.git"))
            for other in ("other/claudiuschuster-capgemini.git",
                          "claudiuschuster-capgemini/other.git",
                          "claudiuſchuster-capgemini/claudiuschuster-capgemini.git"):
                self.assertFalse(allowed(prefix + other))
        for prefix in ("https://github.com.example/", "https://github.com@other.example/",
                       "git@other.example:", "other@github.com:", "http://github.com/"):
            self.assertFalse(allowed(prefix + self.namespace["REPO"] + ".git"))

    def test_refresh_credits_the_bot_as_author_and_committer(self):
        workflow = (SCRIPT.parents[1] / ".github/workflows/profile.yml").read_text()
        step = workflow.split("- name: Update figures/", 1)[1]
        env = {}
        for line in step.split("run: |", 1)[0].splitlines():
            key, _, value = line.strip().partition(": ")
            if key.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_")):
                env[key] = value.strip("'")
        with patch.dict(os.environ, env):
            commit = self.publish()
        bot = "github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>"
        actual = git(self.remote, "show", "-s", "--format=%an <%ae>%n%cn <%ce>", commit)
        self.assertEqual(actual.splitlines(), [bot, bot])

    def test_figure_only_push_is_ignored(self):
        workflow = (SCRIPT.parents[1] / ".github/workflows/profile.yml").read_text()
        self.assertIn("  push:\n    branches: [main]\n    paths-ignore:\n      - 'figures/**'", workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)
        self.assertIn('--main "$GITHUB_SHA"', workflow)


if __name__ == "__main__":
    unittest.main()
