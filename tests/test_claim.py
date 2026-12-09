"""Тесты реестра задач агентов ``tools/claim.py`` (см. AGENT_TEAM_PROMPT.md §6.7)."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CLAIM_PY = ROOT / "tools" / "claim.py"
GIT = shutil.which("git")


def _load_module():
    spec = importlib.util.spec_from_file_location("teddy_claim", CLAIM_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MOD = _load_module()


class PureLogicTest(unittest.TestCase):
    def test_build_claim_shape(self):
        claim = MOD.build_claim("t1", "pc1", "pc1", "agent/pc1/t1", 1800,
                                note="n", now="2026-12-09T10:00:00Z")
        self.assertEqual(claim["task_id"], "t1")
        self.assertEqual(claim["owner"], "pc1")
        self.assertEqual(claim["ttl_seconds"], 1800)
        self.assertEqual(claim["started_at"], claim["heartbeat_at"])

    def test_is_expired(self):
        fresh = MOD.build_claim("t", "o", "o", "b", 1800,
                                now=MOD.now_utc())
        self.assertFalse(MOD.is_expired(fresh))

        old = MOD.build_claim("t", "o", "o", "b", 60,
                              now=(datetime.now(timezone.utc) - timedelta(hours=1))
                              .strftime(MOD.TS_FMT))
        self.assertTrue(MOD.is_expired(old))

        no_stamp = {"owner": "o"}
        self.assertTrue(MOD.is_expired(no_stamp))

    def test_decide(self):
        now = MOD.now_utc()
        self.assertEqual(MOD.decide(None, "me", now), "free")
        other = MOD.build_claim("t", "other", "other", "b", 1800, now=now)
        self.assertEqual(MOD.decide(other, "me", now), "held_by_other")
        mine = MOD.build_claim("t", "me", "me", "b", 1800, now=now)
        self.assertEqual(MOD.decide(mine, "me", now), "held_by_self")
        stale = MOD.build_claim("t", "other", "other", "b", 0, now=now)
        self.assertEqual(MOD.decide(stale, "me", now), "free")

    def test_parse_claims_skips_template_and_garbage(self):
        files = {
            "claims/a.json": json.dumps({"task_id": "a", "owner": "x"}),
            "claims/_template.json": json.dumps({"task_id": "<task-id>"}),
            "claims/broken.json": "{not json",
            "claims/readme.md": "text",
        }
        claims = MOD.parse_claims(files)
        self.assertEqual([c["task_id"] for c in claims], ["a"])


@unittest.skipUnless(GIT, "git не найден в PATH")
class IntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="teddy_claim_test_")
        self.remote = Path(self.tmp) / "remote.git"
        self.A = Path(self.tmp) / "A"
        self.B = Path(self.tmp) / "B"
        subprocess.run([GIT, "init", "--bare", "-q", str(self.remote)], check=True)
        subprocess.run([GIT, "clone", "-q", str(self.remote), str(self.A)], check=True)
        # непустая база: коммит из A, чтобы репозиторий не был «пустым»
        subprocess.run([GIT, "-C", str(self.A), "config", "user.email", "t@teddy.local"], check=True)
        subprocess.run([GIT, "-C", str(self.A), "config", "user.name", "teddy-test"], check=True)
        subprocess.run([GIT, "-C", str(self.A), "commit", "--allow-empty", "-q", "-m", "init"], check=True)
        subprocess.run([GIT, "-C", str(self.A), "push", "-q", "origin", "HEAD"], check=True)
        subprocess.run([GIT, "clone", "-q", str(self.remote), str(self.B)], check=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def claim(self, cwd, *args):
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            [sys.executable, str(CLAIM_PY), *args],
            cwd=str(cwd), capture_output=True, text=True,
            encoding="utf-8", errors="replace", env=env,
        )

    def test_push_cas_single_winner(self):
        self.assertEqual(self.claim(self.A, "init").returncode, 0)

        first = self.claim(self.A, "claim", "t1", "--owner", "A")
        self.assertEqual(first.returncode, 0, first.stderr)

        second = self.claim(self.B, "claim", "t1", "--owner", "B")
        self.assertEqual(second.returncode, 2)
        self.assertIn("HELD_BY_OTHER", second.stdout)

        self.assertEqual(self.claim(self.B, "claim", "t2", "--owner", "B").returncode, 0)

        listing = self.claim(self.A, "list").stdout
        self.assertIn("t1", listing)
        self.assertIn("t2", listing)

        self.assertEqual(self.claim(self.A, "release", "t1", "--owner", "A").returncode, 0)
        self.assertEqual(self.claim(self.B, "claim", "t1", "--owner", "B").returncode, 0)

    def test_expiry_allows_reclaim(self):
        self.assertEqual(self.claim(self.A, "init").returncode, 0)
        self.assertEqual(
            self.claim(self.A, "claim", "t3", "--owner", "A", "--ttl", "0").returncode, 0)
        time.sleep(1.2)
        self.assertEqual(self.claim(self.B, "claim", "t3", "--owner", "B").returncode, 0)

    def test_heartbeat_owner_only_and_reap(self):
        self.assertEqual(self.claim(self.A, "init").returncode, 0)
        self.assertEqual(self.claim(self.A, "claim", "t4", "--owner", "A").returncode, 0)
        self.assertEqual(self.claim(self.B, "heartbeat", "t4", "--owner", "B").returncode, 1)
        self.assertEqual(self.claim(self.A, "heartbeat", "t4", "--owner", "A").returncode, 0)

        self.assertEqual(
            self.claim(self.A, "claim", "t5", "--owner", "A", "--ttl", "0").returncode, 0)
        time.sleep(1.2)
        self.assertEqual(self.claim(self.B, "reap").returncode, 0)
        self.assertEqual(self.claim(self.B, "claim", "t5", "--owner", "B").returncode, 0)

    def remote_claim(self, task):
        proc = subprocess.run(
            [GIT, "--git-dir", str(self.remote), "show", f"claims:claims/{task}.json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        return json.loads(proc.stdout) if proc.returncode == 0 else None

    def test_heartbeat_checkpoints_head_and_progress(self):
        self.assertEqual(self.claim(self.A, "init").returncode, 0)
        self.assertEqual(self.claim(self.A, "claim", "t7", "--owner", "A").returncode, 0)
        hb = self.claim(self.A, "heartbeat", "t7", "--owner", "A", "--progress", "wip")
        self.assertEqual(hb.returncode, 0, hb.stderr)
        data = self.remote_claim("t7")
        self.assertEqual(len(data["head"]), 40)
        self.assertEqual(data["progress"], "wip")

    def test_takeover_preserves_progress_and_history(self):
        self.assertEqual(self.claim(self.A, "init").returncode, 0)
        self.assertEqual(
            self.claim(self.A, "claim", "t6", "--owner", "A", "--ttl", "0").returncode, 0)
        self.assertEqual(
            self.claim(self.A, "heartbeat", "t6", "--owner", "A", "--progress", "half done").returncode, 0)

        # ttl=0 => лиза сразу просрочена, перехват разрешён
        takeover = self.claim(self.B, "takeover", "t6", "--owner", "B")
        self.assertEqual(takeover.returncode, 0, takeover.stderr)
        self.assertIn("RESUME", takeover.stdout)

        data = self.remote_claim("t6")
        self.assertEqual(data["owner"], "B")
        self.assertIn("A", data["prev_owners"])
        self.assertEqual(data["progress"], "half done")
        self.assertEqual(len(data["head"]), 40)


if __name__ == "__main__":
    unittest.main()
