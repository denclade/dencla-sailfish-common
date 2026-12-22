# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later
"""A made-up Forgejo for the tests of cloud-publish.sh and app-publish.sh."""

import json
import os
import re
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")


class Forgejo(BaseHTTPRequestHandler):
    """One release (server.tag) with its assets, in the field order of the real API."""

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
        if self.path == f"{releases}/tags/{self.server.tag}":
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


class PublishTest(unittest.TestCase):
    """Runs a publish script against the fake, in a repository whose HEAD
    carries TAG (set by the subclass)."""

    TAG = None

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        for command in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "x"],
                        ["tag", "-a", self.TAG, "--cleanup=verbatim", "-m",
                         'demo 1.1.0\n\n- (f) "Quoted" and C:\\path']):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@invalid", "-c", "commit.gpgSign=false",
                            "-c", "tag.gpgSign=false", *command], cwd=self.root, check=True)
        self.server = HTTPServer(("127.0.0.1", 0), Forgejo)
        self.server.tag = self.TAG
        self.server.state = self.state = {"release": None, "assets": {}, "calls": [], "last_id": 10}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def write(self, path, content):
        path = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(content)

    def run_script(self, name, *args):
        return subprocess.run(
            [os.path.join(SCRIPTS, name), *args], cwd=self.root, capture_output=True, text=True,
            env={**os.environ, "FORGEJO_TOKEN": "secret", "FORGEJO_REPOSITORY": "sailfish/demo",
                 "FORGEJO_API": f"http://127.0.0.1:{self.server.server_port}/api/v1"})
