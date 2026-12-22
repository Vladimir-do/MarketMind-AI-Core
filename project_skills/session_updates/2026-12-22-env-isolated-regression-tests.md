# Pending: environment-isolated regression tests

Status: pending

## Evidence

On the main snapshot `789684000cfafc824b8a581f269f88f18ee8b6fc`, the clean runtime reproduced 10 failures across bot handlers and Gemini-to-job error propagation (78 passed). After isolating fixtures, the same focused run passed 88/88 without real tokens or operator IDs.

## Reusable pattern

- `telegram-admin-allowlist`: use a synthetic user ID; patch the exact `app.bot.ADMIN_IDS` binding within the handler-test scope, restoring on exit. Keep separate deny-by-default tests unchanged. Isolate chat context state too.
- `ai-provider-router`: patch the real configuration boundary (factory reads `os.environ`), choose the intended non-live provider explicitly, and mock the transport at the current implementation rather than at an obsolete client. Assert failure state and lack of unintended approval records.
- Dispose temporary async database engines in async test cleanup.
- `agent-skillpack-operational-loop`: capture the failing baseline with the same test selection, then run it after the change; never require a developer's private `.env`, use production credentials, or weaken product authorization to green CI.

## Candidate update

Extend existing skills `telegram-admin-allowlist`, `ai-provider-router`, and `config-env-loader` after full clean-environment and cross-platform verification. This pending proposal does not change established skill contracts.
