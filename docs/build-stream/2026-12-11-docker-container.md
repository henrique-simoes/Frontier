# Containerize Frontier for always-on Linux Docker hosts

```yaml
item: docker-container
branch: main
cf: { spec: CF-SPEC-1, tasks: [CF-1, CF-2, CF-3, CF-4, CF-5, CF-6, CF-7, CF-8, CF-9, CF-10, CF-11] }
phase: "—"
stage: S5-ship
status: done
blocked_on: null
last: { agent: gemini-4-neon-high, at: 2026-12-11T13:24:00Z, ledger: L-4 }
next_action: "None."
```

## Plan overview

### Problem
Frontier was built for local macOS execution (`launchd` + `.venv`), with no container packaging, no `/healthz` endpoint, no SQLite `busy_timeout` for concurrent web + daily pipeline runs, no sibling `seeds.local.yaml`/`taxonomy.local.yaml` resolution when `RADAR_CONFIG_LOCAL` is mounted outside `/app`, and no automatic Obsidian vault scaffold seeding when `paths.vault` points to a fresh persistent volume.

### Outcome (Working Backwards)
> *Frontier runs continuously on a headless Linux Docker host in a hardened, non-root, read-only container.* The web app listens on the configured bind address backed by systemd, a daily systemd timer runs the full pipeline against the configured LLM endpoint, and all persistent data and the Obsidian vault live cleanly on mounted persistent storage without leaking any personal host/stack config into the public `Frontier` repository.

### Goal / non-goals
- **Goals:**
  - Repo (public, generic): `Dockerfile`, `.dockerignore`, `GET /healthz`, SQLite `busy_timeout=30000`, `RADAR_CONFIG_LOCAL` sibling `seeds.local.yaml`/`taxonomy.local.yaml` lookup, fresh vault scaffold seeding (`Home.md`, `Dashboards/`, `Templates/`, `.obsidian/`), unit tests, and Docker docs in `README.md`.
  - Host (private, outside repo): hardened Docker Compose stack (non-root, read-only rootfs, `cap_drop: [ALL]`, `no-new-privileges`), external persistent storage for fresh DB + vault, systemd boot service + daily 06:30 timer, local LLM configured via `local.yaml`.
  - Live verification: `radar llm-test` (judge + ask), healthy `/healthz`, and a live `radar run` populating persistent storage.
- **Non-goals:** Enabling X API keys (off for now), migrating old local SQLite/vault data (fresh start on server), or exposing any public/LAN port outside the private tailnet.

### Appetite
Standard-level change (container runtime + host deployment + systemd boot/timer services). Classified by Compass Forge as fallback `lite`; elevated to **Standard** because it introduces container packaging, concurrent SQLite access, and a long-lived host service.

### Phased breakdown & acceptance criteria
- **Phase 1 — Container packaging & runtime hardening (repo):**
  - `AC1`: `GET /healthz` returns HTTP 200 `{"status": "ok"}`. Verify: `.venv/bin/python -m unittest tests.test_container -v`.
  - `AC2`: `Store` configures WAL + `busy_timeout >= 30000`. Verify: `.venv/bin/python -m unittest tests.test_container -v`.
  - `AC3`: When `RADAR_CONFIG_LOCAL` points to a mounted `local.yaml`, sibling `seeds.local.yaml` and `taxonomy.local.yaml` load cleanly without touching `/app`. Verify: `.venv/bin/python -m unittest tests.test_container -v`.
  - `AC4`: Fresh `paths.vault` directory receives missing scaffold files (`Home.md`, `Dashboards/`, `Templates/`, `.obsidian/`) without overwriting existing files. Verify: `.venv/bin/python -m unittest tests.test_container -v`.
  - `AC5`: `.dockerignore` excludes `.env`, `config/local.yaml`, `data/`, `.git`, `.venv`, and generated vault items; no personal hosts/IPs/secrets in repo. Verify: `.venv/bin/python -m unittest discover -s tests -v`.
