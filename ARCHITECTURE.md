# Architecture

React UI uses a hash-based router and shared CRUD/Markdown component model. Modern entry: TypeScript, React 18, Vite and Motion. Compatibility entry: locally installed React UMD, CSS animation and Python-rendered Markdown. FastAPI handles same-origin HTTP and cookie authentication. SQLAlchemy 2 engine supplies SQLite DBAPI connections; explicit parameterized SQL enables FTS5 and SQLite backup. Alembic revision `0001_initial` creates tables and triggers; startup seeds configurable categories and checks interrupted imports. SQLite uses foreign keys, WAL, busy timeout and transactional writes. UTC timestamps, IANA-configurable analytics time zone.

```mermaid
erDiagram
  ADMIN ||--o{ SESSIONS : authenticates
  CATEGORIES ||--o{ CATEGORIES : contains
  CATEGORIES ||--o{ ENTRIES : classifies
  ENTRIES ||--o{ REVISIONS : versions
  ENTRIES ||--o| REVIEWS : schedules
  ENTRIES ||--o{ REVIEW_LOGS : feedback
  FILES ||--o{ IMPORTS : source
  PRACTICE ||--o{ ENTRIES : references_in_ordered_JSON
  CATEGORIES ||--o{ STUDY : groups
  ENTRIES ||--o{ ENTRIES : goal_parent_in_validated_JSON
```

Entries use a discriminated `kind` with common columns for Markdown body, category, tags, visibility, publication, revision history, and JSON for domain-specific fields. Personal notes/private metadata are separated and excluded from public responses. Public lists/detail/search require both published+public and an enabled module. Attachments are private and addressed by content hash; no static exposure. FTS5 trigram indexes title/body/tags; short tokens use parameterized `instr`, private search may match private metadata. Session tokens are hashed; CSRF per session; Argon2id passwords, login rate limiting, no default secrets. No CORS wildcard. Markdown raw HTML disabled and external image resources blocked. Backup uses SQLite online backup and a versioned ZIP; restoration is offline and validates contents before replacement.

## Known architectural gaps

Domain extra fields are partially structured; many-to-many tags and interview links are not normalized. The current single thread OCR worker is a compatibility implementation, not the requested separate worker process. Future migration to PostgreSQL needs a search adapter and replacement of SQLite-specific FTS5/backup. Public response uses an explicit whitelist dictionary rather than separate Pydantic response types. Security review is not complete and the service is intentionally local-only.
