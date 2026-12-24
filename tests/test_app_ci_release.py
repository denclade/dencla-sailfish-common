# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the scripts of the app-release workflow: app-publish.sh against a
made-up Forgejo, app-runner.sh with app-runner-build.sh against a made-up
Docker, and the image's stand-in for sfdk against a made-up mb2.

    python3 -m unittest discover -s tests -p 'test_*release.py'
"""

import hashlib
import os
import stat
import subprocess
import tempfile
import unittest

from forgejo_fake import SCRIPTS, PublishTest

SFDK = os.path.join(os.path.dirname(SCRIPTS), "release", "sfdk")
TAG = "v1.1.0"
DIST = f"dist/harbour-demo-{TAG}"
SPEC = """Name:       harbour-demo
Version:    1.1.0
Release:    1
BuildRequires:  pkgconfig(sailfishapp) >= 1.0.2
BuildRequires:  cmake
"""
FILES = ["harbour-demo-1.1.0-1.aarch64.rpm", "harbour-demo-1.1.0-1.armv7hl.rpm", "harbour-demo-1.1.0-1.i486.rpm",
         "harbour-demo-1.1.0-source.tar.bz2"]


class Publish(PublishTest):
    TAG = TAG

    def setUp(self):
        super().setUp()
        self.write("rpm/harbour-demo.spec", SPEC)
        for name in FILES:
            self.write(f"{DIST}/{name}", name)
        self.write(f"{DIST}/SHA256SUMS",
                   "".join(f"{hashlib.sha256(name.encode()).hexdigest()}  ./{name}\n" for name in FILES))

    def publish(self, tag=TAG):
        return self.run_script("app-publish.sh", tag)

    def test_creates_the_release_with_the_whole_delivery(self):
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.state["release"]["tag_name"], self.state["release"]["name"]), (TAG, TAG))
        self.assertFalse(self.state["release"]["prerelease"])
        self.assertEqual(self.state["release"]["body"].splitlines()[0], '- (f) "Quoted" and C:\\path')
        self.assertEqual(sorted(self.state["assets"].values()), sorted([*FILES, "SHA256SUMS"]))

    def test_complete_release_stays_and_half_upload_is_replaced(self):
        self.publish()
        before = dict(self.state["assets"])
        self.assertIn("complete", self.publish().stdout)
        self.assertEqual(self.state["assets"], before)
        half = min(before)
        self.state["assets"] = {half: before[half]}
        self.assertEqual(self.publish().returncode, 0)
        self.assertNotIn(half, self.state["assets"])
        self.assertEqual(sorted(self.state["assets"].values()), sorted(before.values()))

    def test_refuses_server_tags_and_incomplete_or_damaged_deliveries(self):
        self.assertIn("no app release tag", self.publish("cloud-v1.1.0").stderr)
        self.assertIn("no app release tag", self.publish("1.1.0").stderr)
        self.write(f"{DIST}/{FILES[0]}", "changed")
        self.assertIn("does not match", self.publish().stderr)
        os.remove(os.path.join(self.root, DIST, FILES[0]))
        self.assertIn("incomplete", self.publish().stderr)
        self.assertEqual(self.state["calls"], [])


# Runs the container's command on the spot: /checkout and /runner are the
# mounts, the container's home is $FAKE/home.
DOCKER = r"""#!/usr/bin/env bash
echo "$@" >>"$FAKE/calls"
case $1 in
    create)
        while [[ $1 != bash ]]; do
            [[ $1 != -v ]] || { mount=${2%:ro}; printf '%s\n' "${mount%%:*}" >"$FAKE/mount${mount##*:/}"; }
            shift
        done
        shift
        printf '%s\n' "$@" >"$FAKE/command"
        echo container1 ;;
    start)
        mapfile -t command <"$FAKE/command"
        command[0]="$(<"$FAKE/mountrunner")/${command[0]#/runner/}"
        command[1]="$(<"$FAKE/mountcheckout")"
        HOME="$FAKE/home" bash "${command[@]}" ;;
    cp) cp -r "$FAKE/home/${3#container1:/home/mersdk/}" "$4" ;;
