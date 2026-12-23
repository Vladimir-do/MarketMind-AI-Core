# Local release readiness

Target: a single-operator Windows/Linux installation, Python 3.11–3.12,
with local FastAPI/Jinja2/HTMX, SQLite, and explicit operator approval.

## Release gates

- Install into a clean virtual environment on both OSes. Run `pip check`.
- Audit the freshly resolved Python and frontend requirements against public
  advisories (CI dependency-audit). No unresolved known vulnerabilities;
  a clean scan does not prove security. Repeat before tagging.
- Start the work launcher with a synthetic runtime before using real data.
- Exercise project creation, CSV/XLSX preview and mapped import, card
  editing, AI suggestion approval (offline mock first), version rollback,
  CSV/XLSX/JSON exports, HTML/CSV/JSON reports, and project archive.
- Verify the local HTMX, generated Tailwind CSS and Chart.js assets and
  their SHA-256 metadata; no CDN runtime JavaScript should be required.
- Confirm the local Web listeners and Host/Origin rules. Do not bind
  directly to the LAN.
- Stop all other MarketMind processes before restore. Verify a new
  database backup and its manifest, and test restore and protective backup
  with synthetic data. Reject foreign, corrupt, modified and active-WAL
  databases. Legacy copies without manifests have reduced verification.
- Run the full pytest suite, Ruff lint and format, and Skillpack validator.
  The CI matrix covers Python 3.11 and 3.12 on Ubuntu and Windows; build is
  conditional on successful checks.
- Review existing overlapping PRs independently; do not merge them as a batch.
- Verify that LICENSE and metadata agree. Source-Available is the existing
  owner-confirmed license; no change to license terms.
- Real marketplace/AI calls and Telegram polling remain opt-in with
  operator-provided test credentials. Never commit tokens or runtime files.

A draft pull request is not a merge, release tag, or assertion that live
marketplace workflows are verified. No release without successful target
platform checks and operator acceptance.

## Final acceptance work breakdown

Evidence baseline: commit `22447d258a49f2ee708daf519381a1442545512e`, CI run [51118603825](https://github.com/Vladimir-do/MarketMind-AI-Core/actions/runs/51118603825): all seven jobs succeeded, including the four OS/Python test combinations and Docker build. This is not evidence of a running container or operator acceptance.

- [ ] P0: Review all historical diffs and current implementations, including overlapping PRs; record reviewed SHAs and unresolved findings. Do not equate commit messages with code review.
- [ ] P0: Run clean-install launcher smoke tests on Windows and Linux with isolated synthetic runtime, verify startup, shutdown, restart and persistence.
- [ ] P0: Verify backup/restore and migration from a representative previous schema, including failed restore recovery and exclusive process ownership.
- [ ] P0: Exercise full local workflow: import, edit, competitor analysis with fixtures, content generation with mock provider, approval, rollback, export and archive.
- [x] P1: Add a container runtime smoke test (build alone is insufficient); CI now starts Web with network isolation and checks GET /projects. Re-run it for the final release candidate.
- [ ] P1: Review dependency reproducibility, package contents, licenses and fresh advisory results before tagging.
- [ ] P1: Run opt-in marketplace, AI and Telegram acceptance with operator-controlled test credentials; no automatic publishing or production data mutations.
- [ ] P0: Record final evidence and obtain operator acceptance before merge or release tag.

## Stabilization evidence — 2026-12-23

Release branch: `release/local-stabilization`, draft PR [#7](https://github.com/Vladimir-do/MarketMind-AI-Core/pull/7).

- `b7a7c23`: native Claude Messages API contract, supported default model, HTTP error diagnostics and regression tests.
- `8e74a3e`: runtime path consistency, backup failure gate, scheduled-run exit status. CI [51299929256](https://github.com/Vladimir-do/MarketMind-AI-Core/actions/runs/51299929256) succeeded; local Linux/Python 3.12 full suite: 986 passed (27 dependency deprecation warnings), `pip check` clean.
- `a0bd5f2`: localized prices, Schema.org Product/graph extraction and DNS-pinned bounded HTML download; focused tests: 49 passed.
- `506586c`: synchronized supported AI model defaults and empty model overrides; focused AI/config tests: 82 passed.
- `0005f6a`: imported targeted Yandex/Wildberries fixes, conservative availability and Telegram display; focused parser/Telegram tests: 142 passed.
- Latest local Linux checks: full Ruff lint and format; Skillpack validator: 48 skills, zero warnings. Synthetic local startup on loopback succeeded twice (GET /projects 200 and same project visible after restart), clean shutdown twice, SQLite source and startup backup passed `PRAGMA integrity_check`. Explicit legacy DATA_DIR won over HOME, including a path with spaces. A synthetic database migrated from `c2475736d3e0` to `f2a3b4c5d6e7` with the original product and price history retained. Confirmed offline restore reinstated the original price, preserved the modified value in the protective backup, and passed integrity checks. No live marketplace, AI or Telegram calls were made.
- CI for `0005f6a` [51302491088](https://github.com/Vladimir-do/MarketMind-AI-Core/actions/runs/51302491088) had passed lint, dependency audit and Linux/Python 3.12 (1030 tests, 40 warnings) at the time of this record; the other OS/Python combinations and conditional container smoke were still pending. The final local Linux/Python 3.12 rerun completed: **1030 passed, 40 warnings in 444.90 seconds**, including the synthetic full local workflow acceptance test. Ruff lint/format (479 files), pip check and Skillpack validation all passed. Warnings are BeautifulSoup/lxml strip_cdata deprecations, not failures. Update the CI evidence after the remaining jobs finish.

### Historical branch reconciliation

- PR #1: local updater exception no longer enters blocked price history; regression covered in the release branch.
- PR #2: recovered bounded Yandex transient retries and review metadata, Wildberries product payload/version and price handling, and conservative stock reporting. Ozon review enrichment, extended competitor matching and batch progress/budget enhancements remain separate enhancement candidates; do not merge the broad formatting/export-artifact changes wholesale.
- PR #3: recovered localized price and HTML/JSON-LD regressions in both generic parser paths.
- PRs #4 and #6: current release already has stronger public-IP/DNS-pinned image fetching and strict source URL validation. Generic HTML now shares the pinned connection primitives; private address, cross-origin credential and oversized-response regressions are covered.
- PR #5: release already verifies marketplace domains and bounds uploads, and avoids exposing internal import errors. Its older proposed overlapping implementation was not merged.

**Upgrade warning:** older launchers could override runtime paths from .env. Before running the revised launcher, verify the existing actual SQLite and workspace locations, back them up, and explicitly configure the desired paths. No automatic data relocation is performed. New generic remote HTML requests are direct public HTTP(S), standard ports, bounded responses only; use a supplied HTML fixture for private/local pages rather than making server-side requests to local services.

**Still required:** final commit CI green, native Windows launcher acceptance, operator confirmation of migration/restore on a representative non-production copy, workflow confirmation, and opt-in real integration checks. Do not tag or merge until these are verified.

Keep changes on the release branch and PR in draft. Treat these items as pending until evidence is recorded; do not infer completion from historical test totals.
