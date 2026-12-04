# AGENTS.md — SecondLife AI

Rules for all AI coding assistants and contributors working in this repository:

- **Project**: SecondLife AI, an AI-powered personalised reuse and upcycling recommendation system (BMS Institute of Technology and Management mini project). Read `docs/DECISIONS_AND_FLOW.md` first; it is the source of truth for architecture, folders, and names.
- **Stack**:
  - Backend: Python 3.11+, FastAPI, Pydantic v2, SQLite (`sqlite3`), `google-genai` SDK.
  - Frontend: React + TypeScript + Vite + Tailwind CSS.
- **Scope discipline**: Do ONLY what the current prompt asks. Do not rename files or folders from `docs/DECISIONS_AND_FLOW.md`. Do not add big new libraries without saying why.
- **Code style**: Keep code simple with short comments, because students must explain it in a viva.
- **Secrets**: Never hard-code secrets. Read them from `backend/.env` through `backend/app/config.py`.
- **Reporting**: After finishing, tell the user: (1) files created/changed, (2) exact commands to run and test, (3) what the user should see.
- **Missing keys or manual data**: If a feature needs an API key or manual data, stop and tell the user instead of faking it.
- **Safety**: Never run destructive commands (deleting folders outside this project, `git push --force`).
