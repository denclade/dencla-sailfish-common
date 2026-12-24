#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Dennis Burgermeister
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for the scripts around the SDK, each in a made-up app that has this
module as its submodule: setup-host.sh, ide-prebuild.sh, engine-cargo.sh and
rust-version.sh, qml-parse-check.sh, cmake/CheckRustFresh.cmake. Engine and
emulator are stand-ins."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

COMMON = Path(__file__).resolve().parents[1]
TEMPLATE = "SAILFISH_SDK_PATH=$HOME/SailfishOS\nSAILFISH_SDK_TARGET=SailfishOS-5.1.0.11-i486\n"
TOOLCHAIN = '[toolchain]\nchannel = "1.99.0"\nprofile = "minimal"\n'


class AppTest(unittest.TestCase):
    """An app at clients/sailfish of a monorepo, with copies of the scripts."""

    SCRIPTS = ()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve()
        self.app = self.repo / "clients/sailfish"
        self.scripts = self.app / "3rdparty/dencla-sailfish-common/scripts"
        self.scripts.mkdir(parents=True)
        for name in self.SCRIPTS:
            shutil.copy(COMMON / "scripts" / name, self.scripts)
        self.write(self.app / ".env.template", TEMPLATE)

    def write(self, path, text, mode=0o644):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        path.chmod(mode)

    def run_script(self, name, *args, cwd=None, **env):
        # The caller's tools but no sfdk, and nothing of the caller's SDK setup.
        path = os.pathsep.join(d for d in os.environ["PATH"].split(os.pathsep)
                               if not os.path.exists(os.path.join(d, "sfdk")))
        return subprocess.run([shutil.which("bash"), str(self.scripts / name), *args], cwd=cwd or self.app,
                              env={"PATH": path, "HOME": str(self.repo), **env}, capture_output=True, text=True)


class SetupHost(AppTest):
    SCRIPTS = ("setup-host.sh",)

    def setUp(self):
        super().setUp()
        self.write(self.app / "mise.toml", "[env]\n")

    def test_records_the_app_path_and_creates_env(self):
        result = self.run_script("setup-host.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.app / ".microvm-state/host-workspace").read_text(), f"{self.app}\n")
        self.assertEqual(os.listdir(self.app / ".microvm-state"), ["host-workspace"])
        self.assertEqual((self.app / ".env").read_text(), TEMPLATE)

    def test_keeps_an_existing_env_file(self):
        self.write(self.app / ".env", "SAILFISH_SDK_TARGET=mine\n")
        self.assertEqual(self.run_script("setup-host.sh").returncode, 0)
        self.assertEqual((self.app / ".env").read_text(), "SAILFISH_SDK_TARGET=mine\n")

    def test_refuses_the_sandbox_and_other_directories(self):
        self.assertIn("on the SDK host", self.run_script("setup-host.sh", IN_SAILFISH_SANDBOX="true").stderr)
        self.assertIn("from the app's root", self.run_script("setup-host.sh", cwd=self.repo).stderr)
        self.assertFalse((self.app / ".microvm-state").exists())


class IdePrebuild(AppTest):
    SCRIPTS = ("ide-prebuild.sh",)

    def test_runs_without_an_env_file(self):
        # Regression: grep's exit 2 on the missing .env ended the script
        # silently under pipefail, and the IDE only saw "exited with code 2".
        result = self.run_script("ide-prebuild.sh", "SailfishOS-5.1.0.11-aarch64")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f"no sfdk at {self.repo}/SailfishOS/bin/sfdk", result.stderr)

    def test_env_file_overrides_the_template(self):
        self.write(self.app / ".env", "SAILFISH_SDK_PATH=/opt/sdk\n")
        self.assertIn("no sfdk at /opt/sdk/bin/sfdk", self.run_script("ide-prebuild.sh").stderr)

    def test_unknown_architecture(self):
        self.assertIn("no Rust triple known for target 'Foo-armv5'",
                      self.run_script("ide-prebuild.sh", "Foo-armv5").stderr)

    def test_builds_the_core_for_the_target_from_any_directory(self):
        self.write(self.scripts / "engine-cargo.sh", '#!/bin/sh\necho "$PWD $SAILFISH_SDK_TARGET $*"\n', 0o755)
        result = self.run_script("ide-prebuild.sh", "SailfishOS-5.1.0.11-armv7hl", cwd=self.repo,
                                 IN_SAILFISH_SANDBOX="true")
        self.assertEqual(result.stdout.splitlines()[-1],
                         f"{self.app} SailfishOS-5.1.0.11-armv7hl rust build --release "
                         "--target armv7-unknown-linux-gnueabihf")


