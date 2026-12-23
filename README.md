# 💎 Crystal Material Sample Management System & 晶体材料样品管理系统

[简体中文](README_zh.md)

A local web application designed to manage all information regarding samples obtained from crystal growth experiments.

## Screenshots

Screenshots from a local instance using illustrative demo data.

### Sample Overview

Full-screen sample list with search, status indicators, and measurement badges (Chinese UI).

![Sample overview showing six demo samples with status indicators and measurement badges](docs/screenshots/sample-overview-zh.jpg)

### Element Ratios & Mass Calculation

Enter molar ratios and a reference element's mass to calculate the required masses of the other elements.

![Mass calculator showing Fe and Se molar ratios, molar masses, and calculated weighing masses](docs/screenshots/mass-calculation-en.jpg)

### AI Assistant with Confirmation

The assistant searches saved text, reads multiple exact sample IDs for comparison, and interprets saved sample images or images uploaded/pasted into chat when the chat model supports vision. Chat images persist with shared history and are included in backups. A conversation can be deleted after confirmation, removing its messages, operation cards and chat uploads for all signed-in devices while keeping saved samples and sample attachments. It can prepare up to 10 creates or updates together, showing a separate confirmation and undo card for each sample. On phones and tablets it opens from the bottom of the screen.

![Desktop AI assistant with a before-and-after sintering schedule confirmation card](docs/screenshots/ai-assistant-desktop.jpg)

[View the phone layout](docs/screenshots/ai-assistant-mobile.jpg).

## Features

