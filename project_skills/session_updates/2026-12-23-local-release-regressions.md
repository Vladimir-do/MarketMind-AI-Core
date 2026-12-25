# Local release regression patterns

Status: pending final cross-platform and operator acceptance evidence. The
verified reusable rules have been added to the existing skill cards/index;
this record preserves the evidence and remaining release gates.

Related skill IDs: `config-env-loader`, `ai-provider-router`,
`parsing-craft-playbook`, `project-self-healing-repair-loop`.

- All launchers should resolve runtime configuration via the application,
  respecting explicit data-root precedence, blank optional values and .env;
  never print a database URL containing credentials. Test paths with spaces and
  distinct HOME/DATA_DIR values. Scheduled Bash pipelines must propagate the
  producer's failure through tee and must not mutate data after backup failure.
- Native provider protocols must have transport-contract tests; model defaults
  should be shared between paths, checked against provider retirement notices,
  and allow explicit override. Blank model strings are not valid overrides.
  Preserve HTTP status on invalid/non-JSON error bodies.
- For untrusted remote HTML, pin DNS to vetted public unicast socket addresses,
  verify TLS using the original hostname, validate every redirect, drop caller
  credentials on cross-origin redirects, and enforce body limits. Exercise
  private literal, mixed DNS, redirect and malformed response cases offline.
- Do not interpret absence of stock rows, a visible price, or search snippets as
  evidence of availability. Only explicit stock signal supports an in/out
  status; propagate unknown through price history and Telegram presentation.
  Price normalization should reject malformed groupings and negative amounts
  rather than silently deleting punctuation.
- Reconcile old PRs by behavior and regression fixtures; avoid blindly merging
  broad formatting diffs or historical artifacts.

Evidence: targeted tests in test_launcher_scripts.py,
test_providers.py, test_ai_client.py, test_public_html_fetch.py,
test_universal_parser_regressions.py, test_universal_html_parser.py,
test_import_image_fetcher_security.py, test_marketplace_status_regression.py
and test_parsers.py. See docs/LOCAL_RELEASE_READINESS.md for release evidence
and pending gates.
