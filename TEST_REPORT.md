# Test report

## Executed

- `npm --prefix frontend run build` passed TypeScript checking and generated the Next.js static export.
- `python -m unittest discover -s tests -v` passed all 14 tests. Coverage includes SQLite migration and repeat startup, auth, account isolation, duplicate URLs, source import authorization, DNS and robots rules, failed extraction, upload rejection, semantic search, model fallback and cache isolation, citation validation, explicit dates and reminder state.
- Headless Edge with Playwright passed the desktop and mobile workflows on / and /preview/. Scenarios covered the React shelf, same session and data across entry points, custom icons, note capture, keyword and meaning search, citations, task suggestions, Markdown export and mobile navigation. The 1440 px desktop and 390 px mobile screenshots were inspected, and both layouts passed horizontal overflow assertions.
- Live public website extraction succeeded on Python.org and returned article text. YouTube's public oEmbed returned a title and thumbnail. Another website fixture was rejected for a certificate-chain error with TLS verification enabled.
- The Context7 MCP public endpoint was reachable and returned targeted Next.js static export and Ollama embedding excerpts. Official publisher documentation supplied requirements for the authorized adapters.

## Runtime coverage still open

Credentialed YouTube, Instagram and LinkedIn imports, the Ollama and hosted model paths, and successful metadata jobs with fixture content were verified with mocks or targeted adapter tests. Live credentials and a running local model were unavailable. Postgres/RLS and private storage SQL were prepared without running a migration or provisioning a hosted instance. Container build, accessibility scoring and load testing remain open.

## React workspace migration

The Next.js build and all 14 prior API tests passed. The same desktop and mobile smoke suite passed on the primary React workspace and /classic/. The expanded private-account browser flow passed registration, quick capture, filing a link into a book, photo upload, theme switching, export, sign-out/sign-in and account deletion. A browser QA rerun verified the book selector's accessible name. The 1440 px desktop rendering was inspected. Live Python.org article text and YouTube title/thumbnail extraction passed again. The Ollama loopback probe had no running service.

## Document capture

All 16 API tests and the Next.js build passed. Browser coverage included the classic and React desktop/mobile workflows and React PDF upload, page-2 citation, and private file download. The parser ran against actual valid and malformed PDF bytes. OCR availability, authorization, error, persistence and repeat-call behavior were tested with mocks. Tesseract was unavailable on this machine, so live recognition accuracy remains open.

## Study and productivity

The Next.js build and all 18 API tests passed. The new tests cover literal study evidence, server grading, private progress, configurable review dates, task priority compatibility, and account-scoped Inbox suggestions. Headless Edge passed Classic and React desktop/mobile smoke tests, plus the private-account workflow, PDF upload/download, page citations in Ask Your Book and flashcards, and saving a review schedule. The updated mobile dashboard was visually inspected.

## Travel Books

Three focused travel tests and all 22 API tests passed. Coverage included additive SQLite migration, Classic-compatible book updates, cited suggestions and stable rejections, coordinate reference validation, cross-account denial, itinerary revision conflicts, ordering, and cascading cleanup.

The Next.js build passed. Edge passed the Classic and React regression suites and the Travel Book workflow on desktop and at 390 px. It exercised creation, scanning and reviewing sources, a rating, map markers and popups, reordering and moving a stop to another day, and persistence after reload. Live checks returned an OpenStreetMap node and a raster tile over HTTPS. Playwright also supports a deterministic tile fixture or a live run via `CLEO_TEST_LIVE_MAP=1`.
The live Edge run displayed attributed OpenStreetMap tiles and a working pin popup. The desktop cover, live map, and mobile itinerary screenshots were inspected.

## Offline Capture and extension

All 24 API tests and the Next.js build passed. The API tests covered receipt replay, changed-payload conflicts, duplicate links with unsaved text, source URLs, deleted items, and account scope rejection.

Edge exercised the four queue states, offline mobile refresh, reconnection, interrupted acknowledgement after a committed save, duplicate prevention, manual correction, and isolation across account switches. The Classic and React regression scenarios also passed, including Travel Books, PDF citations, and study practice.

The unpacked MV3 extension ran in an isolated Edge profile. Tests covered page metadata, explicit selection, editable-field exclusion, book choice, offline storage, lock on sign-out, restarting the browser profile, and syncing to the original account. The mobile capture and popup renders were inspected. Chrome installation steps were documented, but Chrome was not separately exercised.

