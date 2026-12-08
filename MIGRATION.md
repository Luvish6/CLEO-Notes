# Frontend and database migration

## Frontend

The baseline remains a build-free shell served at /. The optional Next.js Pages Router export at /preview/ adds a typed React entry point, a React homepage bookshelf, Tailwind utilities and a shadcn-compatible loading primitive. Both routes use the same client workflow module, content styles, cookie and API. The static export needs no Node server when served by FastAPI. Keep the Pages Router until the shell can use the strict content policy without inline bootstrap code. Port the book page next, then migrate capture and editable workflows one screen at a time against the shared browser tests.

## Database

SQLite continues to serve local installs. The startup migration applies numbered migrations within a single immediate transaction. PostgreSQL becomes useful for multiple app processes, hosted backups, and eventually vector indexes. The proposed Supabase migration uses UUIDs from Auth as ownership keys, keeps numeric resource IDs, and defines owner-scoped RLS and private storage. The SQL is a staging migration and has not run against Supabase.

1. Rehearse against a disposable Supabase instance before provisioning production. Confirm PostgreSQL 15 or later.
2. Stop SQLite writes and create a consistent SQLite backup with the backup API. Run integrity and foreign-key checks. Record per-account counts and attachment hashes.
3. Create and verify destination identities before copying. Build an explicit local ID to Auth UUID mapping with account-owner verification. Require a new hosted sign-in or password enrollment. Exclude local password hashes, sessions, demos and model caches.
4. Import books, items and tasks in transactions while retaining their IDs. Convert epoch times to UTC timestamps and blank task dates to NULL. Copy objects to the private bucket under the matching UUID. Verify lengths and checksums before recording object keys. Align ID sequences with imported maxima.
5. Test RLS under anonymous and two different authenticated identities, including a cross-owner book assignment, object read/delete and deletion semantics. A service-role smoke test cannot establish client isolation.
6. Reconcile counts, hashes and timestamps. Keep the source snapshot read-only until accepted. Rehearse the rollback to the SQLite snapshot before cutover. If writes have started on the new system, reconcile them explicitly before rolling back.

Keep content under the same-origin API during the cutover. The FastAPI Supabase adapter, object lifecycle cleanup, pgvector dimension/model policy, database migration runner and cutover validation remain implementation work.
