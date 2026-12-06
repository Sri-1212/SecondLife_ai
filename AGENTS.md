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

## Phase 2

- **Four Paths & Partner Portal**: The app now supports four circular paths (`make`, `donate`, `sell`, `recycle`) plus a partner portal for NGOs, recyclers, and buyers/refurbishers.
- **Spec Contract**: `docs/PHASE2_SPEC.md` is the source of truth for Phase 2 database tables, API endpoints, user roles, and CPA scoring rules.
- **Privacy & Demo Rules**: No online payments; store and display `city` only (no street addresses); reveal partner `contact_note` to the listing owner only after an offer is accepted; use demo partner accounts only (never claim real NGOs or organisations).
- **Marketplace (Phase 3)**: Marketplace shows only open sell listings of other users, never hazard-blocked items, no payments, and no personal data in public responses.
- **Auth & Secrets**: Passwords must be hashed with `hashlib.pbkdf2_hmac` (SHA-256, random salt) and never returned by any endpoint. Never commit secrets (`GEMINI_API_KEY`, `JWT_SECRET`, `.env` files) to git.
