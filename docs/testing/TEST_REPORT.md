# Actual test report — 2026-11-28

Environment: Python 3.13.5, Linux cloud container, SQLite FTS5/trigram, FastAPI/Uvicorn, Tesseract 5.5.0 chi_sim+eng. Chromium 144.0.7559.96. No production or private data; test fixture database and PDFs/images generated in temporary directories.

- `python -m py_compile backend/main.py backend/schema.py` — passed.
- `node --check frontend/src/app.js` — passed after correcting component nesting.
- `python -m pytest -q -s tests/test_api.py` — see actual output below.
- `python tests/smoke.py` — real service started, Chromium launched, first navigation failed `Page.goto: net::ERR_BLOCKED_BY_ADMINISTRATOR at http://127.0.0.1:8766/`. No browser-flow or screenshot success claimed. No security policies were modified.
- `git ls-remote` and `curl registry.npmjs.org` failed DNS; npm dependencies and production build not validated in local runtime. CI configured separately.

### API/actual OCR run

```
....Actual OCR mixed.png '1. 什么 是 RAII ?\nAnswer: C++ 资源 管理'
Actual OCR scan.pdf '1. 什么 是 RAII ?\nAnswer: C++ 资源 管理'
..1000 synthetic questions, 100-result HTTP FTS query: 7.2 ms
...
9 passed in 4.45s
```

Scope: actual HTTP requests, admin setup/session, invalid origin and CSRF, category cycle, full text + short Chinese and C++ search, revision restore/export, soft deletion, public/private response/module gating, Markdown HTML/image suppression, practice draft/feedback/double-submit, wrong/favorite, real multi-page native PDF, real scanned/image OCR with mixed Chinese/English and bounding boxes/confidence, duplicate guard, file authorization, task hierarchy/progress, timer, backup and isolated restore, 1,000 synthetic questions FTS query, batch/category merge, logout. These are integration checks, not full security or original A–K browser acceptance.
