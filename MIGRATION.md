# Frontend and database migration

## Frontend

The primary Next.js Pages Router export is mounted at /preview/. The root redirects there after a successful local build. The React workspace owns the dashboard, book management, capture and search, source details, Ask Your Book, tasks, review, and settings. The build-free shell remains available at /classic/ and at the root before building. Both frontends share the same cookie and API. FastAPI serves the production static assets with its existing content policy.

## Database

SQLite remains the default. The standalone importer targets PostgreSQL 15 or later on a **disposable loopback destination**. Use synthetic data. Loopback cannot distinguish a forwarded production connection from a local database, so avoid tunnels. The HTTP rehearsal has an explicit hosted mode for a fresh disposable project. Runtime Auth, Storage, and PostgreSQL adapters are separate cutover work.

| SQLite data | PostgreSQL destination |
| --- | --- |
| Users | Verified Supabase Auth UUIDs and profiles with names and review settings. SQLite password hashes and sessions are excluded. |
| Books, items, tasks | Numeric IDs, notes, source URLs, metadata, OCR, priorities, and review state are retained. Epoch values become UTC timestamps and day-only deadlines remain dates. |
| PDF pages and study progress | Page text, page numbers, item links, question IDs, and study counters stay linked to the original records. |
| Travel suggestions, places, stops | Evidence, place IDs, coordinates, sources, ratings, day numbers, and stop order stay intact. Owner-aware foreign keys reject cross-account references. |
| Capture scopes and receipts | Account scopes, capture UUIDs, payload digests, and deleted-item tombstones are retained. The scope-checking function is bound to the authenticated UUID for the future backend adapter. |
| Attachment and thumbnail blobs | Content-addressed keys begin with the owner UUID in a private bucket. PDFs and images are uploaded without overwriting and checked by SHA-256 after download. |
| Demo accounts and AI cache | Excluded. |

### Rehearsal commands

Install the tooling with `python -m pip install -r requirements-migration.txt`.