- **AI Sample Assistant** — A right-hand desktop panel and a floating bottom drawer on phones/tablets. Server-stored conversations support new chats, history switching, refresh recovery and continuation across signed-in devices with shared history. Search saved samples, prepare new records, or propose changes to growth procedures, sintering schedules, element ratios and masses. Every create/update shows a before/after confirmation card and requires an explicit click before saving. Each save can be undone within 30 minutes after another confirmation; later edits or attachments protect new records from removal. Uses separate `AI_CHAT_*` configuration and a [sample-operation skill](ai_skills/sample-management.md); the model must support tool calling. See the [assistant guide](docs/ai-assistant.md) for data scope and confirmation behavior.
- **External write proposals** — Set a separate `READ_WRITE_API_TOKEN` to grant read access and allow `POST /api/proposals`. Send up to ten sample changes, or one journal proposal when family journals are available. HTTP 202 returns a relative `review_url` pointing to the submitted batch in one pinned external review conversation. A signed-in operator must confirm each card before any data changes. The token cannot confirm, undo, or delete. Disabled by default. See [request examples](docs/ai-assistant.md#外部程序提交写入方案) and the standalone [external Agent Skill](skills/crystal-manager/SKILL.md) (for Codex, Claude Code, Antigravity, etc.; includes API limits, examples, and a zero-dependency Python CLI, separate from the built-in web assistant prompt in `ai_skills/sample-management.md`).
- **External Read Access** — A separate `READ_ONLY_API_TOKEN` lets external AI tools or scripts search samples, read their details, and download original sample attachments such as `.dat` files. Access is disabled by default. See the [configuration and request examples](docs/ai-assistant.md#外部程序只读访问), or connect external AI agents via the [external Agent Skill](skills/crystal-manager/SKILL.md).
- **Sample Management** — Create, view, edit, delete, search, and manually sort samples via drag-and-drop.
- **Classification** — Choose a family and optionally enter one parent compound per sample. For example, PrB₄ and TmB₄ can share an RB₄ journal. Click **Use target** to copy the target explicitly. Copies inherit the family, parent and dopants and clear tags. Doping stays unknown until you select Undoped or enter elements. A family with a recorded parent gains a parent filter, including Unspecified for older samples. When no dopant elements are recorded, expand the doping status filter to see undoped and unclassified samples. Filtering disables drag sorting.
- **Manage parents** — In family management, select a family and review the affected sample counts before renaming or merging parents. Other families are unaffected. If membership changes while you review, confirm the new scope again.
- **Sintering status** — With a start time and duration, pending and growing samples follow the configured local clock. The status moves from pending to growing at the start and to completed at the end. Manual success, failure and completion take precedence. Select Pending to resume tracking. Status is calculated on read and checked every 15 seconds in the browser.
- **Basic Info** — Sample ID, Target Product, Actual Product, Growth Method, Status (Success/Fail/Pending/Growing/Completed), Unique Measurements (Electric/Magnetic/Specific heat), Growth Process & Sintering Time Tracking, Results, Notes. List cards show the method to the right of the target and actual product on a separate line below. The method input sits to the left of the sintering times. Copying preserves the method and clears actual product. Both fields support search, Word/CSV/PPTX export, confirmed AI changes and database backups.
- **Enhanced Navigation & UX** — One-click fast previous/next navigation, auto-resizing textareas, intelligent anti-scroll during saves, and smart duplication that preserves custom reference elements.
- **Mass Calculation** — Intuitive display of current context (ID/Product); input element molar ratios + mass of one reference element to automatically calculate the required mass for other elements.
- **Language-Specific Export (Word / CSV / PPTX)** — Export individual bilingual sample reports to Microsoft Word (`.docx`, named by Sample ID, target product, and status) or batch-export samples to CSV or PPTX (browser batch downloads use `samples_export_<lang>_<date>.csv`/`.pptx`; server responses use timestamped `samples_export_*.csv`/`.pptx`). Word uses the `lang` parameter to pick the matching saved fields (`zh` → `growth_process` / `results`, `en` → `growth_process_en` / `results_en`) without cross-language fallback. Total CSV/PPTX exports open a sample-selection dialog using the default date-sorted sample list, pre-selecting samples matching the current family, parent, and dopant filters while keeping selections across filter changes; generated CSV/PPTX files output in exact reverse of that default date-sorted order (not inheriting manual drag order or the input order of `sample_ids`). CSV keeps the first seven columns in order, appends `Family`, `Dopants`, `Tags`, and `Parent Compound` after Actual Product, and neutralizes spreadsheet formula injection. Word and PPTX display `Parent Compound` only when filled; PPTX starts with an overview table (Sample ID, Target Sample, Status) followed by one color-coded slide per sample showing results, growth process, growth method, and actual product. Element ratios appear on the first line of Growth Process; Growth Method and Actual Product keep their saved text in both languages. `GET` export routes continue exporting all samples for backward compatibility; selected exports use `POST` with a JSON `sample_ids` list. Unsaved drafts are excluded.
- **Photos & XRD** — Multiple photo/XRD image uploads (supports camera capture), automatic lazy-loaded thumbnails, zoom preview, and original-filename downloads (including direct download buttons on image cards). XRD/EDX statuses adjust automatically on upload. PDFs and other non-image attachments download for viewing in a local application. Word export centers images cleanly and omits filenames for physical photos.
- **EDX Analysis** — Upload EDX spectrum images (auto-generates thumbnails) → uses Vision API to automatically recognize INCA-style elemental composition, with manual reordering support for EDX data cards and preservation of existing results on recognition failure.
- **Data & Other Files** — Upload/download `.dat/.csv/.txt/.pdf` and any other ad-hoc attachment files with reliable strict original filename retention.
- **Microsoft To Do Integration** — Bind your Microsoft account (requires an active login session and session-bound OAuth `state`) to automatically sync sintering end times to To Do for cross-device reminders, with explicit disconnect/reset support.
- **Global Timezone Configuration** — Independent timezone setting decoupled from server location to ensure consistent time synchronization between frontend and database.
- **Bilingual & Responsive UI** — Seamless dynamic i18n switching (EN/ZH); deep layout and touch optimizations for mobile and tablet, plus a widescreen fullscreen mode.
- **Bilingual Results & Growth Process with Manual Translation** — Chinese and English results are stored separately (`results` / `results_en`), and growth processes are stored separately (`growth_process` / `growth_process_en`). Legacy Chinese growth text is preserved during migration; the new English field starts empty and is not batch-translated. The Chinese UI shows the `en to cn` button and the English UI shows `cn to en` for both sections. Translation uses `POST /api/results/translate`, directly reusing the same OpenAI-compatible API, client, and configuration as EDX image recognition. It updates only the current form draft; use manual save by clicking Save/保存, with no auto-save to the database. Copying a sample preserves both growth-process fields while results remain cleared.
- **Security & Production Deployment** — Startup rejects blank or example `LOGIN_PASSWORD` values (use a strong private password) and requires an independent `SECRET_KEY` of at least 32 characters not reused with `LOGIN_PASSWORD`, API tokens, or external client secrets; enforces 12-hour `HttpOnly`/`SameSite=Lax` sessions (`SESSION_COOKIE_SECURE` for HTTPS), CSRF protection on browser write endpoints (requires `X-Crystal-Request: 1`, and validates `Sec-Fetch-Site: same-origin` when present), strict raster-only inline attachment previews with `nosniff` and sandboxed CSP, sanitized filenames and redacted server error logs, single-process Waitress production mode (`python app.py --production`) with opt-in `TRUSTED_PROXY` and graceful backup shutdown, and `0700`/`0600` private backup permissions on POSIX. See the [production deployment guide](docs/deployment.md).
- **Auto Backup** — Complete database snapshots include samples, family journals (versions and images), chat history, and action records. Daily incrementals track attachment additions, changes, and deletions; restoration applies a full baseline and its subsequent incremental chain with a CLI preview and confirmation.

## Family research journals

Select a family in the sidebar and open **Family journal**, or use the book icon beside a sample’s family. The summary counts every sample in that family. Parent and dopant filters narrow the list and both shortcut rows. Dopant counts reflect the selected parent. The journal, images and history remain shared across the family. Failed samples stay in the counts and the sample list. Each row starts with the latest six samples (four on phones), ordered by sintering start or creation time.

Edit up to 100,000 characters of Markdown. Use `[[H035]]` for a sample link, dollar signs for formulas and `- [ ]` for read-only tasks. Missing links appear disabled. Save explicitly. **Export MD** downloads the saved source. The AI assistant can read a saved journal and propose changes with a line diff. Review each card before saving. Undo is available for 30 minutes if the journal has not changed.

In Split view, **Sync scrolling** links the source and preview in both directions using headings, paragraphs and table rows. Turn it off to compare different sections. This preference is saved in the browser.

Use **Insert image** or paste into the Markdown editor to add independent journal illustrations. Preview them in Split or Preview, edit the alt text and save. Each save accepts up to eight new still PNG, JPEG or WebP images (12 MB and 12 megapixels each). Images are decoded, re-encoded and stored with the version in SQLite. Both full and incremental database snapshots include them. Removing a reference preserves older versions. Permanently deleting the journal removes its images too. Each incremental backup includes the entire database. Budget for its size times the number of retained snapshots. New databases reclaim free pages on journal deletion. Older databases with substantial unused space are compacted in the backup copy.

Image requests require a signed-in browser session. External API tokens and AI receive only the reference in Markdown. Remote images are not loaded. The MD download contains site-relative links, so viewing images requires access to the original site.

Compare a past version with the current text or restore it as a new version. Renaming moves the history. Merging appends the source text to the destination and keeps both histories. A concurrent edit or an oversized merge aborts the whole operation. Journals without samples remain in family management, where deleting one removes its entire history.

**Upgrade note.** Existing read-only tokens also grant access to the family index and current journal text, including families with no samples. Only signed-in web sessions can access version history. If you use an external chat provider, it receives the selected family name and any journal content requested by the assistant.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Backend | Python / Flask / Waitress (production WSGI) / Pillow / python-docx / python-pptx |
| Database | SQLite |
| Frontend | HTML / CSS / Vanilla JavaScript / markdown-it + KaTeX (bundled) |
| AI & Vision | OpenAI-compatible APIs (GPT-4o / Gemini, etc.) |

## Quick Start

### 1. Install Dependencies

Crystal Manager requires **Python 3.11 or later** and **Pillow 13.0.0 or later**. If upgrading from Python 3.10 or earlier, [create a new virtual environment before switching the service](docs/deployment.md#english).

```bash
python -m pip install -r requirements.txt
```

### 2. Create Configuration

Copy `config.py.example` to `config.py` and enter your own password and API Key:

```bash
cp config.py.example config.py
```

Then edit `config.py`:

Before starting or upgrading, set a private login password and generate `SECRET_KEY` once with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Store it privately in `config.py` and keep it consistent across restarts. Startup rejects blank or example credentials, signing keys shorter than 32 characters, or signing keys reused with `LOGIN_PASSWORD`, API tokens, or external client secrets. Rotating `SECRET_KEY` invalidates existing sessions, pending confirmations, and undo links. Never commit `config.py`.

```python
LOGIN_PASSWORD = ""                            # Login password
SECRET_KEY = ""                                # Independent random signing key (>= 32 chars)
APP_PORT = 5000                                # Server port
APP_HOST = "127.0.0.1"                         # Loopback by default; place behind HTTPS proxy
APP_THREADS = 16                               # Waitress worker threads in --production mode
TRUSTED_PROXY = None                           # Set fixed IP only behind a trusted single reverse proxy
SESSION_COOKIE_SECURE = False                  # Set True on HTTPS deployments
TIMEZONE_OFFSET_HOURS = 8                      # Timezone offset (e.g. 8 for CST)

READ_ONLY_API_TOKEN = ""                       # Optional external read-only Bearer token
READ_WRITE_API_TOKEN = ""                      # Optional external read/proposal Bearer token

OPENAI_API_KEY = "sk-your-api-key"              # API Key for EDX recognition and manual translation
OPENAI_BASE_URL = "https://api.openai.com/v1/"  # Reverse proxy / base URL
OPENAI_MODEL = "gpt-4o"                         # Model name

AI_CHAT_API_KEY = "sk-your-chat-api-key"         # Separate API Key for the chat assistant
AI_CHAT_BASE_URL = "https://api.openai.com/v1/" # Chat base URL
AI_CHAT_MODEL = "gpt-4o"                        # Chat model with tool calling support
```

Existing deployments: add all three `AI_CHAT_*` settings to `config.py` and restart the Python process to use the assistant.

### 3. Run the App

```bash
python app.py
```

The default bind address is now loopback. For production use `python app.py --production` behind HTTPS. Review [deployment and backups](docs/deployment.md) before upgrading a LAN installation.

Visit http://127.0.0.1:5000 and log in with your password. Debug mode and automatic reloading are disabled by default.

## Project Structure

```
crystal_manager/
├── app.py                  # Flask app, Waitress --production entrypoint & API routes
├── models.py               # SQLite schema, migrations & sample queries
├── ai_chat.py              # Built-in AI assistant, tool calling & proposal verification
├── chat_history.py         # Shared chat conversations & pinned external review inbox
├── family_notes.py         # Family research journals, version history & journal images
├── todo_integration.py     # Microsoft To Do OAuth & task sync
├── backup.py               # Incremental & full backup & scheduler
├── restore_backup.py       # CLI tool for backup restoration
├── migrate_storage.py      # File storage migration tool
├── molmass_data.py         # Element molar masses data
├── config.py.example       # Config template (copy to config.py)
├── requirements.txt        # Runtime Python dependencies
├── requirements-dev.txt    # Test dependencies (pytest)
├── ai_skills/
│   └── sample-management.md  # Built-in web AI assistant instructions
├── skills/
│   └── crystal-manager/      # Standalone external Agent Skill (Bearer API CLI, limits & examples)
├── docs/
│   ├── ai-assistant.md       # AI assistant, external read/write API & review inbox guide
│   ├── deployment.md         # Production Waitress, reverse proxy, TLS & dependency guide
│   └── screenshots/          # Demo screenshots
├── templates/
│   ├── index.html            # Main UI
│   └── login.html            # Login page
├── static/
│   ├── css/                  # style.css, chat.css, journal.css
│   └── js/                   # app.js, chat.js, journal.js, markdown.js & bundled vendor libs
├── tests/                    # Backend pytest suite & frontend workflow.test.cjs
├── uploads/                  # Uploaded files (organized by sample ID + _chat_images/)
├── backups/                  # Incremental backup directory (auto-created)
└── full_backups/             # Full backup directory (auto-created)
```

## Calculation Formula

Given reference element A's mass `m_A`, molar ratio `r_A`, and molar mass `M_A`, the mass of element B is calculated as:

```
m_B = m_A × (r_B / r_A) × (M_B / M_A)
```

## APIs

Browser write endpoints require an active login session plus `X-Crystal-Request: 1` (same-origin). Endpoints supporting external Bearer tokens are marked below; see [docs/ai-assistant.md](docs/ai-assistant.md) and [skills/crystal-manager/references/api-and-limits.md](skills/crystal-manager/references/api-and-limits.md) for full chat, review inbox, and external API schemas.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/families` | Family names, sample counts and current journal version hashes (`READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| GET | `/api/families/<name>` | Current Markdown in `content` and journal metadata; URL-encode `<name>` (`READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| POST | `/api/families/rename` | Rename or merge a material family (web login only) |
| POST | `/api/families/parents/rename` | Rename or merge a parent compound within a family (web login only) |
| GET, PUT, DELETE | `/api/family-note?name=<family>` | Read, save (JSON or multipart with up to 8 new images), or delete a zero-sample journal (`PUT` and `DELETE` require current journal `ETag` in `If-Match`; web login only) |
| GET | `/api/family-note/history?name=<family>[&id=<version_id>]` | List journal version history; append `&id=<version_id>` with current journal `ETag` in `If-Match` to view a version diff (web login only) |
| GET | `/api/family-note/images/<image_id>` | Serve an independent journal image (web login only) |
| GET | `/api/samples` | List & filter samples (`q`, `family`, `parent_compound`, `dopant`, `tag`, `sort`; `READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| POST | `/api/samples` | Create new sample |
| GET | `/api/samples/<id>` | Sample details & attachment metadata (`READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| GET | `/api/samples/<id>/attachments/<collection>/<attachment_id>` | Download original sample attachment (`photos`, `edx_images`, `xrd_images`, `data_files`, `other_files`; `READ_ONLY_API_TOKEN` or `READ_WRITE_API_TOKEN` allowed) |
| PUT | `/api/samples/<id>` | Update sample (with `If-Match` version check) |
| DELETE | `/api/samples/<id>` | Delete sample |
| POST | `/api/samples/reorder` | Update sample sorting order |
| POST | `/api/proposals` | Submit sample or journal write proposals for operator confirmation (`READ_WRITE_API_TOKEN` only; returns HTTP 202 `pending` + `batch_id` + `review_url`) |
| GET, POST | `/api/samples/export?lang=zh` | Export all samples (`GET`) or selected samples (`POST` `sample_ids`) to language-specific CSV (`lang=zh` or `lang=en`) |
| GET, POST | `/api/samples/export_pptx?lang=zh` | Export all samples (`GET`) or selected samples (`POST` `sample_ids`) to a language-specific PPTX (`lang=zh` or `lang=en`) |
| GET | `/api/samples/<id>/export_word?lang=zh` | Export sample to language-specific Word (`.docx`) |
| POST | `/api/samples/<id>/photos` | Upload photos |
| POST | `/api/samples/<id>/xrd` | Upload XRD images / files |
| POST | `/api/samples/<id>/edx` | Upload EDX images |
| POST | `/api/edx/<id>/recognize` | AI EDX Recognition |
| POST | `/api/results/translate` | Translate the current result or growth-process draft between Chinese and English (does not save it) |
| POST | `/api/edx/reorder` | Update EDX images order |
| POST | `/api/samples/<id>/datafiles` | Upload data files |
| POST | `/api/samples/<id>/otherfiles` | Upload other files |
| POST | `/api/calculate_mass` | Calculate element masses |

## Testing

```bash
# Backend test suite (run from the repository root; uses an isolated temporary database and mocked AI/OAuth services)
python -m pip install -r requirements-dev.txt
python -m pytest

# Frontend workflow tests (requires Node.js and jsdom)
node --test tests/workflow.test.cjs
```

## Backup and Restore

Backups include the entire SQLite database with samples, family journals (including all versions and embedded journal images), conversations, messages and operation card states. Uploaded files are also backed up. Microsoft To Do cloud tasks are outside the local backup scope. On POSIX systems, newly created upload/backup directories and backup archives/manifests are restricted to `0700`/`0600`.

Startup runs a full backup followed by an incremental backup. The default intervals are 24 hours for incrementals and 7 days for full backups. A full archive contains the database and every upload. Each incremental contains a complete database snapshot, added / modified attachments, deletion records, and links to its full baseline and previous incremental. The first incremental, including after an upgrade from the old format, creates a full baseline if needed.

### Restore Rules

A restore selects the latest full backup at or before the requested backup timestamp, then applies every subsequent incremental in order. You can also select a full archive and restore through the last incremental in its chain, stopping before the next full backup, or choose a target within that chain.

The CLI previews the full baseline, ordered incrementals, and destination paths before requiring `y`. Files are rebuilt in a temporary directory and the chain, files, and database are checked before replacing the destination data. Attachments left over from a later state are removed. Missing incrementals or damaged backups cause an error.

**Stop the application before restoring and restart it afterward.** Restoring chat actions preserves their original confirmation / undo expiration times.

### Configuration

`config.py.example` includes these settings; check your existing `config.py` when upgrading:

```python
BACKUP_FOLDER = os.path.join(BASE_DIR, "backups")
FULL_BACKUP_FOLDER = os.path.join(BASE_DIR, "full_backups")
BACKUP_INTERVAL_HOURS = 24
BACKUP_KEEP_COUNT = 100000
FULL_BACKUP_INTERVAL_HOURS = 168
FULL_BACKUP_KEEP_COUNT = 10
```

Keep at least one full backup. The incremental count is a cleanup target: increments required by retained baselines are protected, so the count can temporarily exceed `BACKUP_KEEP_COUNT`. When transferring backups, retain the required full zip and its entire subsequent incremental chain.

### CLI Utilities

```bash
# List backups; copy actual timestamps / filenames from this output
python restore_backup.py list

# Create a backup immediately
python restore_backup.py backup
python restore_backup.py full-backup

# Restore the latest available point: full baseline + subsequent incrementals
python restore_backup.py restore

# Restore a specific backup point
python restore_backup.py restore 2026-10-18_22-00-00_123456

# Choose a full baseline and apply subsequent incrementals in its chain
python restore_backup.py full-restore full_2026-10-12_22-00-00_123456.zip

# Choose a full baseline and a target within its chain
python restore_backup.py full-restore full_2026-10-12_22-00-00_123456.zip 2026-10-18_22-00-00_123456

# Interactive menu
python restore_backup.py
```

Before publishing a backup or replacing live data, the application checks that the files referenced by sample and chat records are present. Retry if a concurrent deletion interrupts a backup. New incremental backups store SHA-256 checksums for copied files. Restore verifies these checksums when available and still accepts older increments.

New backups record the source upload directory. Restore updates attachment paths in the restored database to point to the destination. For older backups moved between machines, the original path must contain an `uploads/` directory. Unresolved or missing attachments stop the restore before live data is replaced.

New timestamps include microseconds; use the exact values from `list`. The original `python restore_backup.py <timestamp>` form and older second-resolution timestamps remain supported.

Legacy backups remain readable when a full baseline is available. Old incrementals lack predecessor links and deletion records, so missing steps cannot be verified and historic attachment deletions cannot be reconstructed. The CLI warns before restoring those increments. New backup chains include these records.