esac
"""
# release:deploy, as far as the runner sees it.
MISE = r"""#!/usr/bin/env bash
set -e
echo "mise $* secret=${SAILFISH_PROVIDER_JSON-unset}" >>"$FAKE/calls"
[[ $(git tag --points-at HEAD) == "$3" ]] || { echo "HEAD is not on $3" >&2; exit 1; }
cp -p legal/provider.local.json "$FAKE/provider"
mkdir -p "dist/harbour-demo-$3"
cd "dist/harbour-demo-$3"
echo rpm >demo.rpm
sha256sum ./demo.rpm >SHA256SUMS
"""


class Runner(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app, self.fake = os.path.join(temp.name, "app"), os.path.join(temp.name, "fake")
        for path in ("rpm", "legal"):
            os.makedirs(os.path.join(self.app, path))
        os.makedirs(os.path.join(self.fake, "home"))
        for path, content in (("rpm/harbour-demo.spec", SPEC), ("legal/README.md", "x"),
                              (".gitignore", "/dist/\n/legal/*.local.json\n")):
            with open(os.path.join(self.app, path), "w") as f:
                f.write(content)
        for name, content in (("docker", DOCKER), ("mise", MISE)):
            with open(os.path.join(self.fake, name), "w") as f:
                f.write(content)
            os.chmod(os.path.join(self.fake, name), 0o755)
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "x")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@invalid", "-c", "commit.gpgSign=false",
                               "-c", "tag.gpgSign=false", *args], cwd=self.app, check=True, capture_output=True,
                              text=True).stdout

    def build(self, argument, provider='{"name": "x"}', **env):
        return subprocess.run([os.path.join(SCRIPTS, "app-runner.sh"), argument], cwd=self.app, capture_output=True,
                              text=True, env={**os.environ, "FAKE": self.fake, "SAILFISH_PROVIDER_JSON": provider,
                                              "PATH": f"{self.fake}:{os.environ['PATH']}", **env})

    def calls(self):
        path = os.path.join(self.fake, "calls")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def test_builds_the_tag_and_fetches_the_delivery(self):
        self.git("tag", TAG)
        result = self.build(TAG)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(os.listdir(os.path.join(self.app, DIST))), ["SHA256SUMS", "demo.rpm"])
        self.assertIn("--build-arg BUILD_REQUIRES=cmake pkgconfig(sailfishapp)  ", self.calls())
        self.assertIn("--build-arg RUST_VERSION= ", self.calls())
        self.assertIn("rm -f container1", self.calls())

    def test_publisher_details_reach_only_the_private_file(self):
        self.git("tag", TAG)
        self.build(TAG)
        provider = os.path.join(self.fake, "provider")
        with open(provider) as f:
            self.assertEqual(f.read(), '{"name": "x"}\n')
        self.assertEqual(stat.S_IMODE(os.stat(provider).st_mode), 0o600)
        self.assertIn(f"mise run release:deploy {TAG} secret=unset", self.calls())
        self.assertNotIn('"name"', self.calls())
        self.assertEqual(os.listdir(os.path.join(self.app, "legal")), ["README.md"])

    def test_app_in_a_monorepo_with_a_rust_core(self):
        tag = "sailfish-v1.1.0"
        root = self.app
        os.makedirs(os.path.join(root, "clients/sailfish"))
        for name in ("rpm", "legal", ".gitignore"):
            self.git("mv", name, "clients/sailfish/")
        os.makedirs(os.path.join(root, "crates"))
        with open(os.path.join(root, "crates/rust-toolchain.toml"), "w") as f:
            f.write('[toolchain]\nchannel = "1.99.0"\n')
        self.git("add", ".")
        self.git("commit", "-q", "-m", "monorepo")
        self.app = os.path.join(root, "clients/sailfish")
        result = self.build("--snapshot", RELEASE_TAG_PREFIX="sailfish-v")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(os.listdir(os.path.join(self.app, f"dist/harbour-demo-{tag}"))),
                         ["SHA256SUMS", "demo.rpm"])
        self.assertIn("--build-arg RUST_VERSION=1.99.0 ", self.calls())
        self.assertTrue(os.path.isdir(os.path.join(self.fake, "home/src/crates")))

    def test_snapshot_needs_no_tag_and_leaves_none(self):
        result = self.build("--snapshot")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.isdir(os.path.join(self.app, DIST)))
        self.assertEqual(self.git("tag"), "")

    def test_failed_build_leaves_no_delivery_and_no_container(self):
        result = self.build(TAG)
        self.assertEqual(result.returncode, 1)
        self.assertIn("HEAD is not on", result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.app, "dist")))
        self.assertIn("rm -f container1", self.calls())

    def test_refuses_missing_details_and_a_dirty_tree(self):
        self.assertIn("SAILFISH_PROVIDER_JSON is not set", self.build(TAG, provider="").stderr)
        with open(os.path.join(self.app, "new.txt"), "w"):
            pass
        self.assertIn("not clean", self.build(TAG).stderr)
        self.assertEqual(self.calls(), "")


class Sfdk(unittest.TestCase):
    def sfdk(self, *args):
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "mb2"), "w") as f:
                f.write('#!/bin/sh\nprintf "mb2"; printf " [%s]" "$@"\n')
            os.chmod(os.path.join(root, "mb2"), 0o755)
            return subprocess.run([SFDK, *args], capture_output=True, text=True,
                                  env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}"})

    def test_engine_commands_run_on_the_spot(self):
        self.assertEqual(self.sfdk("engine", "exec", "printf", "%s|", "a b", "c").stdout, "a b|c|")

    def test_target_commands_go_to_mb2_with_the_version_of_the_spec(self):
        self.assertEqual(self.sfdk("-c", "target=T-i486", "build", "--", "--define", "x 1").stdout,
                         "mb2 [--no-fix-version] [--target] [T-i486] [build] [--] [--define] [x 1]")

    def test_anything_else_fails(self):
        for args in ((), ("device", "list"), ("-c", "target=", "build"), ("engine", "stop")):
            self.assertEqual(self.sfdk(*args).returncode, 2, args)


if __name__ == "__main__":
    unittest.main()
