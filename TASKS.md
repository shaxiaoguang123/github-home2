# Acceptance status — 2026-11-28

Status terms follow the task book. This is an implemented 0.1.0 baseline, not a completed full acceptance.

| Requirement | Status | Evidence / remaining work |
|---|---|---|
| Target repo and environment | Implemented; verified | github-home2 confirmed empty initially, main write permission. Local HTTP server, Python, SQLite, OCR available. |
| SQLAlchemy/Alembic/WAL/FTS | Implemented; verified | Actual SQLAlchemy engine, Alembic 0001 migration, WAL/FK, FTS5 trigram and short-term search. |
| Admin authentication/CSRF/rate limit | Implemented; verified for setup/logout/CSRF | Password reset CLI exists; password change/rate-limit exhaustion still needs test. |
| Public home/projects/blog | Partially implemented | React page and database-backed content; profile/resume, avatar, rich project cover and public reading enhancements pending. Browser blocked. |
| Markdown content | Partially implemented | Persistent raw Markdown, safe table/code rendering, split editor, revision and export; advanced editor, math/Mermaid/attachments, autosave pending. |
| Question taxonomy/CRUD | Implemented; verified API | Eight seeded trees; CRUD, move/merge, tags, duplicate, batch, soft deletion and revisions. UI still unverified. Advanced relations missing. |
| Practice / review / wrong / favorite | Partially implemented | Real sessions, draft restore, feedback, due dates, wrong/favorites tested. Py-FSRS unavailable locally; fallback explicitly labeled. Full filters/settings/history UI pending. |
| OCR import | Partially implemented | Native multi-page PDF, actual Chinese-English image/scanned PDF OCR, blocks/confidence, queue/cancel/retry, correction and transactional import APIs. Tesseract fallback, worker thread, not PaddleOCR, limited split/edit UI; browser unverified. |
| Algorithm and interview notes | Partially implemented | Real CRUD and Markdown fields; multiple normalized solutions, interview conversion/link actions pending. |
| Goals/plans/tasks and study timer | Partially implemented | Validated parent hierarchy, progress from task status, board and date-index UI, persisted timer; full calendar/recurrence/subtasks pending. |
| Dashboard/analytics | Partially implemented | Real metrics, heatmap and UTC/IANA grouping; full ECharts/chart suite/date filtering pending. |
| Public privacy / search | Implemented; verified API | Published+public+module allowlist, private API/files denied, private fields excluded. Guest browser context blocked; module home/about and public attachments pending. |
| Settings/files/admin | Partially implemented | Persistent site/theme/accent/module settings, file listing, private preview, audit/trash; advanced navigation/media/tag/data admin pending. |
| Backups / restore | Implemented; verified | Real DB+attachments ZIP; offline validated recovery retains original directory. Granular exports pending. |
| Responsive and Motion | Implemented but not verified | CSS responsive and modern Motion wrapper; no real browser visual/motion acceptance; advanced requested effects pending. |
| Frontend production build / modern dependencies | External condition blocked locally | npm DNS failure; GitHub CI configured. Offline React 16 syntax checked. |
| Automated HTTP tests | Implemented; verified | 9 tests in test_api.py; actual OCR, database and security. |
| Playwright / visual QA | External condition blocked | Chromium navigation rejected `ERR_BLOCKED_BY_ADMINISTRATOR`; no fabricated screenshots. CI configured. |
| Deployment docs and scripts | Implemented but full WSL setup unverified | bootstrap/start/dev/test/backup/restore/reset instructions. |
