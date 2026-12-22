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