## Disposable migration rehearsal

- Native PostgreSQL 16.16 imported and reconciled 18 synthetic rows across 11 tables and two SHA-256-verified objects. Checks covered identity mapping, IDs, UTC timestamps, nullable receipt references, and constraints. Two authenticated roles and an anonymous role exercised real PostgreSQL RLS, with fixture Auth identities and object bytes. The rehearsal tested interrupted uploads, repeated import, SQL rollback on a cross-account foreign key, drift refusal, object cleanup and repeated rollback. The cluster was stopped.
- Full Supabase HTTP Auth, PostgREST, and Storage verification remains pending. Docker and WSL were unavailable. The gateway harness was syntax-checked. Native SQL fixture results do not establish Supabase JWT or Storage HTTP behavior.
- All 25 SQLite API tests passed, including invalid and expired session rejection and offline sync scope checks. The Next.js build and Edge desktop/mobile regression passed for React, Classic, Travel Books, PDF citations, study, and offline capture. No frontend files reference the server-only migration key variable.

### 2026-12-09 harness preflight

- Compiled the migration tooling and imported the HTTP harness using the existing workspace dependencies. A synthetic SQLite fixture loaded twice with a stable fingerprint, 18 rows across 11 tables, two account-scoped attachments and matching SHA-256 hashes. Windows initially refused to delete the fixture because the SQLite connection remained open. The fixture builder now closes its connection and the temporary directory cleanup passed on rerun.
- Non-loopback and hostname-based Storage origins and a non-loopback PostgreSQL DSN were rejected locally. Tracked frontend and static sources had no references to the migration service-role variable. Context7 returned runtime guidance and the official Supabase runtime, JWT, RLS and Storage docs were checked.
- No Docker, Podman, Rancher Desktop or Supabase CLI was found. WSL reported it was uninstalled, the default loopback gateway port was closed, and no rehearsal configuration was present in the session environment. Live HTTP and security checks remain pending. API, build and browser regressions were deferred at the requested preflight stop.

## 2026-12-09 release-readiness review

### SQLite API and production build

- All 25 API tests passed with the PDF parser installed. Coverage includes invalid and expired sessions, account isolation, private PDF retrieval and page citations, offline replay, deleted-item receipts, and recovery from invalid input. The Next.js production export passed after the accessibility fix.

### Edge, accessibility and recovery

- Headless Edge passed Classic and React at 1440 px and 390 px. Inspected both layouts and checked for horizontal overflow. React also passed registration and account deletion, private PDF upload/download, study, Travel Books, and offline recovery after a committed save lost its response.
- Isolated Edge MV3 tests passed editable-field exclusion, explicit selection, book choice, sign-out lock, offline queue persistence across a profile restart, and sync to the original account. Manifest and bridge review confirmed loopback host access, an exact app origin/path guard and sender, origin and nonce checks. Queued drafts remain in the local browser profile and depend on its filesystem protections.
- Axe WCAG 2.0/2.1 A/AA scans found the React account button's accessible-name mismatch at both widths. The verified fix includes the visible initials. All 12 sampled sign-in, dashboard and new-book dialog scans then reported zero violations. Both shells showed loading feedback, surfaced an injected HTTP 503 and recovered when the API returned. Manual screen-reader coverage remains open.

### Dependencies, configuration and recovery gates

- npm reported zero known vulnerabilities for the frontend lockfile. pip-audit reported zero known vulnerabilities for the resolved runtime and migration requirements. TypeScript passed unused-local and unused-parameter checks. The focused dependency and call-site review found no declared dependency or dead code to remove. npm listed three extraneous packages in the existing node_modules directory outside the direct manifest.
- The synthetic SQLite backup and restore preserved the snapshot fingerprint, rows and both attachment blobs. The hosted ingress and security configuration, final container artifact and real restore operating procedure remain to be validated. The local Compose port is loopback-bound. Its Dockerfile currently serves Classic because it packages no Next.js export.
- Local SQLite release checks passed. Public deployment and Supabase cutover remain gated by the checklist in MIGRATION.md. Live Supabase remains blocked on an authorized disposable stack.

## Hosted rehearsal preparation

