import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from radar import config as cfgmod
from radar.server.app import app
from radar.store import Store
from radar.vault import Vault


class TestContainerRuntime(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_env = {k: os.environ.get(k) for k in ("RADAR_CONFIG_LOCAL",)}

    def tearDown(self) -> None:
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        cfgmod.reload()

    def test_store_sets_busy_timeout_and_wal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            s = Store(Path(td) / "radar.db")
            timeout = s.db.execute("PRAGMA busy_timeout").fetchone()[0]
            mode = s.db.execute("PRAGMA journal_mode").fetchone()[0]
            self.assertGreaterEqual(timeout, 30000)
            self.assertEqual(mode.lower(), "wal")

    def test_local_config_sibling_seeds_and_taxonomy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "local.yaml").write_text(f"paths:\n  db: {d}/radar.db\n  vault: {d}/vault\n  cache: {d}/cache\n",
                                          encoding="utf-8")
            (d / "seeds.local.yaml").write_text("orgs:\n  - name: Custom Test Lab\n    github: customtestlab\n",
                                                encoding="utf-8")
            (d / "taxonomy.local.yaml").write_text("modalities:\n  hologram: [hologram]\n", encoding="utf-8")
            os.environ["RADAR_CONFIG_LOCAL"] = str(d / "local.yaml")
            cfg = cfgmod.reload()
            self.assertTrue(any(o["name"] == "Custom Test Lab" for o in cfg.seeds.get("orgs", [])))
            self.assertIn("hologram", cfg.taxonomy.get("modalities", {}))

    def test_vault_seeds_scaffold_without_overwriting(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            vault_dir = d / "vault"
            (d / "local.yaml").write_text(f"paths:\n  db: {d}/radar.db\n  vault: {vault_dir}\n  cache: {d}/cache\n",
                                          encoding="utf-8")
            os.environ["RADAR_CONFIG_LOCAL"] = str(d / "local.yaml")
            cfgmod.reload()
            Vault(Store(d / "radar.db"))
            self.assertTrue((vault_dir / "Home.md").exists())
            self.assertTrue((vault_dir / "Dashboards" / "Frontier Feed.base").exists())
            self.assertTrue((vault_dir / "Templates" / "Research note.md").exists())
            self.assertTrue((vault_dir / ".obsidian" / "app.json").exists())

            # Existing user edits must survive subsequent Vault initialization
            (vault_dir / "Home.md").write_text("# My custom home\n", encoding="utf-8")
            Vault(Store(d / "radar.db"))
            self.assertEqual((vault_dir / "Home.md").read_text(encoding="utf-8"), "# My custom home\n")

    def test_healthz_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "local.yaml").write_text(f"paths:\n  db: {d}/radar.db\n  vault: {d}/vault\n  cache: {d}/cache\n",
                                          encoding="utf-8")
            os.environ["RADAR_CONFIG_LOCAL"] = str(d / "local.yaml")
            cfgmod.reload()
            client = TestClient(app)
            r = client.get("/healthz")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json(), {"status": "ok"})

    def test_docker_packaging_hygiene(self) -> None:
        import re
        root = cfgmod.ROOT
        dockerignore = (root / ".dockerignore").read_text(encoding="utf-8")
        for pat in (".env", "config/local.yaml", "data/", ".compass-forge", ".git"):
            self.assertIn(pat, dockerignore)
        dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("USER 1000:1000", dockerfile)
        self.assertIsNone(re.search(r"\b(?:10|100|192\.168)\.\d+\.\d+\.\d+\b", dockerfile))


if __name__ == "__main__":
    unittest.main()
