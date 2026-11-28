# Margin / 边记 — Personal Knowledge & Interview Workspace

> A local-first, single-admin personal knowledge and interview-learning system. Repository: `shaxiaoguang123/github-home2`. Version 0.1.0; working implementation, **not full task-book acceptance**. See [TASKS.md](TASKS.md) and [test report](docs/testing/TEST_REPORT.md).

## WSL2 / Ubuntu local setup

Requirements: Python 3.10+ (3.12 recommended), Node.js 22 LTS, SQLite with FTS5/trigram, Tesseract with Chinese + English. Initial installation needs internet. No cloud API or GPU is required.

```bash
sudo apt update
sudo apt install -y python3 python3-venv tesseract-ocr tesseract-ocr-chi-sim fonts-noto-cjk
 git clone https://github.com/shaxiaoguang123/github-home2.git
cd github-home2
bash scripts/bootstrap.sh
bash scripts/start.sh
```

Open `http://127.0.0.1:8000`, click 工作台, initialize the unique administrator. No hard-coded default password. The server binds to loopback. All core data are in `data/workspace.sqlite3` and `data/uploads/`. **Never commit these files.** Set `PORT` or `WORKSPACE_DATA` to override local defaults. Stop with Ctrl+C.

For development: `bash scripts/dev.sh` (Vite :5173, FastAPI :8000). Build: `npm --prefix frontend run build`. The production backend serves the Vite `dist` directory. For a pre-provisioned offline environment with locally available React UMD assets, `bash scripts/offline-assets.sh` then `bash scripts/start.sh` enables the compatibility UI (not the modern Motion build). The React 16 compatibility mode was used to check JS syntax locally, not browser acceptance.

## Daily use

- Create Markdown notes, projects, blog posts, interview questions, algorithm and interview records. Visibility defaults to private; publishing also requires the module to be enabled in settings. Public APIs expose only whitelisted fields.
- In 八股知识库 choose a category and create questions, answer fields, notes and tags. In 主动回忆 create an ordered/random/review session; reveal the answer and self-rate. With `fsrs` installed the actual Py-FSRS API is used; the deterministic compatibility scheduler explicitly reports `fallback` when unavailable.
- In 资料导入 upload PDF/PNG/JPG/WebP/TXT/MD. Native PDF text is used when present; otherwise Tesseract `chi_sim+eng` recognizes raster pages. Correct text, split drafts, review category/tags, confirm. Originals and OCR blocks stay private. The queue has one worker thread and records persistent status; cancel prevents a result from being committed but may wait for the currently running OCR call.
- Create goals, plans and tasks; link an upper-level goal; task completion determines progress. Use board (drag and button fallback), date index and list. Start/pause/resume/stop the study timer; dashboard uses database records, not static metrics.
- Ctrl/Command+K opens search. Adjust public modules, accent and motion in settings.

## Backup and restore

Download the authenticated backup from settings. It contains private material and must be stored securely. Stop all application processes before restoring:

```bash
.venv/bin/python scripts/restore.py /path/to/margin-backup.zip --data data --confirm
```

The restore validates archive paths, manifest, schema, database integrity, foreign keys and attachment hashes, invalidates sessions, and retains the existing directory as `data.before-restore-*`. Reset administrator offline with `.venv/bin/python scripts/reset_admin.py` (interactive hidden password prompt).

## Verification

```bash
bash scripts/test.sh
# Browser test requires a permitted browser runtime:
.venv/bin/python -m playwright install chromium
BROWSER_TEST=1 bash scripts/test.sh
```

Local environment actually ran HTTP integration tests, SQLite/Alembic, actual Tesseract OCR for generated synthetic images/scanned PDF, 1,000 synthetic question search, backup/restore. Browser navigation was blocked by the managed Chromium policy; browser and modern npm/Vite build acceptance are still pending. GitHub Actions is configured for them. See [architecture](ARCHITECTURE.md), [design](DESIGN.md), [motion](MOTION.md), and [status](TASKS.md). Do not deploy publicly before independent security and browser verification.
