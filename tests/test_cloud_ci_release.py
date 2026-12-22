# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the scripts of the release workflow: cloud-publish.sh against a
made-up Forgejo, cloud-test-containers.sh against a made-up Docker.

    python3 -m unittest discover -s tests -p 'test_*release.py'
"""

import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
TAG = "cloud-v1.1.0"
ARCHIVE = f"demo-{TAG}.tar.zst"


class Forgejo(BaseHTTPRequestHandler):
    """One release with its assets, in the field order of the real API."""

    def answer(self, status, body=None):
        data = b"" if body is None else json.dumps(body, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_request(self):
        state = self.server.state
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        state["calls"].append(f"{self.command} {self.path}")
        if self.headers.get("Authorization") != "token secret":
            return self.answer(401)
        releases = "/api/v1/repos/sailfish/demo/releases"
        if self.path == f"{releases}/tags/{TAG}":
            return self.answer(200, state["release"]) if state["release"] else self.answer(404)
        if self.command == "POST" and self.path == releases:
            state["release"] = {"id": 7, **json.loads(body), "author": {"id": 1, "login": "x"}}
            return self.answer(201, state["release"])
        if self.command == "GET" and self.path == f"{releases}/7/assets":
            return self.answer(200, [{"id": i, "name": n, "size": 1} for i, n in state["assets"].items()])
        match = re.fullmatch(rf"{releases}/7/assets/(\d+)", self.path)
        if self.command == "DELETE" and match:
            del state["assets"][int(match[1])]
            return self.answer(204)
        match = re.fullmatch(rf"{releases}/7/assets\?name=(.+)", self.path)
        if self.command == "POST" and match:
            state["last_id"] += 1
            state["assets"][state["last_id"]] = match[1]
            return self.answer(201, {})
        return self.answer(500)

    do_GET = do_POST = do_DELETE = handle_request

    def log_message(self, *args):
        pass


class Publish(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        os.mkdir(os.path.join(self.root, "dist"))
        with open(os.path.join(self.root, "dist", ARCHIVE), "w") as f:
            f.write("bundle")
        with open(os.path.join(self.root, "dist", ARCHIVE + ".sha256"), "w") as f:
            f.write(f"{hashlib.sha256(b'bundle').hexdigest()}  {ARCHIVE}\n")
        for command in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"],
                        ["tag", "-a", TAG, "--cleanup=verbatim", "-m", 'demo 1.1.0\n\n- (f) "Quoted" and C:\\path']):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@invalid", "-c", "commit.gpgSign=false",
                            "-c", "tag.gpgSign=false", *command], cwd=self.root, check=True)
        self.server = HTTPServer(("127.0.0.1", 0), Forgejo)
        self.server.state = self.state = {"release": None, "assets": {}, "calls": [], "last_id": 10}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def publish(self, tag=TAG):
        return subprocess.run(
            [os.path.join(SCRIPTS, "cloud-publish.sh"), "demo", tag], cwd=self.root, capture_output=True, text=True,
            env={**os.environ, "FORGEJO_TOKEN": "secret", "FORGEJO_REPOSITORY": "sailfish/demo",
                 "FORGEJO_API": f"http://127.0.0.1:{self.server.server_port}/api/v1"})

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
