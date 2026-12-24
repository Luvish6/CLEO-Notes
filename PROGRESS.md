# Progress

## Existing MVP

The original eight-page PDF remains intact. Existing auth, books, inbox, capture, search, review, tasks and export retain their API and SQLite records.

## Continuation milestones

1. Frontend upgraded in place with a reading-room palette, cover colors and custom icons, thumbnail cards, keyboard shortcuts, loading states and source-aware insights. The optional Next.js Pages Router export migrates the typed shell and homepage bookshelf using Tailwind and a shadcn-style skeleton. Both entry points share the same account, API and remaining client workflows.
2. Extraction adds public HTTPS article text and same-origin thumbnails, YouTube oEmbed metadata, failed-job retry and authenticated processing status. YouTube caption, Instagram caption and LinkedIn post imports use the signed-in user's one-time platform credential. The integration verifies that returned material matches the saved item. Manual source input still works.
3. Intelligence adds concept search, optional Ollama embeddings and model analysis, gated hosted Chat Completions, source excerpts and RAG, item takeaways, automatic tags, related/possible duplicate saves, book suggestions, proposed deadlines and extractive book briefs. Model adapters are tested with mocks. The default profile uses local extractive logic.
4. Versioned SQLite migrations extend existing rows. PostgreSQL/RLS and private object storage staging SQL plus a cutover plan are in MIGRATION.md. No hosted migration has run.

## Resume here

Use TEST_REPORT.md for the latest executed checks. Port the book page and capture dialogs next while keeping both entry points available. Run live provider tests only when a local Ollama model or appropriately scoped platform credentials are available. Rehearse Supabase RLS and object migration on a disposable instance before cutover. Then prioritize PDF/OCR and study tools ahead of offline storage and browser extension work.


## CLEO Notes migration

Baseline bbe9736 was pushed to the empty official repository after staged-file checks. The React migration is on feat/cleo-next-workspace. The root selects the built React workspace and Classic remains available at /classic/. Existing SQLite records and API payloads are preserved. Feature parity and screenshots are tracked in TEST_REPORT.md.

Document capture adds private PDF downloads, account-scoped file hashes, searchable extraction, page citations and an optional Tesseract OCR workflow. A live Tesseract installation is still needed for accuracy checks.

Study practice adds extractive multiple-choice and flashcard flows with cited evidence and private progress. Daily Focus, editable task priorities, review intervals and direct Smart Inbox book suggestions extend local productivity.

Travel Books adds a destination workspace, source-cited place suggestions, manual entry and corrections, private places, OpenStreetMap-backed Leaflet mapping, ratings and visited status, and an itinerary with persisted day and stop order. OpenStreetMap node links supply provider-verified coordinates. User-checked marker links are labeled separately. The planner never guesses coordinates.

Offline Capture adds an IndexedDB queue, an offline-ready capture page, account-aware sync and a Chromium MV3 extension. The loopback extension hands drafts to the authenticated app page without reading or storing session credentials. SQLite migration 008 adds opaque account scopes and idempotency receipts.

Implemented loopback migration tooling and rehearsed synthetic data against disposable native PostgreSQL 16.16. Two-account RLS, import, reconciliation, retries, and rollback passed. The full Supabase gateway harness is prepared. Run it on a disposable Docker-backed stack next to verify GoTrue, PostgREST, and private Storage over HTTP before designing the runtime cutover.

On 2026-12-09 the HTTP harness passed local preflight after a Windows fixture cleanup fix. The live rehearsal remains blocked until an authorized disposable stack is available. SQLite remains the default.

The 2026-12-09 release review fixed the React account button's accessible name and added a browser regression assertion. TEST_REPORT.md records the local checks and remaining risks. MIGRATION.md tracks release packaging, backup, rollback and the separate Supabase cutover gate.

The existing HTTP harness now has an opt-in hosted mode and an offline credential check. A disposable cloud project is available. Fill in the local credential template and obtain approval before running the rehearsal.

On 2026-12-10 the authorized hosted preflight verified both API keys and an empty Auth user list. The Session pooler rejected the database password. Resume after correcting the disposable project's DSN. SQLite regressions passed.

The corrected DSN and hosted rehearsal passed. The committed fixture resumed after the Data API checkpoint, and the five-minute Auth token was rejected after natural expiry. All synthetic accounts, app rows and objects were removed. SQLite remains the default. Runtime adapters and cutover are separate work.

