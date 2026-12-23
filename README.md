# 💎 Crystal Material Sample Management System & 晶体材料样品管理系统

[简体中文](README_zh.md)

A self-hosted web application for managing crystal growth samples, experimental attachments, family research journals, and AI-assisted lab workflows.

## Key Features

- **Sample Management & Classification** — Track sample ID, target/actual products, growth method, measurements, element molar ratios & weighing masses, sintering schedules (with automatic clock-based status), and hierarchical classification (`family`, optional `parent_compound`, tri-state `dopants`, and `tags`) with sidebar filtering and rename/merge management.
- **Family Research Journals** — Maintain one shared Markdown + KaTeX journal per material family with `[[sample]]` cross-links, split-view sync scrolling, version history & diffs, and independent SQLite-backed illustrations.
- **AI Assistant & External Agent API** — Built-in tool-calling/vision assistant with per-sample confirmation cards and 30-minute undo; optional `READ_ONLY_API_TOKEN` and `READ_WRITE_API_TOKEN` (`POST /api/proposals` grouped into one pinned review inbox) plus a standalone [external Agent Skill](skills/crystal-manager/SKILL.md).
- **Attachments, EDX Vision & Multi-Format Export** — Upload photos, XRD, EDX (with Vision API composition recognition), and raw data files with original filename retention; manual EN/ZH translation and language-specific Word (`.docx`), CSV (formula-safe), and PPTX exports.
- **Microsoft To Do & Bilingual Responsive UI** — Sync sintering end times to Microsoft To Do across devices with independent server timezone configuration, dynamic EN/ZH switching, and mobile/fullscreen layouts.
- **Security, Production Mode & Auto Backup** — Startup credential validation, 12-hour sessions with CSRF protection, raster-only attachment preview, single-process Waitress production entrypoint, and automated full + incremental backups with CLI restore.

## Screenshots

Screenshots from a local instance using illustrative demo data.

### Sample Overview

![Sample overview showing six demo samples with status indicators and measurement badges](docs/screenshots/sample-overview-zh.jpg)

### Element Ratios & Mass Calculation

![Mass calculator showing Fe and Se molar ratios, molar masses, and calculated weighing masses](docs/screenshots/mass-calculation-en.jpg)

### AI Assistant with Confirmation

![Desktop AI assistant with a before-and-after sintering schedule confirmation card](docs/screenshots/ai-assistant-desktop.jpg)

[View the phone layout](docs/screenshots/ai-assistant-mobile.jpg).

## Quick Start

### 1. Install Dependencies

Crystal Manager requires **Python 3.11 or later** and **Pillow 13.0.0 or later**. If upgrading from Python 3.10 or earlier, [create a new virtual environment before switching the service](docs/deployment.md#english).

```bash
python -m pip install -r requirements.txt
```

### 2. Configure

Copy the template to `config.py` (never commit `config.py`):

```bash
cp config.py.example config.py
```

Set a strong private `LOGIN_PASSWORD` and generate a persistent `SECRET_KEY` (`python -c "import secrets; print(secrets.token_urlsafe(32))"`). Startup rejects blank/example passwords and signing keys shorter than 32 characters or reused with `LOGIN_PASSWORD`, API tokens, or external client secrets. Rotating `SECRET_KEY` invalidates existing sessions, pending confirmations, and undo links. See [`config.py.example`](config.py.example) for all options (AI models, external Bearer tokens, `SESSION_COOKIE_SECURE`, `TRUSTED_PROXY`, and backups).

```python
LOGIN_PASSWORD = ""       # Private login password
SECRET_KEY = ""           # Independent random signing key (>= 32 chars)
APP_HOST = "127.0.0.1"    # Loopback by default; place behind an HTTPS proxy
APP_PORT = 5000
TIMEZONE_OFFSET_HOURS = 8
```

### 3. Run

```bash
# Local development (debug and reloader off by default)
python app.py

# Production (single-process Waitress + backup scheduler behind HTTPS)
python app.py --production
```

Visit `http://127.0.0.1:5000` and log in. Review [production deployment and backups](docs/deployment.md#english) before exposing or upgrading a deployment.

## Documentation

| Guide | Contents |
|-------|----------|
| [Feature Reference & HTTP API](docs/reference.md#english) | Classification & parent management, automatic sintering status, attachments/EDX, exports, family research journals, mass formula, and key HTTP APIs |
| [AI Assistant & External API](docs/ai-assistant.md) | Built-in chat assistant (`ai_skills/sample-management.md`), confirmation/undo, external Bearer tokens, and pinned review inbox |
| [External Agent Skill](skills/crystal-manager/SKILL.md) | Standalone skill, API limits, sanitized examples, and zero-dependency Python CLI for Codex / Claude Code / Antigravity |
| [Production Deployment](docs/deployment.md#english) | Waitress `--production`, HTTPS reverse proxy, `TRUSTED_PROXY`, permissions, lockfiles, and dependency upgrade checks |
| [Backup & Restore](docs/backup-and-restore.md#english) | Full + incremental snapshots, retention config, `restore_backup.py` CLI commands, SHA-256 verification, and migration rules |

## Tech Stack

| Component | Technology |
|-----------|------------|
| Backend | Python 3.11+ / Flask / Waitress / Pillow / python-docx / python-pptx |
| Database | SQLite |
| Frontend | HTML / CSS / Vanilla JavaScript / bundled markdown-it + KaTeX |
| AI & Vision | OpenAI-compatible APIs (GPT-4o / Gemini, etc.) |

## Project Structure

```text
crystal-manager/
├── app.py, models.py          # Flask app, Waitress entrypoint, SQLite schema & queries
├── ai_chat.py, chat_history.py # Built-in AI assistant & pinned external review inbox
├── family_notes.py            # Shared Markdown journals, history & journal images
├── todo_integration.py        # Microsoft To Do OAuth & sintering sync
├── backup.py, restore_backup.py # Full/incremental backup scheduler & CLI restore
├── config.py.example          # Configuration template (copy to config.py)
├── ai_skills/                 # Built-in web AI assistant instructions
├── skills/crystal-manager/    # Standalone external Agent Skill & Python CLI
├── docs/                      # Reference, AI guide, deployment & backup handbooks
├── templates/, static/        # HTML templates, CSS, JS & bundled vendor assets
└── tests/                     # Backend pytest suite & frontend workflow tests
```

## Testing

```bash
# Backend suite (run from repository root; isolated temp DB + mocked AI/OAuth)
python -m pip install -r requirements-dev.txt
python -m pytest

# Frontend workflow tests (requires Node.js and jsdom)
node --test tests/workflow.test.cjs
```
