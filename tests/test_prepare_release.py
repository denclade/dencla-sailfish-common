# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for how scripts/release.py talks to the remotes.

    python3 -m unittest discover -s tests -p 'test_*release.py'
"""

import os
import subprocess
import sys
import tempfile
import unittest

RELEASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "release.py")
# Only the repository's own settings, as on the release runner.
ISOLATED = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class Remotes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = os.path.join(temp.name, "app")
        os.makedirs(os.path.join(self.root, "rpm"))
        for path, content in (("rpm/harbour-demo.spec", "Name:       harbour-demo\nVersion:    1.0.0\nRelease:    1\n"),
                              ("CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n")):
            with open(os.path.join(self.root, path), "w") as f:
                f.write(content)
        self.git("init", "-q", "-b", "main")
        # release.py reads the name for rpm/<app>.changes from the configuration.
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@invalid")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "(+) Something new")
        # A private mirror comes first, as in the apps' checkouts.
        self.mirror, self.public = (os.path.join(temp.name, name) for name in ("mirror.git", "git.dencla.de.git"))
        for name, path in (("origin", self.mirror), ("dencla", self.public)):
            self.git("init", "-q", "--bare", path)
            self.git("remote", "add", name, path)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.root, check=True, capture_output=True, text=True,
                              env={**os.environ, **ISOLATED}).stdout

    def run_release(self, *args, **env):
        return subprocess.run([sys.executable, RELEASE, "minor", "--branch", "main", "--skip-checks", *args],
                              cwd=self.root, capture_output=True, text=True, env={**os.environ, **ISOLATED, **env})

    def prepare(self, *args, **env):
        result = self.run_release(*args, **env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_names_the_push_that_starts_the_workflow(self):
        self.assertIn("git push dencla main v1.1.0", self.prepare())
        self.assertEqual(self.git("tag", cwd=self.public), "")

    def test_push_goes_to_the_remote_with_the_runner(self):
        self.prepare("--push")
        self.assertEqual(self.git("tag", cwd=self.public), "v1.1.0\n")
        self.assertEqual(self.git("tag", cwd=self.mirror), "")

    def test_refuses_a_branch_behind_the_release_remote(self):
        self.git("commit", "-q", "--allow-empty", "-m", "elsewhere")
        self.git("push", "-q", "dencla", "main")
        self.git("reset", "-q", "--hard", "HEAD~1")
        result = self.run_release("--dry-run")
        self.assertEqual(result.returncode, 1)
        self.assertIn("behind dencla/main", result.stdout + result.stderr)

    def test_unreachable_remote_is_a_notice_without_questions(self):
        log = os.path.join(os.path.dirname(self.root), "ssh")
        with open(log + ".sh", "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >>{log}\nexit 255\n')
        os.chmod(log + ".sh", 0o755)
        self.git("remote", "set-url", "origin", "git@mirror.invalid:app")
        self.git("remote", "set-url", "dencla", "ssh://git@git.dencla.de/app.git")
        self.assertIn("! dencla unreachable", self.prepare("--dry-run", GIT_SSH_COMMAND=log + ".sh"))
        with open(log) as f:
            calls = f.read()
        self.assertIn("BatchMode=yes", calls)
        self.assertNotIn("mirror.invalid", calls)


if __name__ == "__main__":
    unittest.main()
