## Agent Workflow

```mermaid
flowchart TD
    A[User Input] --> B[Intent Detection]
    B --> C[Task Planner]
    C --> D[Skill Registry]
    D --> E[Execution]
    E --> F[Marketplace Action]
    F --> G[Telemetry]
    G --> H{Success?}

    H -->|Yes| I[Save Result]
    H -->|No| J[Recovery Strategy]

    J --> C
```
# MarketMind AI

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![AI Agent](https://img.shields.io/badge/AI%20Agent-skill--based-purple)
![Marketplace Automation](https://img.shields.io/badge/Marketplace-Automation-green)

**MarketMind AI** is a Python automation core for marketplace operations: product monitoring, Ozon/Wildberries/Yandex Market parsing, Ozon card generation, table enrichment, task planning, skill-based workflows and telemetry-backed recovery for unstable scraping environments.

It should be presented as an AI-powered marketplace operations engine, not as a simple Telegram bot or a single-purpose parser.

```text
input -> intent -> planner -> skill registry -> execution -> telemetry -> recovery
```

## Core Capabilities

### Marketplace Intelligence

- Ozon parsing/search with Playwright and HTML/API extraction.
- Wildberries parsing through API/basket candidates and cloud fallback.
- Yandex Market parsing through HTML/JSON-LD extraction.
- FunPay offer parsing for gaming/digital goods.
- Product monitoring, price history, alerts and exports.
- Scrape attempt telemetry, block memory and adaptive cooldown logic.

### Ozon Card Generation

- Ozon card drafts from free-form text or URLs.
- Competitor context for SEO and price orientation.
- Optional AI enhancement through the configured AI provider.
- YAML profiles for tone, required attributes and content restrictions.
- JSON/XLSX export for single and batch card workflows.

### Agent-Oriented Workflow

- Natural-language intent routing.
- `StructuredTask` normalization.
- `TaskPlan` generation through a skill registry.
- Skill manifests, dependency graph and execution state model.
- Agent loop: classify, choose strategy, execute, evaluate confidence, fallback and save experience.

### Operations Layer

- Telegram command interface and natural-language routing (35 commands).
- CLI modes for updates, diagnostics, metrics, blocks and enrichment.
- Async SQLAlchemy storage.
- CSV, XLSX, JSON and HTML exports.
- Focused regression tests for parsers, planner, agent loop, cards, exports and Telegram helpers.

## Current State

| Layer | Status | Notes |
|---|---|---|
| Telegram bot, CLI, database, exports | Works | Operational entrypoints and tests exist |
| Ozon/WB/Yandex parsing | Works/usable | Real marketplace scraping depends on network and anti-bot conditions |
| Ozon card generation | Works/usable | Strongest commercial use case |
| Task intent and planner | Prototype/usable | Tested, but still needs product polish |
| Skill manifest graph and execution FSM | Prototype | Strong architecture foundation, not SaaS-ready by itself |
| Recovery/self-healing playbooks | Usable process | Engineering workflow, not magic auto-repair |
| Local Web UI and client workflows | Available / release candidate | FastAPI + Jinja2 + HTMX, projects, imports, approval, exports, backups |
| Hosted multi-user SaaS | Planned | Needs authentication, billing, isolation and deployment |

## Repository Structure

```text
MarketMind-AI-Core-main/
  app/
    core/                    # enums, errors, base models
    adapters/                # Ozon, WB API adapters
    parsers/                 # Ozon, Wildberries, Yandex Market, FunPay
    universal_parsing_core/  # Generic page classification/extraction
    main.py                  # CLI entrypoint
    bot.py                   # Telegram commands (35 commands)
    task_intents.py          # StructuredTask normalization
    task_planner.py          # TaskPlan and skill registry planning
    agent_loop.py            # Agent classify/strategy/execute/recover loop
    skill_manifest.py        # Skill graph and manifest support
    skill_telemetry.py       # JSONL runtime telemetry
    execution_state.py       # Execution lifecycle states
    database.py              # Async SQLAlchemy models and telemetry
    worker.py                # Background add/update orchestration
    updater.py               # Marketplace update pipeline and retries
    card_filler.py           # Ozon card draft, AI enhancement and exports
    card_profiles.py         # YAML profile loading
    exporter.py              # CSV/XLSX exports
    reporter.py              # HTML report generation
    ai_client.py             # AI provider abstraction
    agent.py                 # AI agent (portfolio analysis, alerts)
    ai_analyzer.py           # Stats, forecast, anomalies
    resilience.py            # Rate limit + circuit breaker
    brd_enricher.py          # BRD XLSX enrichment
    batch_enricher.py        # Batch enrichment
    generic_scraper.py       # Universal scraper
    wb_deals.py              # WB deals and hot offers
    telegram_runtime.py      # Telegram polling lifecycle
    telegram_messages.py     # Message formatting
    telegram_exports.py      # File delivery
    telegram_ai_reports.py   # AI reports
    telegram_card_tasks.py   # Card task builders
    telegram_card_research.py # Competitor research
    telegram_diagnostics.py  # Network/proxy diagnostics
  docs/
    ARCHITECTURE_OVERVIEW.md
    BOT_WORKFLOWS.md
    CODING_STANDARDS.md
    DEMO_SCENARIOS.md
    PROJECT_MAP.md
    ...
  project_skills/
    SKILLPACK.md
    SESSION_UPDATE_PROTOCOL.md
    skills_index.json
    skills_database.md
    skill_manifests/
  profiles/
  tests/
```

## Architecture

MarketMind AI is packaged around an architecture-first story: user input becomes structured intent, the planner selects skills, execution produces marketplace/card/export results, and telemetry feeds recovery decisions.

Full architecture map:

- [Architecture Overview](docs/ARCHITECTURE_OVERVIEW.md)

Mermaid diagrams:

- [Agent workflow](docs/diagrams/agent_workflow.mmd) - input, intent, planner, skills, execution and telemetry loop.
- [Skillpack lifecycle](docs/diagrams/skillpack_lifecycle.mmd) - how local skills are selected, applied, verified and updated.
- [Recovery loop](docs/diagrams/recovery_loop.mmd) - failure handling, fallback decisions and regression-first repair.
- [Marketplace layer](docs/diagrams/marketplace_layer.mmd) - router, marketplace parsers, normalization, exports and resilience.

Commercial packaging docs:

- [Demo Scenarios](docs/DEMO_SCENARIOS.md)
- [Buyer Pitch](docs/BUYER_PITCH.md)
- [Technical Due Diligence](docs/TECHNICAL_DUE_DILIGENCE.md)

## Quick Start

### 1. Install and start the local Web UI

Supported Python: 3.11 or 3.12. Run from the repository root.

Linux:

```bash
python3 scripts/install_local.py
bash start_marketmind.sh
```

Select the Web interface in the launcher (default `http://127.0.0.1:8000/projects`).
Alternatively run `bash start_marketmind.sh --web` directly.

Windows (PowerShell):

```powershell
py -3.12 scripts/install_local.py
.\start_marketmind.bat
```

Open `http://127.0.0.1:18080/projects`. The two launchers default to
different ports for compatibility; `MARKETMIND_WEB_PORT` overrides either.
No Telegram token or AI key is required for the local import/edit/export flow.
The UI uses committed local HTMX, Tailwind CSS and Chart.js assets; Node.js is
only needed by developers regenerating assets, not by operators.
For browser-dependent marketplace parsing, separately run
`python -m playwright install chromium` from the virtual environment.

The installer requires Internet access to download Python dependencies, creates
or reuses the supported project virtual environment, checks dependency
consistency, and does not create or overwrite `.env` or change the database.
For a source ZIP, extract into a new directory before installing. The CI
`local-release` matrix produces the source ZIP, SHA-256 and exact resolved
dependency list only after fresh installation and native launcher acceptance.
See [local release instructions](docs/LOCAL_RELEASE_READINESS.md).

### 2. Configure optional integrations

Copy `.env.example` to `.env` only if you need external integrations.
Telegram polling requires `BOT_TOKEN` and your explicit `ADMIN_IDS`.
Cloud AI providers are optional; AI suggestions require operator approval.
The configured AI paths are disabled by default. Set `AI_ENABLED=1` to opt in
only when you intend to enable your configured provider (including after an upgrade).
A key alone does not enable automatic AI requests.
For Claude, set `AI_PROVIDER=claude`, `ANTHROPIC_API_KEY` and optionally
`ANTHROPIC_MODEL`; both AI paths default to `claude-haiku-4-5-20251001`.
The other built-in defaults are `grok-4.7`, `gemini-3.5-flash-lite` and
`openai/gpt-oss-120b` (Groq), with `GROK_MODEL`, `GEMINI_MODEL` and
`GROQ_MODEL` overrides. Provider availability, prices and limits vary; verify
your account's access before making paid requests.

Runtime data is separate from the repository's code: by default the launchers
use `runtime/`; `MARKETMIND_HOME` selects a different root, with a nonempty
legacy `MARKETMIND_DATA_DIR` taking precedence. The launchers now use the same
runtime resolution as direct Python startup, including `.env` values. Before
upgrading, back up working data and check the actual existing database path:
older launcher versions could ignore settings in `.env`, so explicitly point
`MARKETMIND_DATA_DIR` (or `MARKETMIND_HOME`) and `DATABASE_URL` to your existing
installation if necessary. No data are automatically moved. The launchers create a SQLite backup before starting Web.
Use `start_l1_demo.sh` or `start_l1_demo.bat` for the separate synthetic demo.

Only bind to loopback; the local Web UI is not a multi-user authentication
system. Stop other MarketMind processes before restoring a database and keep
both the backup file and its SHA-256 manifest. The Web UI refuses restoration
while other Web operations are active. Old backups without a manifest are
accepted only after integrity and core-schema checks.

Optional MCP product source can be enabled for protected marketplaces when a
separate MCP server can fetch product snapshots:

```text
MARKETMIND_MCP_ENABLED=1
MARKETMIND_MCP_COMMAND_JSON=["node","/absolute/path/to/product-mcp-server.js"]
MARKETMIND_MCP_PRODUCT_TOOL=fetch_product
```

The MCP tool should accept `url`, `marketplace` and `task` arguments and return
`name`, `price`, `availability`, `imageUrl`/`image_url` and optional `brand`.
MarketMind treats MCP as an alternative source after Ozon API blocks, not as an
automatic publisher or approval bypass.

### 3. Other CLI entrypoints

```bash
# Telegram interface
python3 -m app.main --telegram

# Update tracked products
python3 -m app.main --update

# Recent scrape attempts
python3 -m app.main --metrics 20

# Anti-bot/block memory diagnostics
python3 -m app.main --blocks 20

# Enrich XLSX/CSV table
python3 -m app.main --enrich input.xlsx --out output.xlsx --limit 50
```

### 4. Rebuild local Web assets (developers only)

The Node dependency versions are pinned by `frontend/package-lock.json`.
From the repository root, run `npm ci --prefix frontend --ignore-scripts`
and `npm run build --prefix frontend`. Commit the regenerated vendor assets
and metadata together, not `node_modules/`. The third-party asset licenses
are in `app/web/static/vendor/`.

### 5. Test

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests/ -v
python -m ruff check .
python -m ruff format --check .
python project_skills/validate_skills.py
```

Local tests are designed to avoid real Telegram polling, live marketplace credentials and production tokens. Live marketplace smoke checks should be opt-in and run only against safe targets.

## Dependencies

The maintained direct dependency versions and ranges are in [requirements.txt](requirements.txt).
Development and CI requirements are in [requirements-dev.txt](requirements-dev.txt).
Install from these files rather than duplicating versions in documentation.


## Main Telegram Workflows

| Command | Purpose |
|---|---|
| `/add` | Add Ozon/WB/Yandex/FunPay URLs to monitoring |
| `/wb` | Add Wildberries product |
| `/update` | Update tracked prices |
| `/list` | List tracked products |
| `/status` | Database statistics |
| `/search` | Search products on Ozon |
| `/compare` | Compare prices across marketplaces |
| `/analyze` | AI portfolio analysis |
| `/deep_analyze` | Deep AI market analysis |
| `/deals` | Best deals (30-day price minimum) |
| `/wb_deals` | WB deals and hot offers |
| `/anomalies` | Price anomaly detection |
| `/forecast` | 7-day price forecast |
| `/alerts` | Active price alerts |
| `/reviews` | AI review analysis |
| `/ozon_card` | Generate one Ozon card |
| `/ozon_batch_cards` | Generate batch of Ozon cards |
| `/card_research` | Competitor research for card |
| `/make_card_last` | Card from last added product |
| `/profile` | Select card generation profile |
| `/export_csv` | Export to CSV |
| `/export_excel` | Export to Excel |
| `/report` | HTML report with charts |
| `/metrics` | Recent scrape attempts |
| `/blocks` | Anti-bot and block memory diagnostics |
| `/health` | Marketplace health status |
| `/net_diag` | Network/proxy diagnostics |
| `/skill_note` | Create skill proposal |
| `/skill_lesson` | Record session lesson |
| `/skill_pending` | Show pending proposals |
| `/skills_graph` | Agent skills Mermaid graph |
| `/subscribe` | Subscribe to price change notifications |
| `/unsubscribe` | Unsubscribe |

## What This Project Is Not

- Not just a WB/Ozon parser.
- Not just a Telegram bot.
- Not a finished SaaS product.
- Not a fully autonomous self-healing AI platform.
- Not a replacement for marketplace Seller API validation.

## Positioning

Use this:

> MarketMind AI is a working marketplace automation core with Ozon card generation, marketplace parsers, exports, telemetry and an agent-oriented skill/planner architecture.

Avoid this:

> A simple Telegram parser bot.

## Production Roadmap

- Further local Web/API workflow polish.
- Multi-user auth and roles.
- Postgres + migrations.
- Queue/scheduler for batch jobs.
- Dashboard for jobs, attempts, blocks and exports.
- Seller API validation for Ozon cards.
- Safe live smoke checks and demo datasets.
- Deployment packaging and product documentation.

### Optional GNOME desktop proxy bypass

The application does not modify desktop proxy settings by default. On POSIX GNOME only, an operator who explicitly accepts a temporary desktop-wide change may set `MARKETMIND_BYPASS_SYSTEM_PROXY=1`. The app holds a per-user lock and records the previous mode under `~/.marketmind-system-proxy/` before disabling the proxy. A later opted-in invocation attempts recovery if a previous run was interrupted. Check your desktop proxy manually if recovery reports a failure. Never enable this on a managed machine without permission.

Ozon competitor references in draft spreadsheets are research-only; their photos and prices are not verified facts about the draft product. Former prices are left blank unless explicitly supplied.