- Local-only checks passed for the explicit hosted configuration flag, project reference matching, `verify-full` and CA settings, current API key and user JWT headers, and 13 invalid configurations. Both default loopback guards still rejected hosted destinations. The offline check was verified with database and HTTP calls trapped. All 25 SQLite API tests passed.
- Official Supabase and PostgreSQL references and Context7 were checked. The credential template and CA path are gitignored. The hosted project has not been contacted. Live checks await credentials entered locally and explicit approval.

## 2026-12-10 authorized hosted preflight

- Offline validation passed after normalizing the project URL to its origin and pointing the ignored configuration at the saved CA file. Fixed a confirmed libpq startup failure by omitting the empty service name and rejecting ambient `PGSERVICE`. Compilation and the ambient-service guard check passed.
- The publishable and secret keys authenticated over HTTPS. The Auth user list was empty and anonymous sign-ins were disabled. The Session pooler reached password authentication with `verify-full` and rejected the Dashboard password placeholder still present in the URI. Added offline rejection for that placeholder. Database-side TLS, Auth-issued JWTs, PostgREST RLS, Storage, import, recovery and rollback remain pending. The run stopped before any hosted writes.
- All 25 SQLite API tests and the Next.js production export passed. Edge desktop/mobile passed for Classic and React, including private PDF access, Travel Books and offline recovery.
- The updated URI passed offline validation after the placeholder was replaced. The Session pooler still rejected the password on retry, so the hosted rehearsal remained paused before any writes. A fresh run of the 25 SQLite API tests, Next.js production build and Classic/React desktop and mobile Edge regressions passed.

## Hosted rehearsal continuation

- The corrected password authenticated. PostgreSQL client TLS and the pooler-to-database TLS hop passed verification. Schema bootstrap, interrupted Storage upload recovery, repeat import, timestamp reconciliation, SQL ownership and fixture hashes passed before the Data API checkpoint.
- The initial PostgREST request after dashboard save returned `PGRST106`, and the waiting process exited. After the schema became active, the resume path verified the existing committed snapshot and rotated passwords only for its two synthetic accounts. It used Auth-issued tokens to verify each account's own book, anonymous and cross-account denial, private downloads, and that an attempted foreign delete preserved the file. A tampered JWT was rejected.
- The rollback checks rejected drift, rejected a cross-account foreign key, and verified retry and cleanup. A separate read-only query confirmed all 11 app tables and the private bucket were empty, with two rolled-back journal records.
- Final local regression passed all 25 SQLite API tests, the Next.js production build, and desktop and mobile Edge workflows for Classic and React. React also passed the PDF, study, Travel Books and offline recovery scenarios.
- After the disposable project's JWT lifetime was set to 300 seconds, a replacement Auth-issued token was accepted while fresh and rejected after natural expiry. This Auth-only check preserved the completed rollback. Final checks found zero Auth users, app rows and private objects. The schema, empty private bucket and two rolled-back journal records remain.

## Opt-in Supabase runtime

- Applied the runtime-only schema on the empty disposable project after verifying both PostgreSQL TLS hops. Hosted API smoke tests passed registration, library reads, book/task writes, demo and account deletion. Eight existing workflow cases passed against the live runtime, covering ownership, private PDFs, offline receipts and collisions, invalid/expired app sessions, travel, review settings and study.
- A forced refresh of the real Auth session succeeded under two concurrent API requests. A tampered access token was denied. PDF hashes and byte downloads agreed, and both the same-origin API and direct Storage rejected another account's access. A deliberately interrupted upload was swept from private Storage using the database cleanup queue.
- The opt-in startup left a seeded SQLite file byte-for-byte intact. Switching back to SQLite reopened and authenticated against the saved fixture.
- All 25 SQLite API tests, the Next.js production export, and Classic/React desktop and mobile Edge regressions passed. The hosted Edge run initially exceeded the local action timeout, then passed with a 30-second budget, including PDF, study, travel and offline recovery. Final hosted counts confirmed zero synthetic Auth accounts, app records, sessions, cache entries, pending storage cleanup entries and private objects.

## Release packaging and native staging verification