- **Phase 2 — Linux Docker host deployment, systemd units & live verification:**
  - `AC6`: Image builds cleanly on host; `docker compose config` validates non-root `1000:1000`, `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, healthcheck.
  - `AC7`: Systemd stack service and daily timer are enabled and active; container is `healthy` and reachable on the configured private address.
  - `AC8`: `radar llm-test --role judge` and `--role ask` succeed against the configured local LLM endpoint.
  - `AC9`: A live pipeline run completes and populates persistent DB + Obsidian vault.

### Rollback
- Repo: `git revert` commit on `main`.
- Host: `sudo systemctl disable --now frontier.service frontier-daily.timer`, remove `/etc/systemd/system/frontier*`, `docker compose down`.

## Decision log

DEC-1 | 2026-12-11 | S0-frame | owner
Context: Containerizing Frontier for continuous operation on the owner's headless Linux Docker host.
Decision: Approved Build Stream + Compass Forge; bind web UI to the private tailnet address on port 7777; use the configured local OpenAI-compatible LLM endpoint; store fresh persistent data+vault on dedicated storage volume; keep X disabled for now; schedule daily pipeline via systemd timer (06:30).
Why: Follows the host's hardened stack conventions, keeps personal host config out of the public repo, and exposes the UI over the private tailnet without LAN/public exposure.

DEC-2 | 2026-12-11 | S1-plan | gemini-4-neon-high
Context: `compass-forge classify` returned `basis: fallback` (`local_fix` / `lite`) because the recipe has no keywords for Docker/systemd deployment.
Decision: Elevate process level to Standard (full spine, pre/post graph checks, unit tests, independent S3 review).
Why: Per `compass-forge/SKILL.md` §4, fallback classification is unclassified; container runtime changes, SQLite concurrency, and host systemd deployment warrant Standard rigor.

DEC-3 | 2026-12-11 | S2-execute | gemini-4-neon-high
Context: `Frontier` is a public GitHub repository; `AGENTS.md` forbids committing personal hostnames, IPs, paths, or model choices.
Decision: Keep the committed lifecycle file (`2026-12-11-docker-container.md`) and tests strictly generic (no hostnames or private IPs); store host-specific stack configuration and README strictly on the target host outside git.
Why: Preserves public-repository hygiene while maintaining full Build Stream traceability.

## Ledger

### L-1 | 2026-12-11T12:37:00Z | S0-frame→S1-plan | gemini-4-neon-high | planner | Phase 1
Did: Gated Compass Forge binary (`0.2.0`, Rust), refreshed repo index (39 files, 0 blocking), ran pre-edit impact/test-impact/why on `radar/{config,store,vault,server/app}.py`, created `CF-SPEC-1`, generated constitution, clarified, planned, generated tasks `CF-1..CF-11`, calibrated unit test command (37/37 pass), recorded baseline `gate before --task CF-2`.
Result: Ready for Phase 1 implementation.
Verified: `compass-forge calibrate verify-command --command ".venv/bin/python -m unittest discover -s tests -v"` → returncode 0 (37 tests OK).
Next: Implement Phase 1 container packaging, runtime hardening, tests, and Docker README section.

### L-2 | 2026-12-11T12:40:00Z | S2-execute | gemini-4-neon-high | executor | Phase 1
Did: Added `Dockerfile`, `.dockerignore`, `GET /healthz` in `radar/server/app.py`, SQLite `timeout=30.0` + `PRAGMA busy_timeout=30000` in `radar/store.py`, `RADAR_CONFIG_LOCAL` sibling `seeds.local.yaml`/`taxonomy.local.yaml` resolution in `radar/config.py`, non-overwriting Obsidian vault scaffold seeding in `radar/vault.py`, Docker usage docs in `README.md`, and 5 new tests in `tests/test_container.py`. Kept all committed files free of personal hostnames/IPs (DEC-3).
Result: 42/42 unit tests pass; CF index refreshed (0 blocking/unindexed); `gate after --task CF-2` shows 0 new failures, 0 new warnings, 0 cycles, 0 security findings.
Verified: `.venv/bin/python -m unittest discover -s tests -v` → Ran 42 tests OK; `compass-forge gate after --task CF-2 --summary` → `new_issue_count: 0`.
Next: Commit and push Phase 1 to `origin/main`, then execute Phase 2 deployment on the target Linux Docker host.

### L-3 | 2026-12-11T13:04:00Z | S3-review→S4-remediate | gemini-4-neon-high | remediator | Phase 1
Did: Received independent S3 review (9 findings `F-1`..`F-9`, 4 plan items `PQ-1`..`PQ-4`) and remediated all 9 findings:
- `F-1`: Changed `Dockerfile` default `CMD` to `["serve", "--host", "0.0.0.0"]` for Docker bridge port publishing and documented host-network override in `README.md`.
- `F-2`: Made `radar/config.py` resolve `root()` dynamically (refreshing `ROOT` on `reload()`), removed module-top-level `radar` imports in `tests/test_container.py`, used `REPO_ROOT`, and deleted the leaked `vault/Items/2026-10/Vault roundtrip paper.md`.
- `F-3`: Added `Store.close()` / context manager in `radar/store.py` and switched `GET /healthz` in `radar/server/app.py` to a short-timeout read-only `sqlite3.connect` closed in `finally` when the DB exists (zero DDL/WAL lock contention per probe).
- `F-4` & `F-7`: Tightened `.dockerignore` (`**/.DS_Store`, `**/*.pyc`, `*.local.yaml`, `recipes/`, `.claude/`, `vault/.obsidian/*` with 4-file allowlist), restricted `Dockerfile` and `radar/vault.py` to the 4 static `.obsidian/*.json` files, and guarded against dangling symlinks (`not dst.is_symlink()`).
- `F-5`: Changed `_local_sibling()` in `radar/config.py` to always resolve beside `RADAR_CONFIG_LOCAL` when set (never leaking host `ROOT/config/*.local.yaml`).
- `F-6`: Generalized `DEC-1` in this lifecycle file to remove the personal model name.
- `F-8` & `F-9`: Expanded `tests/test_container.py` (negative isolation, symlink guard, `.obsidian` allowlist, `.dockerignore` completeness, `Store.close()`) and tightened `Dockerfile` (`groupadd -g 1000`, dropped unused `COPY pyproject.toml`).
Result: All 9 findings `F-1`..`F-9` flipped `open -> fixed`. Both test discovery orders pass cleanly with zero vault leak; `gate after --task CF-2` reports 0 new issues/failures/warnings/cycles/security findings.
Verified: `.venv/bin/python -m unittest discover -s tests -v` (42 tests OK, isolation clean); `.venv/bin/python -m unittest tests.test_core tests.test_container -v` (16 tests OK, isolation clean); `compass-forge gate after --task CF-2 --summary` (`new_issue_count: 0`).
Next: Re-verify with independent S3 reviewer, push remediation commit, rebuild & restart container on host once live pipeline pass finishes, and close CF tasks/spec at S5.

### L-4 | 2026-12-11T13:24:00Z | S3-re-review→S5-ship | gemini-4-neon-high | executor | Phase 2
Did: Independent S3 re-review passed (`Verdict: pass`, all 9 findings verified closed across all 3 test discovery orders with 0 `ResourceWarning`s); applied optional URI micro-nit in `radar/server/app.py` (`as_uri()`), pushed commit `15e5e01`, rebuilt and rolled the hardened non-root read-only container stack on the owner's Linux Docker host with systemd boot service + daily 06:30 timer, verified `radar llm-test` (`judge` 30.4s strict JSON + `ask` 10.6s streaming), completed a live end-to-end pipeline run (274 items scored, 40 judged, 69 new entities, Obsidian scaffold + daily brief generated on persistent storage), and verified live web endpoints over the private tailnet.
Result: All acceptance criteria AC1–AC9 met; CF tasks `CF-1..CF-11` closed with command evidence and `CF-SPEC-1` accepted.
Verified: `.venv/bin/python -m unittest discover -s tests -v` (42/42 OK); live `llm-test` judge & ask OK; live `radar run --sweeps hf_papers,hn --budget 3` exit 0 (274 items, 40 judged); `/healthz`, `/api/stats`, `/api/feed`, `/api/brief` HTTP 200; `compass-forge gate after` 0 new drift.
Next: stage exit: S5-ship complete.

## Summary (whole plan)

- **Outcome vs S0 goal:** Frontier now ships with clean, generic Docker packaging (`Dockerfile`, `.dockerignore`, `README.md`), safe concurrent SQLite access (`busy_timeout=30000`, `Store.close()`), lightweight read-only `GET /healthz`, isolated `RADAR_CONFIG_LOCAL` sibling config loading, and safe Obsidian vault scaffold seeding. On the owner's Linux Docker host, Frontier is running continuously as a hardened non-root read-only container owned by systemd with a daily 06:30 timer, fresh persistent storage, local LLM judging/chat, and X disabled.
- **Findings disposition:** 9/9 S3 findings (`F-1`..`F-9`, 2 Blockers, 3 Majors, 3 Minors, 1 Nit) fixed and verified closed by independent re-review.
- **Residual risk:** Cold-loading the large local LLM on the host after idle periods can exceed the proxy's default swap timeout on the very first request; once loaded in memory/page cache, subsequent calls complete in 10–30s. Host systemd timer runs at `06:30` host time (UTC).

## Phase 1 Review & Findings Register (S3/S4)

| ID | Sev | Dim | Where | Finding | CF task | Status |
|----|-----|-----|-------|---------|---------|--------|
| F-1 | Blocker | Correctness/Docs | `Dockerfile:28`, `README.md:47-57` | Container defaulted to `127.0.0.1`, unreachable over Docker bridge `-p` | CF-2 | fixed (L-3) |
| F-2 | Blocker | Tests/Isolation | `tests/test_container.py`, `radar/config.py:9` | Import-order leak broke `test_core.py` `RADAR_ROOT` isolation and wrote to real vault | CF-2 | fixed (L-3) |
| F-3 | Major | Bugs/SQLite | `radar/server/app.py:49-52`, `radar/store.py` | `/healthz` leaked unclosed connections and ran WAL + full DDL on every probe | CF-2 | fixed (L-3) |
| F-4 | Major | Security/Hygiene | `.dockerignore`, `Dockerfile`, `radar/vault.py` | Personal `.obsidian/*` and nested `.DS_Store` not excluded from image/scaffold | CF-2 | fixed (L-3) |
| F-5 | Major | Bugs/Config | `radar/config.py:45-51` | Missing sibling `*.local.yaml` silently fell back to host `ROOT/config/*.local.yaml` | CF-2 | fixed (L-3) |
| F-6 | Minor | Public Hygiene | `docs/build-stream/2026-12-11-docker-container.md:54` | `DEC-1` named a personal model choice in a public repo doc | CF-2 | fixed (L-3) |
| F-7 | Minor | Bugs/Edge Cases | `radar/vault.py:57,64` | Scaffold copy did not guard against dangling symlinks | CF-2 | fixed (L-3) |
| F-8 | Minor | Tests | `tests/test_container.py` | Missing negative isolation, symlink, allowlist, and `.dockerignore` assertions | CF-3 | fixed (L-3) |
| F-9 | Nit | Dockerfile | `Dockerfile:13,21-28` | Unused `COPY pyproject.toml` and implicit GID 1000 | CF-2 | fixed (L-3) |