The opt-in Supabase runtime uses server-side Auth sessions, owner-scoped PostgreSQL queries, and verified private Storage downloads. The disposable project passed the hosted API workflows and storage recovery checks. Backend rollback reopened the unchanged synthetic SQLite database. No real data was moved.

The multi-stage release Dockerfile packages both frontends and both backends. The assembled native payload passed local staging, HTTPS, backup and browser checks. The exact image, its OS and layer audit, and private staging network verification await a Docker host.

The one-time GitHub Actions run built the exact Linux image and passed SQLite verification. The OS and dependency scan reported 56 high-severity findings and zero secrets. The workflow now propagates the scanner's failure. A new run requires authorization and should follow vulnerability triage.

The advisory inventory reproduced all 56 historical rows from the recorded base digest. The candidate Dockerfile requires the published Trixie fixes for six binaries and removes `mount`. A fresh Linux build and audit remain pending approval.

The approved hardened image run confirmed package versions, regressions and removal of 13 historical high findings. The scanner still blocks release on 43 high findings without a reported Trixie fix. The raw report is retained locally and in the run artifact.

## Premium UI, Stage 1

The React dashboard now leads with the bookshelf. Newsreader sets the editorial hierarchy and Manrope carries navigation and controls. Both fonts are bundled locally. Paper, ink and leaf tokens anchor the light and dark themes. Reusable jackets use book colors and original geometric artwork, with visible completion captions. The navigation rail becomes a keyboard-accessible drawer on mobile. Jacket motion and the 230 ms book-opening transition respect reduced motion.

Stage 1 covers the dashboard, shared navigation and bookshelf. The production release stays blocked on the 43 high image findings recorded above.

The Stage 1 React preview was rebuilt and opened locally in Chrome for visual review with the built-in synthetic demo and a separate SQLite database.

Stage 1 refinement reduces the greeting and jacket scale, adds woven covers and a hinged page-turn transition, and separates the shelf from the desk in both themes. Continue reading uses existing in-progress items from active books. Stage 2 awaits visual approval.

## Premium UI, Stage 2

The React knowledge workspace adds shared list and grid cards for Inbox, All Saved Items, and book contents. The search bar separates live keyword matching from semantic retrieval, with compact filters and item actions. Book interiors show a miniature cover and completion. The reader separates source text from editing and opens the exact cited excerpt when a question or study card points to a PDF page. Original PDFs remain private downloads.

Ask Your Book presents an in-page question history, independent searches within the selected scope, and source previews from the existing answer API. The interface identifies extractive and optional model-generated answers. Stage 3 awaits visual approval.

## Premium UI, Stage 3

The React study workspace adds a reduced-motion-aware flashcard flip, quiz feedback, round results, persisted study totals, and the account’s saved-source review intervals. Daily Review now pairs the actual review queue and library reading progress with open priority and deadline-driven tasks. Tasks have completion and priority filters. Travel Books add a trip index, category controls, journal notes, clearer visited and rating indicators, and day-by-day stop lists with the existing ordering controls. Visual approval is the next milestone.

## Premium UI, Stage 4

The React auth screen adds editorial styling, password visibility, inline validation, and explicit busy states. New accounts can take or skip a short tour, then create a book and save a first source using the existing forms. Settings groups appearance, integration status, saved-source review scheduling, and account/data controls. Final visual approval is pending.

## Stage 5A

UI and feature development are frozen. New photos and thumbnails use bounded decoding and re-encoding. Rejected request origins no longer consume rate-limit budget. The default Trixie image now has a hardened Compose profile and a three-candidate comparison workflow prepared for explicit approval. The existing production scan gate remains in force.

The approved one-time comparison completed at `036e113`. Alpine 3.25 was the only candidate to pass the audit, application regressions and container hardening checks. It is the recommended production base candidate. This comparison verified SQLite and left the hosted Supabase runtime and public-launch gates pending. [Comparison run](https://github.com/Luvish6/CLEO-Notes/actions/runs/50288208743)

## Production candidate

Pinned the measured Alpine base and added a single-runner final image gate. Added production email flows, host validation, persistent PostgreSQL request limits, capture quotas and a health endpoint. The hosted release still needs authorized infrastructure and end-to-end staging evidence.

The production candidate needs a fresh Alpine gate after the PDF dependency fix. The existing Render service awaits private staging and hosted verification.

The patched Alpine candidate a1ae65d passed the image gate. Private staging, hosted Supabase verification and release approval remain pending.

The rehearsal project now has the production request-limit migration and an owner-read Storage policy. The release awaits authenticated dashboard access, restricted staging, mail verification, and a hosted restore.