- **Native PostgreSQL:** `python tools/rehearse_postgres.py --postgres-bin <postgres-bin-directory>`. This creates a scratch cluster and synthetic source, tests two isolated accounts using real PostgreSQL roles, and shuts down the cluster. It substitutes the identity and private object tables. GoTrue and the Storage HTTP service are outside this test.
- **Full local Supabase:** Start a fresh local Supabase stack with Docker and expose `link_notes` in the local API schemas. Keep anonymous sign-ins disabled. Set the server-only variables `CLEO_MIGRATION_DSN`, `CLEO_SUPABASE_URL`, `CLEO_SUPABASE_SERVICE_KEY`, `CLEO_SUPABASE_PUBLIC_KEY`, and `CLEO_SUPABASE_JWT_SECRET` from that stack. Use numeric loopback hosts. Run `python tools/rehearse_supabase.py`. It enrolls two synthetic users, tests Auth and gateway access, exercises expired and invalid tokens, verifies private downloads, rehearses failure and rollback, and removes fixture users on success. If it stops partway, preserve logs and discard that disposable stack. This gateway rehearsal is pending. [Supabase local development](https://supabase.com/docs/guides/local-development)

The 2026-12-09 preflight found no usable local container runtime or configured disposable stack. WSL reported that it was uninstalled and the local gateway port was closed. Supabase documents Windows container runtimes and limits the experimental native runtime to supported Linux and Apple silicon macOS hosts. Use a fresh local stack and supply its legacy anon and service-role JWTs and shared signing secret for the harness's HS256 expiry check. Keep the service-role JWT and signing secret in the tooling process. [Local runtimes](https://supabase.com/docs/guides/local-development/docker-and-native-runtimes) · [JWT signing keys](https://supabase.com/docs/guides/auth/signing-keys)

### Hosted disposable rehearsal

Keep the project empty and use only the disposable project's values. Fill in the gitignored `.env.rehearsal` in the repository root. Enter one literal, unquoted value per line.

| Field | Where to find the value |
| --- | --- |
| `CLEO_MIGRATION_DSN` | **Connect → Session pooler → URI**. Paste the full URI and replace the Dashboard's password placeholder with the URL-encoded database password. The URI must use port `5432` and user `postgres.<project-ref>`. |
| `CLEO_SUPABASE_URL` | Copy the project URL in the **Connect** dialog. Use `https://<project-ref>.supabase.co` with no API path. |
| `CLEO_SUPABASE_PUBLIC_KEY` | **Project Settings → API Keys → Publishable key**, beginning with `sb_publishable_`. |
| `CLEO_SUPABASE_SERVICE_KEY` | **Project Settings → API Keys → Secret keys**, beginning with `sb_secret_`. |
| `CLEO_SUPABASE_DB_CA` | **Database Settings → SSL Configuration**. Download the Supabase root certificate and save it as `data/supabase-rehearsal-ca.crt`, or enter its file path. |

Use the same project reference as the URL and Session pooler username. This command validates the file locally without contacting Supabase.

```powershell
python tools/rehearse_supabase.py --hosted-project-ref <project-ref> --check-config
```

After explicit approval, run the same command without `--check-config` in an interactive terminal. Verify the Data API is enabled and anonymous sign-ins are disabled on the disposable project. If prompted after schema creation, add `link_notes` to **Data API → Settings → Exposed schemas**, save, and continue. Existing grants and RLS remain in effect. Hosted mode uses actual Supabase Auth access tokens. The expiry check waits for the first token to expire, which can take about an hour with the default settings. The disposable project's **Auth → Sessions** JWT expiry can be set to five minutes for a shorter run.

If the Session pooler rejects the password, confirm the project's database password or reset it from **Connect → Reset database password**. Replace only the password segment of the Session pooler URI with the percent-encoded password. The offline configuration check validates the URI and CA file without testing database login. [Supabase database connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)

If the process exits at the Data API checkpoint with a committed fixture, wait for PostgREST to recognize `link_notes`, then run `python tools/rehearse_supabase.py --hosted-project-ref <project-ref> --resume-hosted`. Resume verifies the committed snapshot and private file hashes, requires exactly the original two synthetic accounts, and issues replacement Auth sessions for them. It continues the HTTP and rollback checks from the committed fixture. If PostgREST still reports `PGRST106`, check the active exposed list before retrying. [Supabase schema troubleshooting](https://supabase.com/kb/troubleshooting/pgrst106-the-schema-must-be-one-of-the-following-error-when-querying-an-exposed-schema)

The run creates synthetic accounts and rows and uploads fixture attachments. A successful rollback removes fixture rows, objects and Auth users. The rehearsal schema, private bucket and journal remain, so a second full run requires a fresh project. On failure, keep the project isolated while inspecting the failed phase. [Session pooler and CA](https://supabase.com/docs/guides/database/psql) · [API keys](https://supabase.com/docs/guides/getting-started/api-keys) · [Custom schemas](https://supabase.com/docs/guides/api/using-custom-schemas) · [Auth sessions](https://supabase.com/docs/guides/auth/sessions)

### Identity mapping and repeat runs

For a separately prepared synthetic snapshot, enroll destination users through Supabase Auth. Pass an explicit JSON object such as `{"1":"<verified Auth UUID>","2":"<verified Auth UUID>"}`. Every non-demo SQLite account needs a distinct verified Auth UUID with the same email. The importer reads a SQLite backup under a read-only source connection, checks schema version 008 and integrity, and refuses a destination with existing app rows.

```powershell
python tools/migrate_sqlite.py import --sqlite <snapshot> --identity-map <mapping.json>
python tools/migrate_sqlite.py verify --sqlite <snapshot> --identity-map <mapping.json>
python tools/migrate_sqlite.py rollback --sqlite <snapshot> --identity-map <mapping.json>
```

The runner records SQL migration checksums and a canonical snapshot fingerprint. It stages private objects before one transaction inserts and reconciles every app row and advances identity sequences. Re-running the same import verifies the committed result or resumes identical staged bytes after interruption. Reports include table counts and the number of checksummed files. Stop application writers during the rehearsal.

### Rollback

Use the same snapshot and identity map. Rollback verifies rows and file hashes, removes imported rows, and then removes the corresponding private objects. The journal makes interrupted cleanup retryable. It refuses drift rather than erasing changed data. The schema and Auth identities remain available for another rehearsal. The SQLite source remains the fallback for the running app. Real Storage lifecycle cleanup and cutover verification remain open.

## Release checklist

- [x] **Release image and SQLite verification.** GitHub Actions built the exact image and passed loopback browser, HTTPS, security and SQLite recovery checks.
- [ ] **Image vulnerability gate.** The exact hardened image removed 13 of the original 56 high findings. The other 43 still fail the gate and have no published Trixie fix in the scan. [Advisory inventory](SECURITY.md#release-image-advisory-triage)
- [ ] **Deployment configuration.** Before public exposure, confirm HTTPS, Secure session cookies, trusted proxy and host configuration, ingress body limits, network egress controls, rate limits, and abuse monitoring. Keep metadata and hosted AI gated. Audit the exact release dependency set and obtain approval before deployment.
- [x] **Synthetic SQLite backup.** Native staging restored a separate snapshot with matching counts, integrity, foreign keys and attachment hash. Its authenticated PDF download worked.
- [x] **SQLite image backup and restore.** The exact image passed backup, integrity and attachment hash checks, separate restore, and rollback to the original container.
- [ ] **Supabase staging backup and restore.** Use a separate authorized restore destination and reconcile Auth identities, PostgreSQL rows and private objects. Protect backups with restricted access and retention controls. Record snapshot and recovery times.
- [ ] **SQLite rollback.** Retain the previous application artifact and verified backup. If health or ownership checks fail, stop writes, preserve a copy of the current database, and determine whether the prior artifact accepts its schema. If a restore is needed, reconcile writes after the backup before reopening traffic.
- [x] **Disposable Supabase rehearsal.** Hosted Auth, PostgREST, private Storage, isolation, retry, reconciliation, rollback and cleanup passed on 2026-12-10.
- [ ] **Supabase cutover gate.** Verify runtime adapters in staging, keep server credentials out of browser assets, and define how to reconcile writes before switching back to SQLite. Obtain separate approval before any production migration.

## Opt-in Supabase runtime

SQLite remains the default. To run the optional backend on the disposable project, install `requirements-migration.txt` alongside the application dependencies. Apply `migrations/runtime/001_supabase_runtime.sql` after the two rehearsed PostgreSQL migrations. Startup checks for the runtime schema. It does not apply migrations.

Set `LINK_NOTES_BACKEND=supabase` for the FastAPI process only. Set `LINK_NOTES_SUPABASE_PROJECT_REF` to the disposable project reference and provide `LINK_NOTES_SUPABASE_URL`, `LINK_NOTES_SUPABASE_PUBLIC_KEY`, `LINK_NOTES_SUPABASE_SECRET_KEY`, `LINK_NOTES_SUPABASE_DSN`, and `LINK_NOTES_SUPABASE_DB_CA` as server environment variables. Use the same origin URL, keys, Session pooler URI and CA described in the rehearsal table. The runtime uses `verify-full`; keep SSL enforcement enabled on the project as well.

React and Classic keep their existing cookie and API paths. The browser holds an opaque session cookie. A private database table holds Auth tokens, and FastAPI verifies access tokens with Supabase Auth and serializes refresh. Workspace writes run under a non-login role with account-scoped RLS. Attachments are served through the existing API after both row ownership and private Storage authorization checks. A durable queue retries cleanup for deleted and interrupted uploads.

For runtime rollback, stop the Supabase-backed process, remove its Supabase environment settings, and restart with `LINK_NOTES_BACKEND=sqlite` and the pre-existing `LINK_NOTES_DB` path. Keep the databases as independent stores. Data written while using Supabase stays in Supabase. Any later reconciliation or production cutover requires a separate plan and approval.

## Reproduce the exact image checks

The **Verify release image** Actions workflow builds the image on the standard public Ubuntu runner using synthetic SQLite data. It runs browser and HTTPS checks, rehearses backup and rollback, records runtime metrics, and audits the image and archived layers. The `release-image-verification` artifact contains concise text reports for three days. The image, SQLite files, TLS keys and raw scanner output stay on the runner. Hosted Supabase container testing and provider restore require separate approval.

GitHub requires the workflow on the default branch for **Run workflow**. The feature branch also recognizes the single authorized `verify-release-image-20261210` tag, which triggers verification without modifying `main`. Ordinary branch pushes do not trigger the workflow. [GitHub workflow triggers](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch)

The separate authorized tag `verify-release-hardened-20261210` selected the follow-up workflow, which pinned its image build and regression source to `f809172`. Its report includes the original-baseline comparison and raw Trivy JSON after credential checks. Both verification tags remain fixed to their recorded workflow commits.

Use an approved Linux Docker Engine host or Docker Desktop with the WSL 2 backend on Windows. On Windows, enable WSL 2 with `wsl --install` under your workstation's software policy, restart when requested, and launch Docker Desktop. Confirm `docker info` reports a reachable Linux engine. Docker and WSL 2 were unavailable on the verification host. [Docker Desktop setup](https://docs.docker.com/desktop/setup/install/windows-install/)

Run from the repository root. Keep the image local and use a scratch database inside the container.

```powershell
docker build --pull -t cleo-notes:stage .
docker run -d --name cleo-stage-sqlite -p 127.0.0.1:18000:8000 -e LINK_NOTES_DB=/tmp/cleo-stage.sqlite3 cleo-notes:stage
curl.exe -fsS http://127.0.0.1:18000/api/capabilities
curl.exe -sSI http://127.0.0.1:18000/preview/
docker image inspect cleo-notes:stage --format '{{.Id}} {{.Size}}'
docker stats --no-stream cleo-stage-sqlite
```

Check `GET /` returns `307` to `/preview/`, that `/classic/` stays usable, and that the image serves the compiled assets. Set `LINK_NOTES_TEST_URL=http://127.0.0.1:18000` and `LINK_NOTES_TEST_PREVIEW=1` in a terminal with Playwright installed and run `node tests/browser.cjs`. Set `CLEO_TEST_PDF_FIXTURE` to a synthetic PDF generated by `tests/pdf_fixture.py` for the PDF and study cases. Record startup to the first successful capabilities response, idle and busy memory, image size, and authenticated library latency.

For the second container, place the server-only Supabase settings above in an env file outside the build context. Set its `LINK_NOTES_SUPABASE_DB_CA` to `/run/cleo/supabase-ca.crt`. Supply the verified disposable project CA from the host and reuse the same image.

```powershell
$ca = (Resolve-Path (Read-Host 'Path to the saved Supabase CA certificate')).Path
$runtimeEnv = Join-Path $env:TEMP 'cleo-stage-supabase.env'
docker run -d --name cleo-stage-supabase -p 127.0.0.1:18001:8000 --env-file $runtimeEnv -e LINK_NOTES_BACKEND=supabase --mount "type=bind,source=$ca,target=/run/cleo/supabase-ca.crt,readonly" cleo-notes:stage
```

Repeat the synthetic workflow checks at port `18001` and remove only the synthetic accounts through the application. Confirm the tables and private bucket are empty. Keep the SQLite container and database for backend rollback. Stop its writer with `docker stop cleo-stage-sqlite`, then copy the scratch database with `docker cp cleo-stage-sqlite:/tmp/cleo-stage.sqlite3 .`. Restore the copy to a separate scratch path and validate `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, table counts and attachment SHA-256.

For the HTTPS pass, mount a staging certificate and key readable by UID 10001, publish to loopback, set `LINK_NOTES_SECURE_COOKIE=1`, and run the image with Uvicorn's `--ssl-keyfile` and `--ssl-certfile` pointing to the mounted files. Preserve `--no-proxy-headers` for direct TLS. When using a private reverse proxy instead, accept forwarded headers only from that proxy's IP via `--proxy-headers --forwarded-allow-ips`, preserve the original Host, and set `LINK_NOTES_ALLOWED_HOSTS` to the exact staging hostname. At ingress cap bodies at 7,100,000 bytes. Restrict server egress to DNS, the disposable Supabase HTTPS origin and Session pooler as required. Keep metadata and hosted AI disabled for the rehearsal. Check invalid Host and Origin denial, cookie flags, rate limits, denied egress and IP forwarding on the actual staging network. [Uvicorn settings](https://uvicorn.dev/settings/)

```powershell
$tls = (Resolve-Path (Read-Host 'Directory with a localhost cert.pem and key.pem')).Path
docker run -d --name cleo-stage-tls -p 127.0.0.1:18443:8000 -e LINK_NOTES_DB=/tmp/cleo-stage.sqlite3 -e LINK_NOTES_SECURE_COOKIE=1 --mount "type=bind,source=$tls,target=/run/cleo/tls,readonly" cleo-notes:stage python -m uvicorn app:app --host 0.0.0.0 --port 8000 --workers 1 --no-proxy-headers --ssl-certfile /run/cleo/tls/cert.pem --ssl-keyfile /run/cleo/tls/key.pem
curl.exe --cacert (Join-Path $tls 'cert.pem') -fsS https://localhost:18443/api/capabilities
```

Scan the finalized image filesystem and layers for embedded secrets and Linux package advisories. The native dependency and asset scans cover the application payload. They leave OS packages, layers, and the staging ingress and egress policy open.
