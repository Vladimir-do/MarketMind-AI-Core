# Pending: cross-platform SQLite migration release gates

Status: pending

Applied database-async-sqlalchemy, parser-base-contract, parser-yandex-market-html-jsonld, project-self-healing-repair-loop. For fixture SQLite connections use contextlib.closing and a separate transaction context; never change persistent database journal mode merely to hide an open fixture handle on Windows. Order launch and scheduled mutation gates as backup -> migration -> operation, aborting on failure. Validate known legacy required columns before stamping; use explicit database URL without module-global mutation. Reuse bounded validated HTML fetch in search and product operations. Test the exact committed tree on both Windows and Linux; retain source archive checksum and owner acceptance limitations.
