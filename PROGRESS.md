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
