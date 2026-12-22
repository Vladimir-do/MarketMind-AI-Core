# Pending: local Web boundary, upload and restore gates

Status: pending

## Evidence

Tests covering local Host/Origin/Fetch Metadata, aggregate streamed request
size, file reads at the configured limit, persisted preview metadata,
archive expansion limits, checksum/scheme verification and concurrent
restore have passed in the focused Web and SQLite suites.

## Reusable pattern

- `api-key-rate-limit-middleware`: adapt the boundary to a loopback-only
  single-user Web UI. Validate Host and exact origin (including port), reject
  cross-origin browser metadata before dispatch, keep CORS disabled,
  retain headerless loopback automation, and restrict the CLI bind.
- Resource limits: check total ASGI bytes before multipart parsing, spool
  bounded data, then limit individual UploadFile reads and revalidate
  the stored source's actual size, format and digest before importing.
- `database-async-sqlalchemy`: count active ASGI requests through response
  background tasks; restore only during a quiescent window, dispose the
  connection pool before the SQLite swap and recover the same app state on
  validation/IO failure. Never delete another process's journal. Validate
  the copy and pair new backups with a checksum manifest.
- `database-price-history-delta`: local execution failure is not evidence
  of marketplace unavailability; report it without inserting a price or
  availability history row.

The approach is not a remote authentication mechanism or cross-process
mutex. Windows, actual browser and fresh installations still require
acceptance. Promote only after sustained regression evidence.
