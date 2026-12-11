import os
import re
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestContainerRuntime(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_env = {k: os.environ.get(k) for k in ("RADAR_ROOT", "RADAR_CONFIG_LOCAL")}

    def tearDown(self) -> None:
        from radar import config as cfgmod
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        cfgmod.reload()

    def test_store_sets_busy_timeout_wal_and_closes(self) -> None:
        from radar.store import Store
        with tempfile.TemporaryDirectory() as td:
            with Store(Path(td) / "radar.db") as s:
                timeout = s.db.execute("PRAGMA busy_timeout").fetchone()[0]
                mode = s.db.execute("PRAGMA journal_mode").fetchone()[0]
                self.assertGreaterEqual(timeout, 30000)
                self.assertEqual(mode.lower(), "wal")

    def test_local_config_sibling_seeds_and_taxonomy_isolated(self) -> None:
        from radar import config as cfgmod
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # Fake repo root with a host seeds.local.yaml that must NOT bleed into an isolated RADAR_CONFIG_LOCAL dir
            fake_root = d / "repo"
            (fake_root / "config").mkdir(parents=True)
            for fname in ("radar.yaml", "seeds.yaml", "taxonomy.yaml"):
                (fake_root / "config" / fname).write_text((REPO_ROOT / "config" / fname).read_text(encoding="utf-8"),
                                                          encoding="utf-8")
            (fake_root / "config" / "seeds.local.yaml").write_text(
                "orgs:\n  - name: Host Only Lab\n    github: hostonlylab\n", encoding="utf-8")
            os.environ["RADAR_ROOT"] = str(fake_root)

            ext = d / "mounted"
            ext.mkdir()
            (ext / "local.yaml").write_text(
                f"paths:\n  db: {ext}/radar.db\n  vault: {ext}/vault\n  cache: {ext}/cache\n", encoding="utf-8")
            os.environ["RADAR_CONFIG_LOCAL"] = str(ext / "local.yaml")

            # Absent sibling files must NOT fall back to RADAR_ROOT/config/*.local.yaml
            cfg = cfgmod.reload()
            self.assertFalse(any(o["name"] == "Host Only Lab" for o in cfg.seeds.get("orgs", [])))

            # Present sibling files beside RADAR_CONFIG_LOCAL ARE loaded
            (ext / "seeds.local.yaml").write_text(
                "orgs:\n  - name: Custom Test Lab\n    github: customtestlab\n", encoding="utf-8")
            (ext / "taxonomy.local.yaml").write_text("modalities:\n  hologram: [hologram]\n", encoding="utf-8")
            cfg = cfgmod.reload()
            self.assertTrue(any(o["name"] == "Custom Test Lab" for o in cfg.seeds.get("orgs", [])))
            self.assertIn("hologram", cfg.taxonomy.get("modalities", {}))

    def test_vault_seeds_scaffold_safely_without_overwriting_or_symlinks(self) -> None:
        from radar import config as cfgmod
        from radar.store import Store
        from radar.vault import Vault
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            vault_dir = d / "vault"
            vault_dir.mkdir()
            # Dangling symlink must NOT be followed/created through
            escaped = d / "escaped.md"
            (vault_dir / "Home.md").symlink_to(escaped)

            (d / "local.yaml").write_text(
                f"paths:\n  db: {d}/radar.db\n  vault: {vault_dir}\n  cache: {d}/cache\n", encoding="utf-8")
            os.environ["RADAR_CONFIG_LOCAL"] = str(d / "local.yaml")
            cfgmod.reload()
            with Store(d / "radar.db") as st:
                Vault(st)
                self.assertFalse(escaped.exists())
                self.assertTrue((vault_dir / "Dashboards" / "Frontier Feed.base").exists())
                self.assertTrue((vault_dir / "Templates" / "Research note.md").exists())
                self.assertTrue((vault_dir / ".obsidian" / "app.json").exists())
                self.assertFalse((vault_dir / ".obsidian" / "workspace.json").exists())

                # Remove symlink, let Vault seed Home.md, then confirm user edits survive
                (vault_dir / "Home.md").unlink()
                Vault(st)
                self.assertTrue((vault_dir / "Home.md").exists())
                (vault_dir / "Home.md").write_text("# My custom home\n", encoding="utf-8")
                Vault(st)
                self.assertEqual((vault_dir / "Home.md").read_text(encoding="utf-8"), "# My custom home\n")

    def test_healthz_endpoint(self) -> None:
        from fastapi.testclient import TestClient
        from radar import config as cfgmod
        from radar.server.app import app
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "local.yaml").write_text(
                f"paths:\n  db: {d}/radar.db\n  vault: {d}/vault\n  cache: {d}/cache\n", encoding="utf-8")
            os.environ["RADAR_CONFIG_LOCAL"] = str(d / "local.yaml")
            cfgmod.reload()
            client = TestClient(app)
            # First call creates DB; second call exercises read-only fast path
            for _ in range(2):
                r = client.get("/healthz")
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json(), {"status": "ok"})

    def test_docker_packaging_hygiene(self) -> None:
        dockerignore = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")
        for pat in (".env", ".venv", ".claude", "config/local.yaml", "*.local.yaml", "recipes/", "data/",
                    ".compass-forge", ".git", "**/.DS_Store", "vault/Items/", "vault/.obsidian/*",
                    "!vault/.obsidian/app.json"):
            self.assertIn(pat, dockerignore)
        dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("USER 1000:1000", dockerfile)
        self.assertIn("--host", dockerfile)
        self.assertIn("0.0.0.0", dockerfile)
        self.assertIsNone(re.search(r"\b(?:10|100|192\.168)\.\d+\.\d+\.\d+\b", dockerfile))


if __name__ == "__main__":
    unittest.main()