- Docker, Podman, and WSL 2 were unavailable. A clean npm lockfile install and Next.js export passed. A locally assembled FastAPI payload with both frontends passed 26 SQLite API tests, and Classic/React desktop and mobile Edge regression passed including private PDF, study, Travel Books and offline recovery. A targeted hosted Edge pass verified Classic desktop, React mobile and session continuity.
- Both backends passed local HTTPS, root redirect, authentication, Secure/HttpOnly/SameSite session cookies, trusted Host and same-origin scheme checks, oversized/chunked body rejection, rate limiting even with untrusted forwarded headers, private PDFs and offline replay. Hosted PostgreSQL TLS on both hops passed. Synthetic hosted accounts and objects were removed.
- SQLite backup and restore took 0.02 s on the synthetic fixture, with matching table counts, integrity, foreign keys and SHA-256 attachment hash. The restored app served the original authenticated PDF. After the hosted run, the original SQLite file was unchanged and reopened successfully.
- npm audit and pip-audit reported zero known vulnerabilities. The assembled payload and export contained none of the configured credentials, project reference or private files. The OS and container layers were outside this audit.

| Windows native staging | Cold readiness | Working set after smoke | Library latency, median / max of 9 |
| --- | --- | --- | --- |
| SQLite | 1.17 s | 54.8 MiB | 18 / 22 ms |
| Disposable Supabase | 4.01 s | 68.2 MiB | 3,241 / 3,381 ms |

The assembled application files totaled 0.932 MiB, including a 0.743 MiB React export. These measurements exclude the runtime interpreter, dependencies and image layers. Exact image build and metrics, image security scanning, ingress and egress policies, and a separate Supabase provider restore remain pending.

## Exact Linux release image verification

