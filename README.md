# Craftloop AI — Autonomous Agency OS v1.2

Local-first 10-agent autonomous marketing & operations command center powered by **FastAPI**, **PostgreSQL**, and **Ollama (`qwen3:1.7b`)**.

## Core Capabilities
- **10-Agent Sequential Pipeline**: Intent Planner -> Market Researcher -> SEO Strategist -> Content Architect -> Copywriter -> Social Creator -> Email Marketer -> QA Auditor -> Human-in-the-Loop Gatekeeper -> Executive Summarizer.
- **Agent Studio (Phase 7)**: Live DB-backed editor for system prompts, token limits (`150-1200`), and agent toggles.
- **Client Delivery Dossier (Phase 8)**: Printable HTML/PDF Executive Report (`/api/v1/tasks/{id}/report`) & Markdown export.
- **Multi-Model Ollama Switcher**: Switch local LLM models directly from the top bar.
- **Brand Memory & Autopilot**: Persistent brand profiles, recurring schedules, and outbound webhooks.

## Quick Start
Double-click `start_craftloop.bat` or run:
- `cd backend`
- `venv\Scripts\activate`
- `uvicorn app.main:app --reload`

Open `http://127.0.0.1:8000/dashboard`.
