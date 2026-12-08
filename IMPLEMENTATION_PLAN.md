# Implementation plan

1. Foundation: preserve the eight-page PRD, establish a same-origin API and versioned relational storage.
2. MVP: private accounts, books, inbox, URL deduplication, background metadata, notes, photos, search and a responsive dashboard.
3. Intelligence: start with source-labelled extractive summaries and citations. Add configurable model providers, authorised transcripts, OCR and embeddings after MVP verification.
4. Productivity and advanced: reminders, tasks, sharing and exports, then maps, quizzes, claim comparison, voice and capture integrations.
5. Production: hosted identity, PostgreSQL/RLS, object storage, accessibility, security and deployment validation.

Acceptance is tracked in PROGRESS.md and TEST_REPORT.md. Local implementation uses FastAPI, SQLite and a build-free ES module frontend to keep the no-credentials path reproducible.