- The public repository qualified for the free standard Ubuntu runner. The authorized tag triggered one [GitHub Actions run](https://github.com/Luvish6/CLEO-Notes/actions/runs/48534952295), with no change to main. The exact image measured 183,280,469 bytes. HTTPS became ready in 3.16 s on the first start. Docker reported 53.77 MiB after smoke tests. Nine authenticated library requests measured 4.2 ms median and 4.6 ms maximum.
- The image passed React and Classic desktop/mobile Chromium workflows, root routing, login, private PDF and offline recovery. HTTPS, session cookie flags, Host and origin rejection, oversized/chunked body rejection, rate limiting, SQLite integrity and foreign keys, backup and restore, attachment SHA-256, and original-container rollback passed.
- Trivy and the archived-layer check found zero credential or private-file matches across 12 layers and the image configuration. The OS and dependency scan reported 56 high findings across 15 advisory IDs, 88 medium, 90 low, 17 unknown and zero critical. Treat the audit as failed. GitHub displayed success because the default shell let `tee` hide the failing scanner summary. The workflow now uses explicit Bash with pipeline failure handling and lists affected packages. The correction was validated locally without moving the tag or triggering a second run.
- The [report artifact](https://github.com/Luvish6/CLEO-Notes/actions/runs/48534952295/artifacts/16400882046) contains the concise image, checks and audit reports. Hosted Supabase container testing, provider restore and private staging network controls remain open.

## Image advisory remediation checks

- Downloaded the public linux/amd64 layers at the recorded Python base digest and read the `dpkg` inventory without executing the image. The archived advisory IDs reproduced all 56 reported high rows against Debian's tracker. Verified that all six package minimums are present in the current Trixie amd64 security index. The base package inventory showed no installed reverse dependency on `mount`. [Advisory inventory](SECURITY.md#release-image-advisory-triage)
- All 26 local SQLite API tests passed. npm and Python dependency audits reported zero known vulnerabilities. Docker step shell syntax, synthetic clean/HIGH/CRITICAL audit outcomes, and Bash propagation through `tee` passed. The scanner's thresholds and rules remain unchanged.
- The hardened Linux image was not built or scanned. The tag was not moved, and no CI run was triggered. Exact-image package resolution, regressions and outstanding advisories await the next approved run.

## Hardened Linux image verification

- A single approved [standard Ubuntu Actions run](https://github.com/Luvish6/CLEO-Notes/actions/runs/48539299810) built exact source `f8091721e47f2c7ec280d28e0de53794c9ea1c50`. It confirmed glibc `2.41-12+deb13u6`, OpenSSL `3.5.10-1~deb13u1`, zstd `1.5.7+dfsg-1+deb13u1`, and that the `mount` package and executable were absent.
- Exact-image Classic and React desktop/mobile checks, Auth, private PDFs, secure cookies, request limits, travel, study, offline recovery, and SQLite backup, attachment hash and rollback passed. The 210,644,289-byte image reached HTTPS readiness in 5.67 s and used 53.64 MiB after smoke. Nine authenticated library requests measured 2.8 ms median and 3.1 ms maximum. These are single-run measurements.
- Trivy reported 43 high, 59 medium, 70 low and 17 unknown findings. All 43 high rows were original Debian OS findings with no reported fix. Thirteen original pairs disappeared and no new high or critical pairs appeared. No secret matches were found in the scan or 13 archived layers. The audit step and job correctly failed on the remaining vulnerabilities.
- The [artifact](https://github.com/Luvish6/CLEO-Notes/actions/runs/48539299810/artifacts/16402277736) includes unmodified Trivy JSON. The ZIP checksum was verified and the raw JSON was retained at the gitignored local path `data/image-advisories/trivy-raw-48539299810.json`. Hosted Supabase container checks and provider restore were outside this run.

## Premium UI, Stage 1

- Next.js production build and static export passed.
- The local Edge suite passed on disposable SQLite for React and Classic desktop and mobile workflows, registration, capture, photos, filing, theme, export, account deletion, private PDF upload and download, Travel Book, and offline recovery.
- The demo dashboard returned zero violations on the tested axe WCAG 2.0 and 2.1 A/AA rules in both themes at 1440 × 1000 and 390 × 844. Keyboard book opening moved focus to main, reduced motion disabled the transition, and Escape closed the mobile drawer and restored focus. The tested viewports had no horizontal overflow.
- Before and after captures use the same synthetic demo library and viewports. Stage 1 did not rerun the Docker verification. The previous image audit still blocks production release.

- The local review launch rebuilt the React export from b60ffe3. Chrome loaded the seeded dashboard in light and dark, opened Placement Prep from the shelf, and returned Home. The server used isolated SQLite and loopback port 8000. The checkout matched its upstream tracking ref. DNS prevented a fresh GitHub check.

## Premium UI, Stage 1 refinement

- The Next.js production export and all 26 SQLite API tests passed. Edge passed the Classic and React desktop and mobile workflows, including React quick capture, PDF uploads, Travel Books and offline recovery.
- Inspected four synthetic demo screenshots at 1440 × 1000 and 390 × 844. The tested axe WCAG 2.0 and 2.1 A/AA rules returned zero violations in each theme and viewport. Both layouts passed the horizontal overflow check.
- Verified opening an in-progress item from Continue reading, opening a book by keyboard, main focus on navigation, the hinged motion with the default preference, suppression under reduced motion, and mobile navigation focus restoration after Escape.

## Premium UI, Stage 2

- The Next.js production export and all 26 SQLite API tests passed. Edge passed desktop and mobile React and Classic regression workflows, including photo and PDF capture, private PDF download, book study, travel, and offline recovery.
- Verified Inbox filing, favoriting, reading-state updates, grid and list layouts, filters and Escape dismissal, keyword and semantic search, semantic error recovery, note editing, book completion, scoped research history, and exact PDF page excerpts. Local research checks used the extractive provider.
- Edge returned zero violations across 24 axe checks using the tested WCAG 2.0 and 2.1 A/AA rules. The checks covered Inbox, library grid, expanded filters, book interior, research results and the PDF reader at 1440 × 1000 and 390 × 844 in both themes. The tested views had no horizontal overflow. Captured and inspected desktop light and mobile dark screenshots using synthetic data.

## Premium UI, Stage 3

- Before Stage 3 edits, reran the Stage 2 browser scenarios and all 24 targeted axe checks on the Stage 2 export. All passed.
- The Next.js export and 26 SQLite API tests passed. React and Classic desktop and mobile Edge regressions passed, including study source links, private PDFs, map markers, itinerary persistence and offline recovery.
- Verified flashcard reveal with and without reduced motion, quiz round results, live reading progress, review completion and snooze, task filtering and completion, category filtering, and itinerary reordering. Twelve targeted axe checks returned zero violations of the tested WCAG 2.0 and 2.1 A/AA rules across desktop light and mobile dark. Captured synthetic study, daily review, tasks, travel, and itinerary screens.

## Premium UI, Stage 4

- The Next.js production export and all 27 SQLite API tests passed. The added capability test verified the response contains only document availability flags and the answer mode for all supported provider states.
- Edge passed React and Classic desktop and mobile regressions, including registration, capture, review settings, theme, export, account deletion, private PDF download, travel and offline recovery.
- Focused browser checks verified invalid and rejected credentials, password visibility, empty new accounts, tour skip and reopen, guided first book and source, keyboard focus cycling and drawer dismissal, sign-out, reduced motion, and viewport width. Ten targeted axe checks returned zero violations under the tested WCAG 2.0 and 2.1 A/AA rules. Captured and inspected synthetic sign-in, registration, tour, and settings at 1440 × 1000 and 390 × 844.

## Stage 5A security remediation

- All 30 SQLite API and unit tests passed, including the original 27 and new regressions for photo normalization and private deduplication, thumbnail MIME/metadata validation, and rejected requests preserving the login quota. The Next.js production export passed. Edge passed React and Classic desktop/mobile regressions, private PDF download and citations, study, Travel Books, and offline capture and account switching.
- Synthetic SQLite backup/restore preserved integrity, foreign keys, session access and the PDF SHA-256. npm audit and pip-audit reported no known dependency vulnerabilities for the checked inputs. Compose YAML, workflow YAML, workflow Bash, and Dockerfile shell syntax passed.
- Recounted 43 historical HIGH rows and compared current vendor status and amd64 base manifests. Exact-image vulnerability/secret scans, hardening under Docker, and comparative startup/memory require the approval-gated three-candidate run. Hosted Supabase verification remains separate.

### Exact-image comparison

| Python 3.12 base | Build | Final bytes | HIGH | CRITICAL | Trivy secrets / archived-layer findings | Cold HTTPS | Memory after smoke | HTTPS library median / max | Browser | Hardening |
| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | --- | --- | --- |
| Trixie | Pass | 210,955,104 | 47 | 0 | 0 / 0 | 3.31 s | 53.32 MiB | 2.8 / 3.2 ms | Pass | Pass |
| Bookworm | Pass | 215,532,267 | 75 | 2 | 0 / 1 | 6.45 s | 52.8 MiB | 3.0 / 3.5 ms | Pass | Pass |
| Alpine 3.25 | Pass | 112,718,048 | 0 | 0 | 0 / 0 | 6.13 s | 37.29 MiB | 4.6 / 7.7 ms | Pass | Pass |

Each row is one run with nine authenticated HTTPS requests. All three passed UID 10001, zero effective and bounding capabilities, no-new-privileges, read-only root, writable mount checks, SQLite backup/restore, and React and Classic desktop/mobile workflows. Alpine passed the audit. Trixie and Bookworm failed at the audit gate. The layer checker reports only a count, so the Bookworm match remains unclassified. The three ZIP checksums matched GitHub. The ZIPs and extracted raw Trivy JSON, package inventories, and runtime measurements are retained in gitignored `data/image-advisories/stage5a-50288208743/`. [Trixie artifact](https://github.com/Luvish6/CLEO-Notes/actions/runs/50288208743/artifacts/17223870293) · [Bookworm artifact](https://github.com/Luvish6/CLEO-Notes/actions/runs/50288208743/artifacts/17223325532) · [Alpine artifact](https://github.com/Luvish6/CLEO-Notes/actions/runs/50288208743/artifacts/17222659462)

## Production candidate

Local checks cover production-mode signup and recovery routing, cross-origin rejection, and absence of an application session before confirmation. The final Alpine workflow exercises the hardened image with synthetic SQLite data. Hosted Supabase verification is tracked separately.

[Final Alpine run](https://github.com/Luvish6/CLEO-Notes/actions/runs/51591331436) passed hardened execution, SQLite restore and desktop/mobile regressions. The checksum-verified archive reported one HIGH, zero CRITICAL and zero secret or layer findings. All 31 local tests passed with pypdf 7.2.0.

[Alpine verification](https://github.com/Luvish6/CLEO-Notes/actions/runs/51597786341) checked out a1ae65d with pypdf 7.2.0. The verified archive reported zero HIGH, CRITICAL, secret and layer findings, six MEDIUM and one LOW. Hardened execution, SQLite restore, desktop/mobile React and Classic, PDF and offline checks passed. The image measured 115112441 bytes, 4.15 seconds to HTTPS readiness and 37.6 MiB after smoke.

Hosted rehearsal passed verify-full TLS, RLS, concurrent token refresh, invalid token denial, private PDF checksum and cross-account rejection, interrupted upload cleanup, production-mode login and offline replay. Both fixture runs removed their synthetic accounts. Email flows and hosted restore remain pending. Render returned HTTP 502 with x-render-routing no-deploy.
