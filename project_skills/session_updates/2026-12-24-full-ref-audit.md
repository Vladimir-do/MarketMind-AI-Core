# Full-ref historical reconciliation — pending reusable pattern

Status: pending validation across further projects.

- Freeze remote heads and PR heads / merge refs separately; deduplicate reachable SHAs.
- Scan each per-parent patch (root against empty tree), record hashes and lexical line matches, reconcile per-commit semantic intent separately.
- Compare zero-context diff counts with zero-context numstat; ordinary context can alter diff hunk selection. Distinguish binary sections.
- An unrelated snapshot root may contain existing features absent by Git ancestry: check tree, AST names, and regression behavior before attempting to merge.
- For a lost fix, adapt to the newer security boundary and run a targeted regression rather than cherry-picking a broad refactor.
- A progress reply can fail before work starts: every await after acquisition belongs inside try/finally. Diagnostic DB URLs should drop arbitrary query fields and mask auth.
- An opt-in flag must be enforced at all configured provider entry points, including direct completion on an unavailable provider; test with fake credentials and assert the transport is never invoked.
- Existing skills used: telegram-batch-card-files, telegram-aiogram-fsm, config-env-loader; no new indexed skill asserted yet.
