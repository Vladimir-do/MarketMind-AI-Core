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
- [ ] P1: Extend CI with a container runtime smoke test (build alone is insufficient); verify entrypoint and local-only networking assumptions without credentials.
- [ ] P1: Review dependency reproducibility, package contents, licenses and fresh advisory results before tagging.
- [ ] P1: Run opt-in marketplace, AI and Telegram acceptance with operator-controlled test credentials; no automatic publishing or production data mutations.
- [ ] P0: Record final evidence and obtain operator acceptance before merge or release tag.

Keep changes on the release branch and PR in draft. Treat these items as pending until evidence is recorded; do not infer completion from historical test totals.
