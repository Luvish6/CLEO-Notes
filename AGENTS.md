# CLEO Notes

- Read PROGRESS.md, COVERAGE.md and TEST_REPORT.md. The original PDF is the primary product reference. Retrieve relevant pages and keep the file intact.
- Use Context7 MCP to verify unfamiliar library, framework and platform APIs before implementing them. Check tool availability, retrieve focused excerpts, and record any access failure. Use official documentation if Context7 is unavailable.
- Apply the installed frontend-design skill at `~/.agents/skills/frontend-design/SKILL.md` and relevant installed frontend plugins when creating, modifying or reviewing the frontend. Inspect running desktop and mobile renders. Verify both frontend entry points when changing shared UI.
- Keep the API and frontend same-origin. Preserve local SQLite, old API clients and user data during migrations. Exclude runtime data, dependency folders and build output from searches and source control.
- Scope every resource and cache to its account. Keep source provenance visible. Preserve manual fallbacks and never consume paid AI credits or deploy publicly without approval.
- Use incremental edits and focused tests. Update progress, coverage and the test report with executed results.

- Use the official repository at https://github.com/Luvish6/CLEO-Notes. Verify status and remote, keep main stable, use feature branches for major work, and push tested conventional commits after checking staged files for secrets and private data. Never force-push without approval.
- Use gstack plan-eng-review, review, and QA selectively at architecture, code, and browser milestones. Reserve ship for major releases. Use single-agent checks unless the user separately approves a multi-agent review.
