# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the scripts of the release workflow: cloud-publish.sh against a
made-up Forgejo, cloud-test-containers.sh against a made-up Docker.

    python3 -m unittest discover -s tests -p 'test_*release.py'
"""

import hashlib
import os
import subprocess
import tempfile
import unittest

from forgejo_fake import SCRIPTS, PublishTest

TAG = "cloud-v1.1.0"
ARCHIVE = f"demo-{TAG}.tar.zst"


class Publish(PublishTest):
    TAG = TAG

    def setUp(self):
        super().setUp()
        self.write(f"dist/{ARCHIVE}", "bundle")
        self.write(f"dist/{ARCHIVE}.sha256", f"{hashlib.sha256(b'bundle').hexdigest()}  {ARCHIVE}\n")

    def publish(self, tag=TAG):
        return self.run_script("cloud-publish.sh", "demo", tag)

    def test_creates_the_release_with_both_files(self):
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.state["release"]["tag_name"], TAG)
        # App and server may have the same version; only the tag tells them apart.
        self.assertEqual(self.state["release"]["name"], TAG)
        self.assertFalse(self.state["release"]["prerelease"])
        self.assertEqual(self.state["release"]["body"].splitlines(),
                         ['- (f) "Quoted" and C:\\path', "", f"Server bundle for d0b: app deploy demo {TAG}"])
        self.assertEqual(sorted(self.state["assets"].values()), [ARCHIVE, ARCHIVE + ".sha256"])

    def test_complete_release_stays(self):
        self.publish()
        before = dict(self.state["assets"])
        self.state["calls"].clear()
        self.assertIn("complete", self.publish().stdout)
        self.assertEqual(self.state["assets"], before)
        self.assertFalse([c for c in self.state["calls"] if not c.startswith("GET")])

    def test_half_upload_is_replaced_and_foreign_files_stay(self):
        self.state["release"] = {"id": 7}
        self.state["assets"] = {3: "notes.txt", 4: ARCHIVE}
        self.assertEqual(self.publish().returncode, 0)
        self.assertNotIn(4, self.state["assets"])
        self.assertEqual(sorted(self.state["assets"].values()), [ARCHIVE, ARCHIVE + ".sha256", "notes.txt"])

    def test_refuses_probes_and_damaged_bundles(self):
        self.assertIn("no server release tag", self.publish("pr-12").stderr)
        with open(os.path.join(self.root, "dist", ARCHIVE), "a") as f:
            f.write("x")
        self.assertIn("does not match", self.publish().stderr)
        self.assertEqual(self.state["calls"], [])


class Containers(unittest.TestCase):
    def run_with(self, uid, tool="docker"):
        with tempfile.TemporaryDirectory() as root:
            quadlets = os.path.join(root, "deploy/containers/quadlets")
            os.makedirs(quadlets)
            open(os.path.join(root, "deploy/MANIFEST"), "w").close()
            with open(os.path.join(root, "deploy/containers/build.env"), "w") as f:
                f.write("PB_VERSION=1.2.3\n")
            with open(os.path.join(quadlets, "demo-pb.container"), "w") as f:
                f.write("Volume=/srv/demo/pb_data:/pb/pb_data\nRunInit=true\nHealthCmd=wget -q http://127.0.0.1/\n")
            fake = os.path.join(root, tool)
            with open(fake, "w") as f:
                f.write(f'#!/bin/sh\necho "$@" >>{root}/calls\ncase "$*" in *"id -u") echo {uid} ;; esac\n')
            os.chmod(fake, 0o755)
            result = subprocess.run([os.path.join(SCRIPTS, "cloud-test-containers.sh"), "demo"], cwd=root,
                                    capture_output=True, text=True,
                                    env={**os.environ, "PATH": f"{root}:{os.environ['PATH']}", "CONTAINER_TOOL": tool})
            with open(os.path.join(root, "calls")) as f:
                return result, f.read()

    def test_docker_starts_the_role_locked_down(self):
        result, calls = self.run_with(1000)
        self.assertEqual((result.returncode, result.stdout), (0, "ok     pb\n"), result.stderr)
        self.assertIn("build -q --pull --build-arg PB_VERSION=1.2.3 ", calls)
        for option in ("--read-only", "--cap-drop=all", "--security-opt=no-new-privileges",
                       "--tmpfs /pb/pb_data:mode=1777", "--init"):
            self.assertIn(option, calls)
        # Docker does not know Podman's mapping.
        self.assertNotIn("userns", calls)

    def test_podman_maps_the_user_as_on_d0b(self):
        _, calls = self.run_with(1000, "podman")
        self.assertIn("--pull=always", calls)
        self.assertIn("--userns=keep-id:uid=1000,gid=1000", calls)

    def test_root_fails(self):
        result, _ = self.run_with(0)
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAILED pb", result.stdout)


if __name__ == "__main__":
    unittest.main()