class EngineCargo(AppTest):
    SCRIPTS = ("engine-cargo.sh", "rust-version.sh")

    def setUp(self):
        super().setUp()
        # The engine runs commands on the spot; its cargo reports how it was called.
        self.write(self.scripts / "engine-exec.sh", '#!/bin/sh\nexec "$@"\n', 0o755)
        self.write(self.repo / ".rustup/toolchains/1.99.0-i686-unknown-linux-gnu/bin/cargo",
                   '#!/bin/sh\necho "in $PWD"\nprintf "[%s]" "$@"; echo\n'
                   'echo "cc $CC_aarch64_unknown_linux_gnu"\nexit "${CARGO_EXIT:-0}"\n', 0o755)
        (self.app / "rust").mkdir()
        self.write(self.repo / "crates/rust-toolchain.toml", TOOLCHAIN)

    def test_runs_cargo_of_the_pinned_version_and_keeps_the_arguments(self):
        result = self.run_script("engine-cargo.sh", "rust", "build", "--features", "a b")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [f"in {self.app}/rust", "[build][--features][a b]",
                                                      f"cc {self.scripts}/sb2-cc.sh"])

    def test_directories_outside_the_app_and_the_status_of_cargo(self):
        result = self.run_script("engine-cargo.sh", "../../crates", "test", CARGO_EXIT="7")
        self.assertEqual(result.returncode, 7)
        self.assertIn(f"in {self.repo}/crates", result.stdout)

    def test_the_apps_own_version_comes_first(self):
        self.write(self.app / "rust/rust-toolchain.toml", TOOLCHAIN.replace("1.99", "1.98"))
        result = self.run_script("engine-cargo.sh", "rust", "check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("has no Rust toolchain 1.98.0-i686-unknown-linux-gnu", result.stderr)

    def test_an_app_without_rust(self):
        (self.repo / "crates/rust-toolchain.toml").unlink()
        self.assertEqual(self.run_script("rust-version.sh").stdout, "")
        self.assertIn("no rust-toolchain.toml", self.run_script("engine-cargo.sh", "rust", "check").stderr)


class QmlParseCheck(AppTest):
    SCRIPTS = ("qml-parse-check.sh",)
    # scp keeps the generated file, ssh answers what the test asks for.
    EMULATOR = """#!/usr/bin/env bash
case "$1" in
    scp) cp "$2" "$STUB_DIR/check.qml"; echo "${3#:}" >"$STUB_DIR/remote" ;;
    ssh) printf '%s\\n' "$2" >"$STUB_DIR/command"
         printf '%b' "$QMLSCENE_OUTPUT"; exit "${QMLSCENE_EXIT:-0}" ;;
esac
"""

    def setUp(self):
        super().setUp()
        self.write(self.scripts / "emulator.sh", self.EMULATOR, 0o755)
        self.write(self.app / "rpm/harbour-demo.spec", "Name:       harbour-demo\n")
        for name in ("harbour-demo.qml", "pages/TaskPage.qml"):
            self.write(self.app / "qml" / name, "")

    def check(self, output, status=0):
        return self.run_script("qml-parse-check.sh", STUB_DIR=str(self.repo), QMLSCENE_OUTPUT=output,
                               QMLSCENE_EXIT=str(status))

    def test_passes_when_nothing_is_broken(self):
        self.assertEqual(self.check("x.qml:22: checked 2 files, 0 broken\\n").returncode, 0)

    def test_fails_on_a_broken_file_and_names_it(self):
        result = self.check("x.qml:15: FAIL pages/TaskPage.qml: Expected token\\nx.qml:22: checked 2 files, 1 broken\\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL pages/TaskPage.qml: Expected token", result.stdout)

    def test_a_run_without_result_fails(self):
        # Regression: a qmlscene that never reached onCompleted (timeout, no
        # window) used to end the check with exit 0 and no output.
        result = self.check("could not connect\\n", 124)
        self.assertEqual(result.returncode, 1)
        self.assertIn("could not connect", result.stderr)
        self.assertEqual(self.check("could not connect\\n").returncode, 1)
        self.assertEqual(self.check("checked 0 files, 0 broken\\n").returncode, 1)

    def test_loads_every_shipped_file_from_a_scratch_file_of_its_own(self):
        self.check("checked 2 files, 0 broken\\n")
        generated = (self.repo / "check.qml").read_text()
        self.assertIn('"file:///usr/share/harbour-demo/qml/harbour-demo.qml"', generated)
        self.assertIn('"file:///usr/share/harbour-demo/qml/pages/TaskPage.qml"', generated)
        remote = (self.repo / "remote").read_text().strip()
        self.assertRegex(remote, r"^/tmp/harbour-demo-.+\.qml$")
        self.assertIn(f"rm -f {remote}", (self.repo / "command").read_text())


@unittest.skipUnless(shutil.which("cmake"), "needs cmake")
class RustFresh(AppTest):
    def fresh(self):
        return subprocess.run(["cmake", f"-DLIB={self.repo}/core.a", f"-DSOURCE_LIST={self.repo}/sources",
                               f"-DSOURCE_ROOT={self.repo}", "-P", str(COMMON / "cmake/CheckRustFresh.cmake")],
                              capture_output=True, text=True)

    def test_missing_current_and_outdated(self):
        source, library = self.repo / "src/lib.rs", self.repo / "core.a"
        self.write(source, "")
        self.write(self.repo / "sources", f"{source}\n")
        self.assertIn("is missing", self.fresh().stderr)
        self.write(library, "")
        for source_time, code in ((100, 0), (200, 0), (300, 1)):
            os.utime(source, (source_time, source_time))
            os.utime(library, (200, 200))
            result = self.fresh()
            self.assertEqual(result.returncode != 0, bool(code), result.stderr)
        self.assertIn("starting with src/lib.rs", " ".join(result.stderr.split()))


if __name__ == "__main__":
    unittest.main()
