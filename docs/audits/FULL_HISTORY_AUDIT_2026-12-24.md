# MarketMind AI — full-ref historical reconciliation checkpoint

Date: 2026-12-24. Base: `7bbb6f363a90980b1e7ff3eadbcb604c6d6a4aeb` (draft PR #7).
Main snapshot: `789684000cfafc824b8a581f269f88f18ee8b6fc`.

## Coverage and limits

This checkpoint is **not** a declaration that every line has received human-equivalent semantic review. The full non-shallow clone included 11 remote branches and all seven open PR heads plus their seven GitHub-generated merge refs. Two named branches share one tip. The original branches and PR heads contain 162 distinct commits; adding provisional merge refs produces 169. Main has 54 ancestors including its tip, release has 77. Three roots indicate imported/snapshot histories; ancestor membership alone cannot prove preservation. No inaccessible/deleted refs, local-only worktrees, or unreachable objects are claimed.

The machine-readable [inventory](git_history_inventory_2026-12-24.json) records full frozen ref SHAs, all 169 commits, each of 178 parent comparisons (including root against empty tree), file paths, patch SHA-256, hunk and line counts. It scanned 10,458 hunks, 283,503 added / 22,165 removed lines with zero context, including repeated imported snapshots and merge-parent differences. All 178 text line totals were independently compared against Git zero-context numstat with zero discrepancies. Twelve binary diff sections are identified, not semantically inspected. The lexical same-file stripped nonblank line membership counts are triage signals, not proof of feature equivalence. Paths may have moved; duplicate trivial lines are expected. No historical diff contents or author emails are copied into the inventory.

Reproduce (from the same snapshot, not an evolving remote) with:
```sh
git fetch origin '+refs/pull/*/head:refs/audit/pr/*' '+refs/pull/*/merge:refs/audit/merge/*'
python tools/git_history_inventory.py --baseline 7bbb6f363a90980b1e7ff3eadbcb604c6d6a4aeb --output inventory.json
```

Branches/PRs, technical disposition:

| Ref / PR | Disposition |
| --- | --- |
| main (54 commits) | Ancestor of current release. Prior local release fixes retained; semantic review still required for all old architecture/refactoring changes. |
| release/local-stabilization / #7 (77 commits) | Chosen baseline; previous complete CI confirmed 11/11 jobs on 7bbb6f3 (run 51312317881), including clean native release builds and smoke matrix. New candidate must be independently verified. |
| audit/recent-commits-2026-10-30 / #1 | Updater exception/history regression already fixed; recovered WB smoke script from 4d40c0f with bounded current basket helpers and regression tests. |
| fix/web-health-cors, fix/safe-hardening-2026-11-19 / #2 | Restored health/readiness, approval restart coverage, URL redaction, batch cap/progress and Ozon cooldown messaging. Retained stronger loopback policy rather than restoring CORS. Remaining divergent enhancements are listed below. |
| test/universal-parser-regressions / #3 | Prior release a0bd5f2 restored localized price + JSON-LD parser with stronger public HTTP. Base regression tests exist; branch-specific fallback comparison remains to be completed. Shares much #2 history. |
| fix/import-image-fetch-ssrf / #4 | Current release uses validated public DNS/IP sockets and redirect checks; do not replace stronger boundary with older hostname-only guard. |
| audit/2026-11-20-readonly-review / #5 | Release already contains upload limits, sanitized upload errors and marketplace-domain validation. Old implementation not merged. |
| improvement/strict-product-source-url-validation / #6 | Release has strict product URL validation and pinned public HTTP; do not replace with older redirect/DNS preflight checks. |
| codespaces-setup | Separate imported P3-L2 history, including 35 commits absent by ancestry. Its feature set largely appears in the later snapshot cfe0daa; branch tip to baseline AST symbol triage flagged renamed/extracted project, approval, ZIP checks. Semantic historical reconciliation remains pending. |
| chore/codex-agent-team | Six developer-only commits, not a local-runtime dependency. Do not merge agent configuration into product release. |

## Implemented in this checkpoint

- P0: recover credential redaction from 3c2283e. Runtime status no longer emits username, password, or arbitrary query parameters for non-local database connection strings. Invalid URL is not echoed. Tests with synthetic secrets only.
- P0: restore health and readiness from a61ce40 inside existing LocalWebBoundary; liveness does not depend on DB, readiness uses SELECT 1 and sanitized 503. No CORS origins reopened.
- P0: release batch lock if initial Telegram reply raises; previous code acquired lock before the protected try/finally.
- P1: restore capped batch processing from da48c1f (30 sources, progress per five, summary status counts, max three Yandex searches); preserve the broader unrelated MAX_NATURAL_TASKS=300. Announce budget to operator. Restore fallback search status and HTML escaping from 488278d.
- P1: restore WB smoke CLI from 4d40c0f and fccd9db. Shared basket/path/price functions, positive ID, at most five probes by default, no redirected destinations, invalid JSON/empty payload skipped, exit code 1 on failure. Use `python -m scripts.wb_smoke <nm_id>` from project root. Synthetic tests only.
- P1: restore persisted pending approval after application recreation test from 2859a57; ensure handle closed on failure.

A static AST-name comparison also flagged additional divergent symbols. A name missing from current modules is only a candidate, not proof of loss; old code is not blindly reintroduced (especially automated external requests, system proxy changes, or approval behavior).

## Remaining tasks / release gates

1. P0: semantic review of every historical hunk against current behavior, especially unrelated roots (`codespaces-setup`, cfe0daa), merge conflict resolutions and legacy database migration/project/approval/ZIP handling. Record per-commit disposition rather than labelling the whole history reviewed.
2. P0: compare 488278d / 3c2283e provider proxy routing and lifetime, safe HTML output, unsupported claims in generated cards, and system-proxy recovery. Keep current provider API contracts, avoid global caches crossing async loops and do not revive host proxy mutations without operator approval.
3. P1: evaluate Ozon review signals (1b0d8d2), alternative product identity/matching, detailed competitor reference XLSX export, timeouts for card generation, debug dump rotation, provisional URL workflow, and remaining historical tests from the shared #2/#3 branch (marketplace router, alternative matching, Yandex). Require explicit product identity, no fabricated observations, no auto-publication, synthetic tests first. Old Ozon identity code includes permissive substring hostname validation; cannot copy verbatim. Older competitor enrichment walks unrelated payload nodes; adapt rather than trusting arbitrary ratings.
4. P0: full local suite and cross-platform CI for the new candidate, clean extracted package install/start/restart and backup smoke; old run 51312317881 is not evidence for new source.
5. P0: owner acceptance with a disposable copy of real data before upgrading. Live marketplace, AI and Telegram integrations opt-in and use dedicated test credentials only (not executed here). No auto-merge, no tag, no publish. Prior license and metadata unchanged, source-available restrictions retained.

## Verification at checkpoint creation

- Focused Web, local boundary, WB smoke, bot, batch, marketplace utility and approval regression suite: 127 passed on Linux Python 3.12.
- Additional focused runtime redaction and Web health suite: 11 passed on Linux Python 3.12.
- Ruff lint/format clean; Skillpack validator 48 skills/0 warnings; compileall and pip check successful.
- Full suite initiated before final small runtime redaction patch; its result must not be represented as an exact test of the final tree. Trigger fresh CI on the final commit.
- Local test venv used system-site packages plus project requirements; clean archive install is a separate gate.
- Binary history and the remaining semantic history review are not certified complete. This is a release **candidate**, not a stable tag.

### Subsequent verification and correction

Initial checkpoint full suite: 1042 passed, 40 dependency deprecation warnings, 302.76 s. This run began before the runtime redaction change; do not treat it as the final-tree result. The initial remote ZIP (08d10cba) also passed clean Linux Python 3.12 installation, `pip check`, two native startups, project persistence, explicit runtime precedence, backup checksum/SQLite integrity, and graceful Linux shutdown.

Review of restore/lifespan interactions identified a flaw in the initial health change: after restore replaced app.state.db, the lifespan must dispose the *replacement* engine, not the original. A follow-up patch restores that behavior and adds a regression with mock engines. The resulting focused runtime/health suite passed 12 tests. New candidate needs the final matrix and repeat package verification.

Additional confirmed regression: legacy `ai_is_available`/`ask_ai` and the configured provider factory did not uniformly honor the existing `AI_ENABLED` flag. Restored explicit opt-in in both paths: disabled legacy requests return the existing unavailable-message contract; the configured provider returns an unavailable, no-network implementation (even if called directly). Explicitly injected low-level providers remain available for developer/test use. Existing installations intending cloud/local provider use must set AI_ENABLED=1; .env.example and README document this migration requirement. The example Telegram admin comment now matches the existing deny-on-empty policy.

### Further recovered search behavior

The historical branch's independent Yandex search tests revealed a confirmed missing feature: current search had parsed the search page as one product with the search URL itself. Restored multi-product JSON-LD extraction, deduplication, result limits and explicit stock metadata using the current shared strict marketplace hostname validator, product-path checks, bounded response bytes and disabled redirects. No search page, lookalike domain or credential-bearing URL can be emitted as a product URL. Restored historical test scenarios and added adversarial URL plus mocked search transport coverage. Focused parser suite: 55 passed; five search-specific tests passed, including the new transport test. No live requests.

After the AI opt-in fix, 68 AI unit tests and 161 combined focused AI/card/project/content tests passed; the intermediate 1c7374e9 source ZIP also passed clean Linux native smoke. The final-tree CI and package gate must be tracked against the new head, not earlier candidates. Remaining alternative-product matching, review enrichment, broader historical semantics and opt-in live validation are not certified.

### Full-suite fixture reconciliation

The in-progress full run on the AI opt-in checkpoint revealed three failures in existing Gemini HTTP error-chain tests: synthetic provider calls were correctly disabled by default, so the tests never exercised their intended mocked 429/timeout responses. Recovered the original test intent by setting AI_ENABLED=1 only inside those three mocked scopes, preserving the assertions on error values, job state, and absence of approvals or secrets. Combined Gemini error chain and AI provider regression rerun: 72 passed. Final CI is required again on the committed fixture correction.

## Phase 2 — hunk-level evidence and additional recovered functionality

The next immutable snapshot includes PR #8, 12 remote branch refs, 8 PR heads (167 unique reachable commits), and 8 synthetic PR merge refs (175 total reachable commits, 185 parent comparisons). Added compact hunk-level evidence in `git_history_hunks_phase2_2026-12-24.json` and summary in `git_history_inventory_phase2_2026-12-24.json`. Every hunk row retains ranges and the number of nonblank historical additions/removals present lexically in the implementation tree. The baseline tree is `09a22de402867ca69b814804cf08b5d7adc14bf5` (the functional checkpoint before these audit-only files). This is reproducible machine evidence, NOT semantic certification or an assertion that all deleted lines should come back. Git binary payloads are not interpreted.

Implemented, with synthetic fixtures only:

- `1b0d8d2`: recover Ozon product review/rating/count signals from allowlisted product review widgets rather than arbitrary nested recommendation/seller nodes. Competitor refresh enriches at most two product URLs, times out after 15 seconds per product, respects API block and retains original fields when unsuccessful. Ozon product API calls never follow redirects; direct parser rejects untrusted host.
- `88c4954`: aggregate router already preserved unknown stock; direct `OzonParser.search` did not. Corrected the direct path.
- `488278d`: restore distinct reference data in single and batch card XLSX/JSON drafts, but never include competitor photos in the import payload. No automatic hyperlinks to arbitrary sources; keep references as text. Apply existing spreadsheet formula escaping to all legacy card XLSX rows, and HTML escaping to card and batch previews. Stop inventing old prices; only explicit former prices are accepted. Existing manual-approval workflow unchanged.
- `3c2283e`: restore explicit opt-in desktop proxy mode, private per-user recovery marker, nonblocking interprocess lock and verified failure paths; never mutate system proxy by default. Previous historical implementation used shared temporary filenames and async thread cancellation could leak the lock; not copied verbatim. Existing opted-in operators can set `MARKETMIND_BYPASS_SYSTEM_PROXY=1`. Recovery is attempted only when opted in again; if a marker remains, user should check their desktop proxy before normal use. POSIX GNOME only; all tests mock the system setting.
- `488278d` provisional Ozon URL / alternative matching: historical implementation would store unverified names and potentially overwrite existing DB rows, and its matching heuristic hardcoded one brand, ingredient, form and pack size. Do not copy it verbatim. Existing manual URL-derived card draft with explicit recovery note remains usable; a generic identity/provenance model and confirmation flow are still pending. No cross-marketplace result is accepted as exact Ozon product identity.
- `3c2283e` AI client caching/proxy routing: do not copy global clients crossing event loops; separate provider lifecycle/explicit proxy compatibility remains to be assessed with mocked endpoints. No authenticated external requests made.

Verification before full suite: 58 parser/competitor tests, 8 desktop proxy fixture tests, 110 card/Telegram tests; Ruff check and formatting passed. Complete suite/CI results are recorded in draft PR #8, rather than backdating results in this checkpoint. Outstanding semantic review of unrelated root history (L1/L2/local data migrations), old generated claims and remaining divergent provider/worker paths is not certified, even with full hunk inventory. Real integration credentials and operator acceptance remain owner-controlled gates; no merge or tag.
