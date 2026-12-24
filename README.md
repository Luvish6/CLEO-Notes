# CLEO Notes

CLEO Notes is a private personal library for links, notes and screenshots. The local app includes starter books, Smart Inbox, search, a daily review, tasks, source-cited excerpt search and export. The sign-in screen offers a disposable seeded demo.

## Start on Windows

Install Python 3.12 or later and run these commands in PowerShell from the project folder.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.ps1
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). If script execution is restricted, run `.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000`.

SQLite is created under `data/`. Existing databases upgrade in place. Settings are process environment variables. See `.env.example` for defaults. No cloud or AI credentials are required.

## Next.js workspace

The Next.js workspace is the primary interface when its static build is present. It uses the same local login, database and API. Install Node.js 22+, then:

```powershell
npm --prefix frontend ci
npm --prefix frontend run build
.\start.ps1
```

Open [CLEO Notes](http://127.0.0.1:8000/). Build before starting or restart the server after building. The build-free workspace is available at [Classic](http://127.0.0.1:8000/classic/) and is the default when no build exists.

## Sources and AI

- Set `$env:LINK_NOTES_METADATA = '1'` before startup to queue public website and YouTube metadata. Item details show processing state. Refresh status or retry a failed job from the item. Metadata-only video saves have no transcript.
- Select **Import authorized source** on a supported item. YouTube accepts an access token with caption access and an optional caption track ID. Instagram requires an authorized professional-account media ID and access token. LinkedIn requires a feed-update URL with a share or ugcPost URN, a compatible API version, and an approved Posts API token. Those imports replace the item's text after the source has been matched. Tokens are request-only. Manual captions and transcripts remain available.
- **Search by meaning** uses offline concept vectors by default. **Item insights** shows takeaways, tags, matching books, related saves, possible duplicates and editable task suggestions. **Ask Your Book** quotes matching sources in default extractive mode.
- Optional local synthesis uses a model already installed in Ollama. Set `LINK_NOTES_AI_PROVIDER=ollama` and `LINK_NOTES_AI_MODEL` to its name. Also set `LINK_NOTES_OLLAMA_EMBED_MODEL` for embeddings. Ollama must listen on loopback port 11434. Provider errors fall back to local extracts.
- Hosted synthesis requires `LINK_NOTES_AI_PROVIDER=hosted`, explicit `LINK_NOTES_HOSTED_AI_APPROVED=1`, an HTTPS Chat Completions endpoint in `LINK_NOTES_HOSTED_AI_URL`, and an approved model and key. This mode sends the relevant source text to the configured endpoint. Keep credentials in your environment.

## Documents and screenshots

The React capture dialog accepts PDFs up to 5 MB and 60 pages. CLEO Notes indexes up to 30,000 characters per PDF, deduplicates files per account, and cites the matching PDF page in Ask Your Book. Scanned PDFs may have no extractable text.

For screenshot OCR, install Tesseract with English language data and put it on PATH. Set `LINK_NOTES_TESSERACT` to the executable path if needed. Open a saved screenshot and choose **Extract screenshot text**. OCR runs locally.

## Study and daily planning

Open a book and select **Study practice** for fill-in-the-blank quizzes and flashcards based on saved passages, with source explanations and progress. Quiz questions appear when the book has enough text to generate choices. Daily Focus shows open tasks that are due or high priority. Settings can change future review intervals. An item already scheduled keeps its due date until its next review action.

## Travel Books

Create a book, check **Travel Book**, and enter its destination. Use **Saved sources** to add articles, links or notes, then **Scan saved sources** in the planner. Suggestions quote the saved passage and link to the item and its original URL when available. Review, rename, recategorize or reject them. You can also add places directly, add notes and ratings, and mark visits.

For a map pin, paste an OpenStreetMap node URL or a share link created with a marker and confirm that it points to the place. A plain map viewport does not identify a place. Saved places without a map reference can still appear in the itinerary. The **Map** tab loads live OpenStreetMap tiles on demand. CLEO Notes does not send note text or book titles to the map provider. [OpenStreetMap tile policy](https://operations.osmfoundation.org/policies/tiles/)

On **Itinerary**, select a day, add saved places, and use the arrow buttons to change visit order. Select a different day to move a stop there. A place can be visited on more than one day. The planner does not estimate travel times or optimize routes.

## Offline capture

Sign in with the server reachable and open **Offline capture** from the React sidebar. This prepares the capture page for offline use. You can return directly to `http://127.0.0.1:8000/capture/` while offline. The queue accepts URLs, notes, and pasted text. Photos and PDFs use the regular online capture form.

A capture appears as **Pending**, **Syncing**, **Synced**, or **Failed**. Keep CLEO Notes or its capture tab open when connectivity returns to sync automatically. Failed captures keep their text and can be edited or retried. Sign back in to the original account to resume its queue. The queue is local to this browser profile. Browser storage deletion or profile removal erases it, so sync important captures before deleting an account or clearing site data.

## Microsoft Edge and Chrome extension

1. Start CLEO Notes on the default address `http://127.0.0.1:8000`, sign in, and open **Offline capture** once.
2. In Edge open `edge://extensions`. In Chrome open `chrome://extensions`. Turn on **Developer mode**, choose **Load unpacked**, and select this repository's `extension` folder. [Edge instructions](https://learn.microsoft.com/microsoft-edge/extensions-chromium/getting-started/extension-sideloading) · [Chrome instructions](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world)
3. Open **CLEO Notes Capture** from the extensions menu. Choose **Use current page**, **Use selected text**, or enter a URL or note. Review the title, source URL, notes, and book, then choose **Save capture**. **Connect to library** opens the local capture tab if needed.

The extension hands drafts to the capture page through a loopback-only bridge. It can queue offline after the page and account are prepared. Its success message means the browser stored the capture. Check the queue for server confirmation. Selection access runs only after clicking **Use selected text** and excludes editable fields. Browser-internal pages may block selection access. The browser keeps queue content in the local profile, and signing out locks that account’s queue until you sign in again.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check static/app.js
```

For the optional browser test, install Playwright and Chromium, then run `python tests/run_browser.py` to start a disposable server and database automatically. Set `LINK_NOTES_PLAYWRIGHT` to a Playwright module path, `LINK_NOTES_BROWSER` to an installed Chromium executable, or `LINK_NOTES_TEST_URL` to an alternate test server. Set `LINK_NOTES_TEST_PREVIEW=1` to cover /preview/ after building it. The browser runner uses a disposable database.

For unpacked extension QA in Edge, run the browser runner with `CLEO_TEST_EXTENSION=1`, an Edge executable in `LINK_NOTES_BROWSER`, and port 8000 free. It uses a temporary browser profile and a disposable database.

## Container

The Dockerfile and Compose configuration provide a single-worker local container with a persistent database volume. Run `docker compose up --build` and open the same loopback address. The container setup is supplied for local staging and has not been deployed. See SECURITY.md, MIGRATION.md and COVERAGE.md for the production gaps.

## Production candidate

The Dockerfile pins the Alpine 3.25 base tested in Stage 5A. Run local development with `docker compose up --build` or the SQLite setup above. Use a dedicated Supabase project for hosted staging and a separate production project. Keep the `link_notes` and `cleo_runtime` schemas outside the exposed Data API schemas. Apply the existing PostgreSQL and runtime migrations in order, including `migrations/runtime/002_production_limits.sql`, before enabling production mode.

Set `LINK_NOTES_BACKEND=supabase`, `LINK_NOTES_PUBLIC_ORIGIN=https://<service-host>`, `LINK_NOTES_ALLOWED_HOSTS=<service-host>`, and `LINK_NOTES_SECURE_COOKIE=1`. Provision the existing project URL, reference, public key, service key, session-pooler DSN, and PostgreSQL CA via protected server settings. Keep optional metadata and external AI features disabled. Route HTTPS through the host ingress with the original Host, an explicit body limit and a restrictive outbound policy permitting the Supabase API, database pooler and required DNS. Use `/healthz` for process readiness and check authenticated library access separately. Preserve the read-only root, non-root user and temporary mount in Compose.

Enable Confirm email and configure a verified custom SMTP sender in Supabase. Set Site URL and the redirect allowlist to the exact staging or production origin. Configure the signup and recovery templates to link to `{{ .SiteURL }}/static/account-access.html#token_hash={{ .TokenHash }}&type=email` and the same path with `type=recovery`, respectively. Confirm both links with synthetic accounts. Fragment tokens are submitted only after the user acts on the page.

Before exposure, verify hosted RLS, cross-account private object reads, PDF and offline capture, both email flows and a restore into an isolated project. Keep backups of the database and private Storage objects together, test restored checksums, and roll back to the last approved image digest. Coordinate schema compatibility and take a backup before migrations. The production demo endpoint is disabled. Existing demo accounts require an inventory and explicit retention decisions before deletion.
