#!/usr/bin/env python3
"""Tests for multi-instance support (--instance / `instance` commands).

Everything runs in subprocesses against a temp ILINK_INSTANCES_DIR:
ilink.py resolves data/state paths at import time, so in-process
imports cannot exercise --instance derivation. No network: health is
--offline, sessions/owners are fabricated files.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ILINK = os.path.join(REPO, "ilink.py")


class MultiInstanceTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ilink-test-instances-")
        self.env = dict(os.environ)
        self.env["ILINK_INSTANCES_DIR"] = self.root
        # A stray preset must not leak into instance derivation.
        self.env.pop("ILINK_INSTANCE", None)
        self.env.pop("ILINK_HOOK_STATE_DIR", None)
        self.env.pop("ILINK_HOOK_STATE", None)

    def run_cli(self, *args, env_extra=None):
        env = dict(self.env)
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, ILINK, *args],
            capture_output=True, text=True, env=env, timeout=60)

    def add(self, name):
        r = self.run_cli("instance", "add", name)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_invalid_names_rejected_without_side_effects(self):
        for bad in ("../evil", "", "-lead", "a b", "x" * 33, "a/b"):
            r = self.run_cli("--instance", bad, "instance", "list")
            self.assertEqual(r.returncode, 2, (bad, r.stdout, r.stderr))
            r = self.run_cli("instance", "add", bad)
            self.assertEqual(r.returncode, 2, (bad, r.stdout, r.stderr))
        # Nothing was created anywhere under the instances root.
        self.assertEqual(os.listdir(self.root), [])

    def test_instance_path_derivation(self):
        r = self.run_cli("--instance", "xiaohao", "instance", "path",
                         "xiaohao")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"data={self.root}/xiaohao/data", r.stdout)
        self.assertIn(f"state={self.root}/xiaohao/state", r.stdout)
        # --instance=NAME form, and --instance wins over a preset
        # ILINK_DATA_DIR (health reads the instance dir, not the preset).
        self.add("main")
        preset = tempfile.mkdtemp(prefix="ilink-test-preset-")
        r = self.run_cli("--instance=main", "health", "--offline",
                         env_extra={"ILINK_DATA_DIR": preset})
        self.assertEqual(r.stdout.splitlines()[0], "instance: main")
        self.assertFalse(os.path.exists(os.path.join(preset, "media")))

    def test_add_generates_files_and_refuses_duplicate(self):
        r = self.add("xiaohao")
        self.assertIn("INSTANCE_CREATED:xiaohao", r.stdout)
        base = os.path.join(self.root, "xiaohao")
        for d in (base, os.path.join(base, "data"),
                  os.path.join(base, "state")):
            self.assertTrue(os.path.isdir(d))
            self.assertEqual(os.stat(d).st_mode & 0o777, 0o700)
        with open(os.path.join(base, "hook.sh")) as f:
            hook = f.read()
        self.assertIn('ILINK_INSTANCE="xiaohao"', hook)
        self.assertIn("ilink-watch.sh", hook)
        with open(os.path.join(base, "worker-prompt.md")) as f:
            prompt = f.read()
        self.assertIn("xiaohao", prompt)
        self.assertIn("--instance xiaohao", prompt)
        self.assertIn(os.path.join(base, "data"), prompt)
        r = self.run_cli("instance", "add", "xiaohao")
        self.assertEqual(r.returncode, 1)
        self.assertIn("INSTANCE_EXISTS", r.stderr)

    def test_two_instances_isolated_in_list_and_health(self):
        self.add("main")
        self.add("xiaohao")
        # Fabricate main as logged-in + bound; xiaohao stays bare.
        data = os.path.join(self.root, "main", "data")
        with open(os.path.join(data, "session.json"), "w") as f:
            json.dump({"bot_token": "fake", "login_at": 1}, f)
        with open(os.path.join(data, "owner.json"), "w") as f:
            json.dump({"owner_id": "o1", "owner_ids": ["o1"]}, f)
        state = os.path.join(self.root, "xiaohao", "state")
        with open(os.path.join(state, "ilink-pending.json"), "w") as f:
            json.dump({"msgs": [{"message_id": 1}]}, f)

        r = self.run_cli("instance", "list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("main logged_in=yes owners=1 pending=0", r.stdout)
        self.assertIn("xiaohao logged_in=no owners=0 pending=1",
                      r.stdout)

        r = self.run_cli("instance", "health", "--offline")
        # xiaohao is not logged in -> aggregate exit non-zero, but both
        # instances are reported under their own headers.
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("=== instance main ===", r.stdout)
        self.assertIn("=== instance xiaohao ===", r.stdout)
        self.assertIn("instance: main", r.stdout)
        self.assertIn("instance: xiaohao", r.stdout)

    def test_health_without_instance_has_no_instance_line(self):
        data = tempfile.mkdtemp(prefix="ilink-test-single-")
        state = tempfile.mkdtemp(prefix="ilink-test-single-state-")
        r = self.run_cli("health", "--offline",
                         env_extra={"ILINK_DATA_DIR": data,
                                    "ILINK_HOOK_STATE_DIR": state})
        self.assertNotIn("instance:", r.stdout)


if __name__ == "__main__":
    unittest.main()
