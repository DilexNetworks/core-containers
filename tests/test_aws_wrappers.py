import csv
import json
import os
from pathlib import Path
import pty
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CREDS = "AWS_SHARED_CREDENTIALS_FILE"
CONFIG = "AWS_CONFIG_FILE"
FIXTURE_CREDENTIALS = """[default]
aws_access_key_id = synthetic-key
aws_secret_access_key = synthetic-secret
aws_session_token = synthetic-token
"""
FAKE_DOCKER = """#!/usr/bin/env python3
import json, os, sys

args = sys.argv[1:]
# Resolve Docker's '-e NAME' shorthand using the wrapper process environment.
for i, arg in enumerate(args[:-1]):
    name = args[i + 1]
    if arg == '-e' and name in os.environ:
        args[i + 1] = name + '=' + os.environ[name]
with open(os.environ['DOCKER_CALL'], 'w') as record:
    json.dump(args, record)
print('docker output')
sys.exit(int(os.environ.get('DOCKER_STATUS', 0)))
"""


def fixture(path, content=FIXTURE_CREDENTIALS):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def values(args, option):
    return [value for flag, value in zip(args, args[1:]) if flag == option]


class InstalledWrappers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        metadata = subprocess.check_output(["make", "-s", "github-actions-env"], cwd=ROOT, text=True)
        cls.images = dict(line.split("=", 1) for line in metadata.splitlines())

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.home = root / "fixture home"
        self.work = root / "work dir"
        self.work.mkdir()
        self.record = root / "docker.json"
        self.default = self.home / ".dx/plugins/aws/aws_config/credentials"
        bin_dir = self.home / "bin"
        fixture(bin_dir / "docker", FAKE_DOCKER).chmod(0o755)
        self.env = {
            "PATH": f"{bin_dir}:{Path(sys.executable).parent}:{os.defpath}",
            "HOME": str(self.home),
            "DOCKER_CALL": str(self.record),
        }
        subprocess.run(["make", "-s", "install"], cwd=ROOT, env=self.env,
                       check=True, stdout=subprocess.PIPE)

    def invoke(self, tool, *args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, **env):
        if self.record.exists():
            self.record.unlink()
        return subprocess.run([self.home / "bin" / tool, *args], cwd=self.work, env={**self.env, **env},
                              stdin=stdin, stdout=stdout, stderr=subprocess.PIPE, text=True)

    def docker_args(self, result, status=0):
        self.assertEqual(result.returncode, status, result.stderr)
        return json.loads(self.record.read_text())

    def assert_files(self, args, tool, expected):
        volumes = [f"{self.work}:/work"]
        if tool == "cdk":
            volumes.append(f"{self.home}/.npm:/home/aws/.npm")
        self.assertCountEqual(values(args, "-v"), volumes)
        env = {}
        for entry in values(args, "-e"):
            name, _, value = entry.partition("=")
            env[name] = value
        self.assertEqual({CREDS, CONFIG}.intersection(env), set(expected))
        mounts = []
        for spec in values(args, "--mount"):
            fields = next(csv.reader([spec], strict=True))
            mounts.append(set(fields))
        self.assertEqual(len(mounts), len(expected))
        for variable, source in expected.items():
            self.assertTrue(env[variable].startswith("/"))
            self.assertIn({"type=bind", f"source={source}", f"target={env[variable]}", "readonly"}, mounts)

    def test_default_session(self):
        fixture(self.default)
        for tool in ("aws", "cdk"):
            with self.subTest(tool=tool):
                args = self.docker_args(self.invoke(tool, "--version"))
                self.assert_files(args, tool, {CREDS: self.default})
                for entry in values(args, "-e"):
                    self.assertFalse(entry.startswith(("AWS_PROFILE=", "AWS_REGION=", "AWS_DEFAULT_REGION=")))
                self.assertEqual(args[-3:], [self.images[tool.upper() + "_IMAGE"], tool, "--version"])

    def test_forwarded_snapshot_and_host_config(self):
        fixture(self.default)
        snapshot = self.default.parents[1] / "cli-temporary"
        credentials = fixture(snapshot / "aws_config/credentials", FIXTURE_CREDENTIALS.replace("default", "selected"))
        config = fixture(self.work / 'other, "account"/config', "[profile selected]\n")
        options = ["sts", "get-caller-identity", "--profile", "selected", "--query", "Account || Arn"]
        for tool in ("aws", "cdk"):
            with self.subTest(tool=tool):
                command = options if tool == "aws" else ["synth", "stack name"]
                result = self.invoke(tool, *command, DXAWS_DIR=str(snapshot),
                                     AWS_SHARED_CREDENTIALS_FILE=str(credentials),
                                     AWS_CONFIG_FILE=str(config.relative_to(self.work)),
                                     AWS_PROFILE="selected", AWS_REGION="eu-west-1",
                                     AWS_DEFAULT_REGION="us-west-2", DOCKER_STATUS="37")
                args = self.docker_args(result, status=37)
                self.assert_files(args, tool, {CREDS: credentials, CONFIG: config})
                self.assertEqual(args[-(len(command) + 1):], [tool, *command])
                for pair in ("AWS_PROFILE=selected", "AWS_REGION=eu-west-1", "AWS_DEFAULT_REGION=us-west-2"):
                    self.assertIn(pair, values(args, "-e"))
                self.assertEqual(values(args, "-u"), [f"{os.getuid()}:{os.getgid()}"])
                self.assertEqual(values(args, "-w"), ["/work"])
                if tool == "aws":
                    self.assertIn("AWS_PAGER=", values(args, "-e"))
                    self.assertEqual(result.stdout, "docker output\n")

    def test_explicit_legacy_and_standalone_files(self):
        fixture(self.default)
        legacy = fixture(self.home / ".dxaws/aws_config/credentials")
        config = fixture(self.home / ".aws/config", "[default]\nregion = eu-west-1\n")
        for env, expected in [
            ({"DXAWS_DIR": str(legacy.parent)}, {CREDS: legacy}),
            ({CREDS: str(legacy)}, {CREDS: legacy}),
            ({CONFIG: str(config)}, {CONFIG: config}),
        ]:
            with self.subTest(env=env):
                args = self.docker_args(self.invoke("aws", "configure", "list", **env))
                self.assert_files(args, "aws", expected)

    def test_invalid_explicit_paths_do_not_fall_back(self):
        fixture(self.default)
        missing = self.home / "missing"
        for env in ({"DXAWS_DIR": str(missing)}, {CREDS: str(missing)}, {CONFIG: str(self.work)}):
            with self.subTest(env=env):
                result = self.invoke("aws", "sts", "get-caller-identity", **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("readable file", result.stderr)
                self.assertFalse(self.record.exists())
                self.assertFalse(missing.exists())

    def test_no_session(self):
        fixture(self.home / ".dxaws/aws_config/credentials")
        args = self.docker_args(self.invoke("aws", "--version"))
        self.assert_files(args, "aws", {})
        self.assertEqual(args[-2:], ["aws", "--version"])
        self.assertFalse((self.home / ".dx").exists())

    def test_aws_allocates_tty_only_with_terminal_input_and_output(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        for stdin in (slave, subprocess.DEVNULL):
            for stdout in (slave, subprocess.PIPE):
                with self.subTest(stdin=stdin, stdout=stdout):
                    args = self.docker_args(self.invoke("aws", "--version", stdin=stdin, stdout=stdout))
                    self.assertEqual(args[:3], ["run", "--rm", "-i"])
                    self.assertEqual("-t" in args, stdin == slave and stdout == slave)


if __name__ == "__main__":
    unittest.main()
