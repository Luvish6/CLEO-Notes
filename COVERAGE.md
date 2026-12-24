# Requirements coverage

| Area | Current implementation | Open work |
| --- | --- | --- |
| Account | Email/password, private sessions, starter prompts, deletion | Google, verification, recovery, richer profile and onboarding |
| Frontend | Responsive Next.js and Classic workspaces with keyboard shortcuts, skeletons and themes. Edge and targeted axe checks cover desktop and mobile entry points. | Screen-reader testing and broader accessibility coverage |
| Books | Create, edit, archive, pin, list/grid, move items, progress, brief, and travel destination covers | Uploaded cover art and sections |
| Capture | URL and file deduplication, text/photo/PDF, page-level PDF citations, local screenshot OCR adapter, manual captions/transcripts, public website article/metadata, guarded thumbnails, queue status and retry | More complex sites and CDN thumbnails, live OCR accuracy, scanned PDF OCR/audio |
| Platforms | YouTube public oEmbed and authorized caption import, Instagram authorized caption, LinkedIn authorized public post | Live credential verification, automatic OAuth enrollment and broader LinkedIn URL forms |
| Search | Keyword search, filters, concept vectors and optional Ollama embeddings, related and near-duplicate saves | Expanded multilingual vocabulary, scalable vector index |
| Intelligence | Source-labelled extracts and takeaways, automatic tags, book suggestions, optional model synthesis and RAG with server-validated citation IDs | Provider live tests, quality evaluation and token/cost accounting |
| Productivity | Configurable review intervals, task priorities and deadlines, exact-date suggestions, Daily Focus, Smart Inbox book suggestions and extractive Book Brief | Calendar, digest and deeper model-generated briefs |
| Portability | JSON metadata/text, Markdown, print to PDF | Attachment-inclusive archive, revocable sharing and imports |
| Travel Books | Destinations, cited suggestions with review and rejection, manual places, categories, visits and rating, Leaflet/OSM pins, ordered multiday itineraries | Automatic geocoding and route optimization |
| Offline and extension | Account-scoped IndexedDB queue with four states, receipt-based synchronization, retry and edit recovery, cached capture page, and Chromium MV3 popup | Offline library browsing, background sync while the app is closed, and extension store publication |
| v1.1 and extras | Authorized transcripts, scoped recommendations, PDF intelligence, flashcards and source-grounded quizzes with progress | Voice, Claim Check, knowledge graph and link health |
| Delivery | Default SQLite, opt-in Supabase, and a verified Linux image. Exact-image SQLite HTTPS, browser, restore and rollback checks passed. | Image vulnerability triage, hosted Supabase container/restore, private staging network, and separately approved cutover |

## Premium UI, Stage 1

- Local Edge coverage includes React and Classic desktop and mobile flows, private PDF upload and download, Travel Book, and offline replay with deduplication and account switching.
- Focused dashboard checks cover desktop and mobile in light and dark, keyboard book opening, drawer Escape and focus return, reduced motion, and horizontal overflow.

- The local review launch exercised the Chrome desktop dashboard, sidebar, four synthetic book covers, both themes, and opening Placement Prep from its cover.
- The Stage 1 refinement covers the smaller responsive shelf, reading progress, Continue reading, keyboard opening, reduced motion, and drawer focus return. Continue reading uses saved item status within the active account and requires no history storage.

## Premium UI, Stage 2

- The React knowledge workspace covers both result layouts, filtering, favorite and reading-state updates, Inbox filing, book progress, keyword and semantic search, and source previews. Classic uses the same API and keeps its existing interface.
- The reader covers note editing, extracted PDF text, page-numbered citations from Ask Your Book and Study practice, and private original downloads. Research history lasts for the current view. The local browser suite exercises extractive retrieval.

## Premium UI, Stage 3

- Study practice covers flashcard reveal, quiz feedback, session results, saved totals, and source links. Daily Review shows real due and upcoming sources, completion, and priority tasks. The review intervals apply to saved sources. Study cards use the existing practice totals.
- Tasks cover completion and priority filters, overdue dates, and completion updates. Travel covers category filtering, journal notes, visits, rating, map references, and itinerary ordering with the existing account-scoped APIs.

## Premium UI, Stage 4

- React covers sign-in and registration validation, password visibility, optional onboarding, first book and source capture, and keyboard navigation in the mobile drawer. The tour leaves new accounts empty until a user creates or saves something.
- Settings covers browser theme, review intervals, integration status, private JSON export, sign-out, and account deletion. Capabilities include only availability flags and the configured answer mode. Provider configuration and credentials stay on the server.
