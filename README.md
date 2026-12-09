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

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check static/app.js
```

For the optional browser test, install Playwright and Chromium, then run `python tests/run_browser.py` to start a disposable server and database automatically. Set `LINK_NOTES_PLAYWRIGHT` to a Playwright module path, `LINK_NOTES_BROWSER` to an installed Chromium executable, or `LINK_NOTES_TEST_URL` to an alternate test server. Set `LINK_NOTES_TEST_PREVIEW=1` to cover /preview/ after building it. The browser runner uses a disposable database.

## Container

The Dockerfile and Compose configuration provide a single-worker local container with a persistent database volume. Run `docker compose up --build` and open the same loopback address. The container setup is supplied for local staging and has not been deployed. See SECURITY.md, MIGRATION.md and COVERAGE.md for the production gaps.
