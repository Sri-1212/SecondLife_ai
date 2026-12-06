# SecondLife AI — Architecture, Decisions, and Flow

> **Source of truth** for SecondLife AI (BMS Institute of Technology and Management mini project).
> All file names, folder paths, data models, algorithms, and API contracts follow this document.

---

## 1. Project in 5 Lines

1. **See**: The user uploads a photo of an old object; Gemini vision produces a structured `ConditionReport` (object name, materials, defects, and a noisy-OR damage score).
2. **Check**: A rule-based safety filter (`hazard.py`) inspects materials and hazard hints for dangerous items (e.g., asbestos, lead paint, lithium batteries, pressurized canisters) before recommending DIY steps.
3. **Retrieve & Ideate**: Hybrid retrieval (BM25 keyword search + Gemini embeddings + Reciprocal Rank Fusion) fetches relevant cards from a ~50-card knowledge base, and the LLM proposes ~8 candidate ideas grounded in those cards.
4. **Personalise (PFAR)**: Our custom Personalised Feasibility & Affinity Ranker filters hard constraints, scores each idea across 7 features (budget, tools, skill, preferences, reuse ladder, CO2 savings, quality), and picks a diverse top-3 via MMR.
5. **Plan & Ground**: The planner generates step-by-step instructions and a bill of materials, while exact INR costs and kg CO2e savings are computed deterministically in Python from CSV lookup tables—never guessed by the LLM.

---

## 2. Technology Decisions Table

| Area | Choice | Why | Rejected Alternative |
| :--- | :--- | :--- | :--- |
| **Frontend** | React + TypeScript + Vite + Tailwind CSS | Fast dev server, strong typing for API contracts, clean utility styling, easy component reuse across pages. | Plain HTML/JS (harder state management) or Next.js (unnecessary SSR complexity for a local demo). |
| **Backend API** | FastAPI | Automatic request/response validation, clean async/sync support, built-in Swagger UI (`/docs`) for testing and viva demos. | Flask (manual validation and docs) or Django (too heavy without needing Django ORM/admin). |
| **Data Validation** | Pydantic v2 | Enforces strict JSON schemas between Gemini outputs, pipeline stages, and FastAPI endpoints. | Raw Python dictionaries (error-prone, no runtime schema enforcement). |
| **AI / LLM & Vision** | Gemini Flash via `google-genai` SDK | Single SDK handles multimodal vision, structured JSON output, text generation, and text embeddings at low latency/cost. | Separate vision/text/embedding providers or heavy local models (slow on student laptops). |
| **Retrieval** | Hybrid Retrieval (BM25 + Embeddings + RRF) | Combines exact material/object keyword matching (`rank-bm25`) with semantic similarity (`numpy` cosine) without complex tuning. | Pure keyword search (misses synonyms) or pure vector search (misses exact part/material names). |
| **Database & Vectors** | SQLite (`sqlite3`) + in-memory NumPy vectors | Zero-config single-file database ideal for mini-project demo scale (~50 KB cards); Postgres + pgvector is the production path. | Setting up Postgres + pgvector locally for a 50-card dataset (unnecessary ops overhead). |
| **Agent Orchestration** | Plain Python pipeline of agent functions (`pipeline.py`) | Transparent, easy to debug, and straightforward for students to trace in a viva; LangGraph is future work. | LangGraph / heavy agent frameworks (adds boilerplate and hides control flow). |
| **Cost & CO2 Grounding** | CSV lookup tools (`prices.csv`, `emission_factors.csv`) | Guarantees deterministic, auditable INR prices and CO2e math instead of LLM hallucinations. | Asking the LLM to estimate prices and carbon savings (inaccurate and inconsistent). |
| **Voice Input** | Browser Web Speech API | Built into modern browsers with zero backend cost or extra API keys. | Server-side speech-to-text APIs (extra latency, keys, and dependencies). |
| **Testing** | Pytest (`pytest` + `httpx`) | Concise Python unit and FastAPI endpoint tests with mocking support for LLM calls. | `unittest` (more boilerplate) or manual-only testing. |

---

## 3. Architecture Diagram

```text
+-------------------------------------------------------------------+
|                        Browser (React + Vite)                     |
|   Upload Photo | Profile | Results (Top-3) | PlanView | History   |
|               (Optional Voice Input via Web Speech API)           |
+---------------------------------+---------------------------------+
                                  | HTTP / JSON + Multipart Form
                                  v
+-------------------------------------------------------------------+
|                        FastAPI (backend/app)                      |
|      GET /health   |   routers/api.py (/api/analyze, /ideas,      |
|                    |   /plan, /refine, /feedback, /history)       |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                        pipeline.py Orchestrator                   |
|                                                                   |
|  1. perception.py   (Gemini Vision -> ConditionReport + Noisy-OR) |
|  2. hazard.py       (Rule-based safety gate via hazards.json)     |
|  3. retrieval.py    (BM25 + Embeddings + RRF over projects.json)  |
|  4. ideation.py     (Gemini proposes ~8 grounded candidate ideas) |
|  5. pfar.py         (Hard filter + 7-feature score + MMR top-3)   |
|  6. planner.py      (Steps + BOM) -> pricing.py & co2.py (CSVs)   |
|  7. refine.py       (Adjusts plan from user chat/voice feedback)  |
+-------------------+-------------------------------+---------------+
                    |                               |
                    v                               v
+-----------------------------------+   +---------------------------+
|     SQLite (secondlife.db)        |   |   Local File Storage      |
| items, ideas, plans, feedback,    |   | backend/uploads/ (images) |
| user_weights, llm_calls           |   | backend/data/ (JSON/CSVs) |
+-----------------------------------+   +---------------------------+
```

---

## 4. End-to-End Flow (Wooden Box Example)

Suppose a student uploads a photo of an **old splintered wooden crate/box** and enters:
- **Budget**: Rs. 300 (`budget_inr = 300`)
- **Owned tools**: `["hammer", "sandpaper"]`
- **Skill level**: `0` (Beginner)
- **Available time**: `3.0` hours
- **Preferences**: `["desk organizer", "natural wood look"]`

**Step-by-step execution:**
1. **Upload & Perception (`POST /api/analyze`)**:
   - The photo is saved to `backend/uploads/`.
   - `perception.py` calls Gemini Vision and detects: `object = "wooden crate"`, `materials = ["pine wood", "steel nails"]`, `defects = [{type: "loose_joint", severity: 0.6, location: "left corner"}, {type: "scratch", severity: 0.4, location: "top panel"}]`.
   - Damage score is calculated via Noisy-OR:
     `D = 1 - (1 - 1.0 * 0.6) * (1 - 0.3 * 0.4) = 1 - (0.4 * 0.88) = 0.648`.
2. **Hazard Check (`hazard.py`)**:
   - Checks `materials` and `hazard_hints` against `hazards.json`. Pine wood and nails pass as safe for beginner DIY (with a basic splinter/dust note).
3. **Hybrid Retrieval (`retrieval.py`)**:
   - Queries `projects.json` (~50 project cards) using BM25 (`"wooden crate pine wood"`) and embedding cosine similarity.
   - Merges both rankings with Reciprocal Rank Fusion (`RRF`) to surface top matching cards (e.g., *Desk Caddy*, *Wall Shelf*, *Planter Box*, *Nail Repair Box*).
4. **Ideation (`ideation.py`)**:
   - Prompts Gemini with the `ConditionReport`, retrieved cards, and user profile to propose ~8 candidate `Idea` objects grounded in `source_card_ids`.
5. **PFAR Re-ranking (`POST /api/ideas` -> `pfar.py`)**:
   - **Hard filter**: Any idea requiring a circular saw (`forbidden` or unavailable if cost/skill too high), skill gap >= 2 (advanced), time > 9 hours (`3x` of 3h), or cost_lo > Rs. 900 (`3x` of Rs. 300) is removed.
   - **Feature scoring**: Ideas using `hammer` + `sandpaper` (high `f_t`), beginner skill (`f_s = 1.0`), wood glue + varnish under Rs. 300 (`f_b = 1.0`), and matching `"desk organizer"` (`f_p` high) score highest.
   - **MMR Top-3**: Selects 3 diverse ideas (e.g., #1 *Sanded Desk Organizer*, #2 *Re-nailed Storage Bin*, #3 *Mini Spice Rack*) so all 3 aren't identical clones.
6. **Plan & Grounded Tools (`POST /api/plan`)**:
   - User selects *Sanded Desk Organizer*. `planner.py` creates numbered steps (`sand splinters`, `re-nail loose joint`, `apply wood finish`).
   - `pricing.py` looks up `wood_glue`, `varnish_small`, and `sandpaper_sheet` (noting sandpaper is already owned!) in `prices.csv` -> `cost_lo = 120`, `cost_hi = 180` INR.
   - `co2.py` looks up pine wood mass and avoided virgin wood production in `emission_factors.csv` -> `co2e_saved_kg = 2.4`.
7. **Refine & Feedback (`POST /api/refine`, `POST /api/feedback`)**:
   - User can ask to "skip varnish to save money" (`refine.py`) or rate the recommendation 5/5, which updates `user_weights` in SQLite.

---

## 5. Data Contracts (Pydantic v2 Schemas)

All models live in `backend/app/schemas.py`:

### `Defect`
```text
Defect {
  type: str           # e.g. "crack", "rot", "rust", "missing_part", "loose_joint", "mould", "stain", "scratch", "tear", "dent", "other"
  severity: float     # 0.0 to 1.0
  location: str       # e.g. "left corner", "bottom edge"
}
```

### `ConditionReport`
```text
ConditionReport {
  object: str
  category: str
  materials: list[str]
  defects: list[Defect]
  damage_score: float                                    # 0.0 to 1.0 (computed via Noisy-OR)
  confidence: float                                      # 0.0 to 1.0
  image_quality: "good" | "blurry" | "dark" | "no_object"
  hazard_hints: list[str]
}
```

### `UserProfile`
```text
UserProfile {
  budget_inr: float
  tools: list[str]
  skill: int                  # 0 = beginner, 1 = intermediate, 2 = advanced
  time_hours: float
  preferences: list[str]
  owned_materials: list[str]
  forbidden_tools: list[str]
}
```

### `Idea`
```text
Idea {
  id: str
  title: str
  summary: str
  ladder_level: "repair" | "reuse" | "repurpose" | "upcycle"
  tools_needed: list[str]
  skill_level: int            # 0, 1, or 2
  materials: list[{material_id: str, qty: float}]
  est_hours: float
  tags: list[str]
  source_card_ids: list[str]
  quality: float              # 0.0 to 1.0 model-assessed feasibility/quality
}
```

### `RankedIdea`
```text
RankedIdea {
  idea: Idea
  score: float
  feature_scores: dict[str, float]   # keys: f_b, f_t, f_s, f_p, f_r, f_e, f_q
  why: list[str]                     # human-readable reasons for rank
}
```

### `Plan`
```text
Plan {
  idea_id: str
  steps: list[{n: int, text: str, tools: list[str], minutes: int, safety: str}]
  bom: list[{material_id: str, name: str, qty: float, unit_cost_lo: float, unit_cost_hi: float, owned: bool}]
  cost_lo: float
  cost_hi: float
  co2e_saved_kg: float
  difficulty: str
  total_hours: float
  safety_notes: list[str]
  disclaimer: str
}
```

---

## 6. Algorithms Explained Simply

### 6.1 Noisy-OR Damage Score
Instead of averaging defects (which hides one fatal crack) or summing them (which exceeds 1.0), we treat each defect as an independent failure risk:

$$D = 1 - \prod_{d} (1 - w_d \cdot s_d)$$

- $s_d \in [0, 1]$ is the defect severity.
- Structural/critical defects get weight $w_d = 1.0$: `crack`, `rot`, `rust`, `missing_part`, `loose_joint`, `mould`.
- Cosmetic/minor defects get weight $w_d = 0.3$: `stain`, `scratch`, `tear`, `dent`, `other`.
- Result: One severe crack ($s=0.9, w=1.0$) pushes $D \ge 0.9$, while several tiny scratches stay low.

### 6.2 Hybrid Retrieval with Reciprocal Rank Fusion (RRF)
1. **BM25 (`rank-bm25`)** ranks all ~50 project cards by keyword overlap -> gives `rank_bm25`.
2. **Embedding Cosine Similarity (`numpy`)** ranks all cards by semantic similarity between the query vector and card vectors -> gives `rank_vec`.
3. **RRF combines both lists** without needing score normalization:

$$\text{RRF}(c) = \sum_{r \in \{\text{bm25}, \text{vec}\}} \frac{1}{60 + \text{rank}_r(c)}$$

Cards ranked near the top in *both* lists get the highest RRF score.

### 6.3 PFAR (Personalised Feasibility & Affinity Ranker)

**1. Hard Constraints $H(i) \in \{0, 1\}$**:
An idea is immediately eliminated ($H(i) = 0$) if ANY of these holds:
- Minimum cost `cost_lo > 3 * budget_inr`
- Skill gap `skill_level - user.skill >= 2`
- Estimated time `est_hours > 3 * time_hours`
- Marked `unsafe` by `hazard.py` or requires a `forbidden_tool`

**2. Seven Soft Features ($f_j \in [0, 1]$)**:
- $f_b$ (**Budget fit**): $1.0$ if $\text{cost\_hi} \le B$, otherwise $\exp\left(-\frac{\text{cost\_hi} - B}{B}\right)$ (when $B > 0$).
- $f_t$ (**Tool coverage**): $\frac{|\text{owned\_tools} \cap \text{tools\_needed}|}{|\text{tools\_needed}|}$ ($1.0$ if no tools needed).
- $f_s$ (**Skill match**): $1 - \frac{\max(0, k_{\text{idea}} - k_{\text{user}})}{2}$.
- $f_p$ (**Preference affinity**): Cosine similarity between user preference embedding and idea embedding ($0.5$ if user gave no preferences).
- $f_r$ (**Reuse ladder priority**): `repair = 1.0`, `reuse = 0.9`, `repurpose = 0.8`, `upcycle = 0.7`.
- $f_e$ (**Environmental impact**): $\min(1.0, \text{co2e\_saved\_kg} / \text{cap})$ (CO2 saved, capped at 1).
- $f_q$ (**Idea quality**): Model quality score $q \in [0, 1]$.

**3. Default Weights & Total Score**:
Default weights:
$$w = [0.25, 0.20, 0.15, 0.15, 0.10, 0.05, 0.10]$$
corresponding to $(f_b, f_t, f_s, f_p, f_r, f_e, f_q)$.

$$S(i) = H(i) \cdot \sum_{j=1}^{7} w_j f_j(i)$$

**4. MMR Diversity Selection ($\mu = 0.7$)**:
To avoid showing 3 near-duplicate ideas, we pick top-3 greedily using Maximal Marginal Relevance:

$$\text{MMR}(i) = \mu \cdot S(i) - (1 - \mu) \cdot \max_{s \in \text{Selected}} \text{sim}(i, s)$$

**5. Online Feedback Weight Learning ($\eta = 0.1$)**:
When a user rates a selected idea with rating $r$ (e.g., 1–5 stars compared against the mean rating $\bar{r}$), the user's weights in `user_weights` update via exponentiated gradient and re-normalize with $Z$:

$$w_j \leftarrow \frac{w_j \cdot \exp(\eta \cdot (r - \bar{r}) \cdot f_j)}{Z}, \quad \eta = 0.1$$

---

## 7. API Table

| Method & Endpoint | Inputs | Outputs |
| :--- | :--- | :--- |
| `GET /health` | None | `{"status": "ok"}` |
| `POST /api/analyze` | Multipart form: `image` file | `{item_id, image_url, condition_report, hazard_status}` |
| `POST /api/ideas` | JSON: `{item_id, user_profile}` | `{ideas: list[RankedIdea]}` (diverse top-3 + metadata) |
| `POST /api/plan` | JSON: `{item_id, idea_id, user_profile}` | `{plan_id, plan: Plan}` |
| `POST /api/refine` | JSON: `{plan_id, instruction, user_profile}` | `{plan_id, plan: Plan}` (updated steps/BOM/costs) |
| `POST /api/feedback` | JSON: `{item_id, idea_id, rating, comment}` | `{status, updated_weights}` |
| `GET /api/history` | Optional query: `limit` | `{items: list[HistorySummary]}` |

---

## 8. Database Tables (SQLite: `backend/secondlife.db`)

1. **`items`**: Stores uploaded item records (`id`, `image_path`, `condition_json`, `hazard_json`, `created_at`).
2. **`ideas`**: Stores generated and PFAR-ranked candidate ideas per item (`id`, `item_id`, `idea_json`, `score`, `selected`, `created_at`).
3. **`plans`**: Stores generated or refined step-by-step plans (`id`, `item_id`, `idea_id`, `plan_json`, `cost_lo`, `cost_hi`, `co2e_saved_kg`, `created_at`).
4. **`feedback`**: Stores user ratings and comments (`id`, `item_id`, `idea_id`, `rating`, `comment`, `created_at`).
5. **`user_weights`**: Stores current learned PFAR weights $w_1 \dots w_7$ (`id`, `weights_json`, `updated_at`).
6. **`llm_calls`**: Logs Gemini API usage for debugging and cost/latency tracking (`id`, `stage`, `model`, `prompt_tokens`, `completion_tokens`, `latency_ms`, `created_at`).

---

## 9. File Map (Build Schedule: P1..P16)

### Root & Documentation
| Path | Prompt | Purpose |
| :--- | :--- | :--- |
| `AGENTS.md` | P1 | Rules and guardrails for AI assistants and contributors. |
| `README.md` | P1 | Project overview, team members, guide, and future run instructions. |
| `.gitignore` | P1 | Excludes `.venv`, `.env`, uploads, SQLite DB, `node_modules`, and build artifacts. |
| `docs/DECISIONS_AND_FLOW.md` | P1 | Source-of-truth architecture, contracts, algorithms, API/DB specs, and file map. |

### Backend (`backend/`)
| Path | Prompt | Purpose |
| :--- | :--- | :--- |
| `backend/requirements.txt` | P1 | Python dependencies (`fastapi`, `google-genai`, `rank-bm25`, `numpy`, `pytest`, etc.). |
| `backend/.venv/` | P1 | Local Python virtual environment (gitignored). |
| `backend/app/__init__.py` | P1 | Marks `app` as a Python package. |
| `backend/app/main.py` | P1 | FastAPI entrypoint, CORS (`http://localhost:5173`), `/health`, and router wiring. |
| `backend/app/config.py` | P2 | Reads `GEMINI_API_KEY` and settings from `backend/.env` via `pydantic-settings`. |
| `backend/app/schemas.py` | P2 | Pydantic v2 models (`Defect`, `ConditionReport`, `UserProfile`, `Idea`, `RankedIdea`, `Plan`). |
| `backend/app/db.py` | P3 | SQLite connection setup and schema initialization for all 6 tables. |
| `backend/app/llm.py` | P4 | Wrapper around `google-genai` for vision, JSON generation, embeddings, and `llm_calls` logging. |
| `backend/app/agents/__init__.py` | P1 | Marks `agents` subpackage. |
| `backend/app/agents/perception.py` | P5 | Gemini Vision call + Noisy-OR damage score calculation. |
| `backend/app/agents/hazard.py` | P6 | Rule-based safety checks using `data/hazards.json`. |
| `backend/app/agents/retrieval.py` | P7 | BM25 + embedding + RRF hybrid search over `data/kb/projects.json`. |
| `backend/app/agents/ideation.py` | P8 | Generates ~8 candidate `Idea` items grounded in retrieved KB cards. |
| `backend/app/pfar.py` | P9 | Hard constraints, 7-feature scoring, MMR diversity top-3, and weight learning. |
| `backend/app/tools/__init__.py` | P1 | Marks `tools` subpackage. |
| `backend/app/tools/pricing.py` | P10 | Deterministic INR BOM cost calculation from `data/prices.csv`. |
| `backend/app/tools/co2.py` | P10 | Deterministic kg CO2e savings calculation from `data/emission_factors.csv`. |
| `backend/app/agents/planner.py` | P11 | Generates step-by-step instructions + BOM and attaches pricing/CO2 calculations. |
| `backend/app/agents/refine.py` | P11 | Modifies an existing `Plan` based on user text/voice refinement requests. |
| `backend/app/pipeline.py` | P12 | Connects all agent and tool functions into end-to-end backend workflows. |
| `backend/app/routers/__init__.py` | P1 | Marks `routers` subpackage. |
| `backend/app/routers/api.py` | P12 | Implements `/api/analyze`, `/api/ideas`, `/api/plan`, `/api/refine`, `/api/feedback`, `/api/history`. |
| `backend/data/kb/projects.json` | P7 | Curated knowledge base of ~50 upcycling/repair/reuse project cards. |
| `backend/data/prices.csv` | P10 | Material unit price ranges (INR lo/hi) for BOM cost calculation. |
| `backend/data/emission_factors.csv` | P10 | Material emission factors (kg CO2e per kg) for environmental savings math. |
| `backend/data/hazards.json` | P6 | Safety rules, toxic materials, and warning messages. |
| `backend/uploads/.gitkeep` | P1 | Keeps the `uploads/` folder tracked while ignoring uploaded user photos. |
| `backend/tests/` | P1–P16 | Pytest unit and API integration tests (PFAR, Noisy-OR, pricing, CO2, endpoints). |

### Frontend (`frontend/`)
| Path | Prompt | Purpose |
| :--- | :--- | :--- |
| `frontend/package.json` | P1 | React, TypeScript, Vite, Tailwind CSS, and `react-router-dom` dependencies. |
| `frontend/vite.config.ts` | P1 | Vite + Tailwind CSS configuration. |
| `frontend/src/App.tsx` | P1, P13 | App shell and client-side routing across pages. |
| `frontend/src/pages/Upload.tsx` | P13 | Photo upload + live `ConditionReport` inspection screen. |
| `frontend/src/pages/Profile.tsx` | P14 | User constraints form (budget, tools, skill, time, preferences, voice input). |
| `frontend/src/pages/Results.tsx` | P14 | Displays PFAR top-3 `RankedIdea` cards with feature breakdown and `why[]`. |
| `frontend/src/pages/PlanView.tsx` | P15 | Step-by-step plan, BOM table, INR cost, CO2e saved, refine chat, and star rating. |
| `frontend/src/pages/History.tsx` | P16 | Past analyzed objects, saved plans, and overall CO2e impact summary. |

---

## 10. Limitations, Future Work, and Viva Q&A

### Limitations & Future Work
- **Demo-scale storage**: Uses SQLite and in-memory NumPy arrays for ~50 cards; scaling to thousands of cards will use PostgreSQL + `pgvector`.
- **Single-image perception**: Relies on one 2D image, so hidden internal rot or exact dimensions cannot always be seen without user confirmation.
- **Static price/CO2 CSVs**: Regional hardware store prices fluctuate; future work can sync live vendor prices.
- **Orchestration**: Uses a clean sequential Python pipeline today; future work can adopt LangGraph for multi-turn branching and retry state machines.
- **Multi-user accounts**: Currently assumes a single local demo user profile/weights row.

### 10 Viva Questions & 2-Line Answers

1. **Why did you use hybrid retrieval (BM25 + embeddings + RRF) instead of only embeddings or only keywords?**
   Keywords (BM25) catch exact material and tool names like "PVC pipe" or "wood glue", while embeddings capture semantic intent like "desk clutter organizer". Reciprocal Rank Fusion combines both rankings robustly without needing manual score scaling.
2. **Why compute costs and CO2 savings from CSV files instead of asking Gemini directly?**
   LLMs frequently hallucinate prices and carbon numbers or give inconsistent estimates across runs. Using `prices.csv` and `emission_factors.csv` in Python makes every INR total and kg CO2e metric deterministic, auditable, and easy to update.
3. **What is the Noisy-OR damage score and why not just average defect severities?**
   Averaging dilutes a single critical crack if there are also minor scratches, while summing can exceed 1.0. Noisy-OR ($1 - \prod(1 - w_d s_d)$) keeps the score in $[0, 1]$ and ensures one severe structural defect dominates the score.
4. **How does PFAR personalize recommendations?**
   PFAR first removes unsafe or impossible ideas via hard constraints (3x budget/time, skill gap >= 2), then scores surviving ideas across 7 weighted features ($f_b, f_t, f_s, f_p, f_r, f_e, f_q$). Over time, user star ratings adjust those weights using exponentiated gradient updates.
5. **Why do you use MMR ($\mu = 0.7$) after PFAR scoring?**
   Without diversity filtering, the top-3 results might be three slightly different versions of the exact same project (e.g., three wooden pencil holders). MMR balances high PFAR relevance ($\mu = 0.7$) against similarity to already chosen ideas ($1 - \mu = 0.3$).
6. **Why does the reuse ladder weight `repair` (1.0) higher than `upcycle` (0.7)?**
   According to circular-economy principles, keeping an object in its original function (`repair` or `reuse`) usually consumes less new material and energy than transforming it (`repurpose` or `upcycle`). Thus `f_r` gently nudges toward lower-waste options when other factors are equal.
7. **What happens if a user uploads a hazardous item like an old CRT monitor or lead-painted wood?**
   `hazard.py` runs rule-based checks against `hazards.json` right after perception. Unsafe items are flagged and blocked from DIY generation so the system never gives dangerous instructions.
8. **Why choose SQLite + NumPy instead of PostgreSQL + pgvector?**
   For a ~50-card knowledge base and student demo, SQLite requires zero database server installation and runs in a single file (`secondlife.db`). The repository design still maps cleanly to Postgres + pgvector for production scale.
9. **How do you guarantee Gemini returns valid JSON that won't crash the backend?**
   We pass strict Pydantic v2 schemas (`ConditionReport`, `Idea`, `Plan`) via `google-genai` structured output and validate every response before passing it downstream. Failed or malformed outputs are caught early rather than silently corrupting the pipeline.
10. **How does feedback learning update user preferences safely?**
    It multiplies each weight by $\exp(\eta (r - \bar{r}) f_j)$ with a small learning rate $\eta = 0.1$ and normalizes by $Z$. Because of the exponential update and normalization, weights always stay positive and sum to 1.0.

---

## 11. Phase 2: Four Paths and Partner Portal

### Overview
Phase 2 extends SecondLife AI from a DIY-only tool into a **Four Paths** circular-economy advisor (`make`, `donate`, `sell`, `recycle`) with a **Partner Portal**:
1. After uploading and inspecting an object, the **Circular Path Advisor (CPA)** scores all four paths (`make`, `donate`, `sell`, `recycle`) based on item condition, category factors, hazard status, and the user's chosen goal (`balanced`, `money`, `help`, `eco`, `creative`).
2. Citizens can still follow the existing **Make** path (PFAR top-3 + plan), or publish a **Donate**, **Sell**, or **Recycle** listing.
3. Verified demo partners (**NGOs** for `donate`, **recyclers** for `recycle`, and **buyers/refurbishers** for `sell`) browse open listings in their matching city and send offers. The citizen can accept one offer (revealing the partner's `contact_note`), reject others, and mark the listing `completed` to update their impact totals.

### Circular Path Advisor (CPA) Scoring
- **Condition labels**: `good` (`damage_score < 0.3`), `fair` (`damage_score < 0.6`), and `poor` (`damage_score >= 0.6`).
- **Four path scores in $[0, 1]$**:
  - `make`: Uses `s_make` (best stored PFAR score for the item, defaulting to `0.5` if ideas have not been generated yet).
  - `donate`, `sell`, `recycle`: Computed deterministically in `paths.py` from category factors (`path_factors.csv`), scrap material rates (`scrap_rates.csv`), item `damage_score`, goal multipliers (`balanced`, `money`, `help`, `eco`, `creative`), and `tools/co2.py` emission factors.
- **Hazard safety gate**: If `hazard_level == "block"` (e.g., swollen lithium battery, asbestos, lead paint), `safe_mode` is `true` — `make`, `donate`, and `sell` are blocked/excluded and **only `recycle`** is returned alongside hazard disposal guidance.
- **Price & scrap bands**: Estimated resale (`sell_price_band`) and scrap (`recycle_value_band`) ranges are computed deterministically from CSV lookup tables and rounded cleanly (no LLM price guessing).

### New Database Tables & Columns
1. **`users`**: Stores citizen and partner accounts (`id`, `email`, `password_hash`, `role` in `citizen | partner`, `org_name`, `org_type` in `ngo | recycler | buyer`, `city`, `verified` flag, `created_at`).
2. **`listings`**: Stores published item listings (`id`, `user_id`, `item_id`, `path` in `donate | sell | recycle`, `title`, `description`, `city`, `price_expected_inr`, `co2e_saved_kg`, `status` in `open | claimed | completed | cancelled`, `created_at`).
3. **`offers`**: Stores partner offers on listings (`id`, `listing_id`, `partner_id`, `message`, `offer_price_inr`, `contact_note`, `status` in `pending | accepted | rejected`, `created_at`).
4. **Column additions**: Nullable `user_id` on `items` to link uploaded items to logged-in citizens.

### New API Endpoints
| Method & Endpoint | Purpose |
| :--- | :--- |
| `POST /api/auth/register` | Register a `citizen` or `partner` (`verified=0` initially for partners; hashes password with PBKDF2-HMAC). |
| `POST /api/auth/login` | Authenticate user and return JWT bearer token. |
| `GET /api/auth/me` | Return current user profile (never includes `password_hash`). |
| `POST /api/paths/advise` | Return CPA scores, price/scrap bands, CO2e savings, and `why` reasons for all 4 paths (or `recycle` only on `block`). |
| `POST /api/listings` | Citizen creates a `donate`, `sell`, or `recycle` listing (refuses `donate`/`sell` with `400` if hazard is `block`). |
| `GET /api/listings/mine` | Citizen views their own listings. |
| `GET /api/listings` | Verified partner views open listings matching their `org_type` and `city` (privacy-stripped: no `user_id`, `email`, or name). |
| `GET /api/listings/{id}` | Fetch listing details. |
| `POST /api/listings/{id}/offers` | Verified partner sends one pending offer (`409` on duplicate). |
| `GET /api/listings/{id}/offers` | Listing owner views offers (`contact_note` is `null` until accepted). |
| `POST /api/offers/{id}/accept` | Owner accepts one offer, auto-rejects others, sets listing to `claimed`, and reveals `contact_note`. |
| `POST /api/offers/{id}/reject` | Owner rejects a pending offer. |
| `POST /api/listings/{id}/complete` | Owner marks a `claimed` listing as `completed`. |
| `GET /api/offers/mine` | Partner views their submitted offers and statuses. |
| `GET /api/impact` | Returns `{plans_made, donated, sold, recycled, co2e_saved_kg_total, inr_value_total}`. |

### New Files (Phase 2)
- **Backend modules & routers**: `backend/app/auth.py`, `backend/app/paths.py`, `backend/app/agents/path_writer.py`, `backend/app/routers/auth.py`, `backend/app/routers/listings.py`, `backend/app/routers/paths.py`, `backend/app/routers/impact.py`.
- **Backend data & scripts**: `backend/data/path_factors.csv`, `backend/data/scrap_rates.csv`, `backend/data/path_guidance.json`, `backend/scripts/check_path_data.py`, `backend/scripts/seed_partners.py`, `backend/scripts/verify_partner.py`.
- **Frontend**: `frontend/src/context/AuthContext.tsx`, `frontend/src/mock/`, and pages for `/login`, `/register`, `/paths`, `/paths/donate`, `/paths/sell`, `/paths/recycle`, `/my-listings`, `/partner`, and `/impact`.

### 8 Phase 2 Viva Questions & 2-Line Answers

1. **Why does SecondLife AI offer four paths instead of only DIY upcycling?**
   Not every user has the time, tools, or interest to build something new, and some items are better suited for direct reuse, donation, resale, or safe recycling. Supporting all four paths (`make`, `donate`, `sell`, `recycle`) keeps more items in circular use.
2. **How does the Circular Path Advisor (CPA) score the four paths?**
   CPA combines item condition (`damage_score`), category suitability factors (`path_factors.csv`), scrap rates (`scrap_rates.csv`), the best PFAR score (`s_make`), and the user's goal multiplier (`balanced`, `money`, `help`, `eco`, `creative`). All numbers come from deterministic formulas and CSV tables rather than LLM guesses.
3. **Why are hazardous items restricted to the `recycle` path only?**
   Items flagged as `block` by `hazard.py` (such as swollen lithium batteries or lead-painted wood) pose health, fire, or toxic risks if repaired, donated, or resold. Blocking `make`, `donate`, and `sell` ensures the system only directs users to safe, specialized recycling streams.
4. **How do roles and privacy protections work between citizens and partners?**
   Citizens and partners authenticate via JWT with role-checked endpoints (`citizen` vs. verified `partner`). Partner listing feeds strip citizen `user_id`, `email`, and name, show `city` only, and hide a partner's `contact_note` from the citizen until an offer is accepted.
5. **Why are there no online payments in Phase 2?**
   Handling real money introduces payment gateway compliance, escrow, and fraud risks that are out of scope for a mini-project demo. Instead, citizens and buyers agree on an indicative INR price and coordinate offline only after an offer is accepted.
6. **How are partner organisations verified?**
   New partner registrations start unverified (`verified = 0`) and receive a `403` if they attempt to browse listings or send offers. An administrator verifies demo accounts using `backend/scripts/verify_partner.py <email>` (or `seed_partners.py` for demo seeding).
7. **What are the main limitations of Phase 2?**
   Partner accounts are demo accounts rather than real vetted NGOs or recyclers, resale and scrap rates are indicative local estimates, and verification is manual. There is also no live map matching or in-app real-time chat.
8. **What is the future work for Phase 2?**
   Future versions can add document-based KYC onboarding for real NGOs and recyclers, geolocation radius matching, live scrap/resale market feeds, and optional UPI/escrow integration.

---

## 12. Phase 3: Marketplace

### Overview
The **Marketplace** is a public local second-hand board where citizens can browse items that other citizens are selling and send a **buy request** (reusing the existing `listings` and `offers` tables):
- **What appears**: Only `open` `sell` listings from other users (`hidden = 0`), never hazard-blocked items and never your own listings.
- **Fair-price badge**: Each listing compares `price_expected_inr` against the deterministic `paths.sell_price_band` (`[lo, hi]`) and shows `good_deal` (at or below `lo`), `fair` (inside `[lo, hi]`), or `high` (above `hi`).
- **Privacy rules**: Browsing is public, while sending a buy request or reporting requires login. Listings only display `"Sold by <first name> in <city>"` (no email, phone, or street address), and a buyer's `contact_note` is revealed to the seller only after the seller accepts the buy request. No payments happen in the app; deals are completed offline with a safety tip to meet in a public place.
- **Search & filters**: Keyword search uses BM25 (already in the project) over `title`, `description`, and `category`, with filters for `category`, `city`, `max_price`, and `condition`, plus sorting by newest or price.
- **Polling feed**: The frontend polls `GET /api/market/new_count?since=<ISO time>` every 20 seconds to show an `"N new items"` banner without needing WebSockets.

### 4 Marketplace Viva Questions & 2-Line Answers

1. **Why are there no online payments in the Marketplace?**
   Adding payment gateways, escrow, and dispute handling creates financial and compliance risks outside the scope of a mini-project. Instead, buyers and sellers coordinate offline after a buy request is accepted, with a reminder to meet in a public place.
2. **How is the fair-price badge decided?**
   It compares the seller's asking price (`price_expected_inr`) against the deterministic `sell_price_band` (`[lo, hi]`) from `paths.py` and `path_factors.csv`. Prices at or below `lo` are labeled `good_deal`, prices within the band are `fair`, and prices above `hi` are `high`.
3. **How does Marketplace search work?**
   Keyword queries run BM25 (already used in Phase 1 retrieval) across each listing's `title`, `description`, and `category` to rank relevant matches. Results can also be filtered by `category`, `city`, `max_price`, and `condition`, and sorted by newest or price.
4. **How is abuse or spam handled on the Marketplace?**
   Logged-in users can click **Report** (`POST /api/market/{id}/report`) to flag an inappropriate listing in the `reports` table. Once a listing reaches 3 reports, it is automatically hidden (`listings.hidden = 1`) from the public feed until reviewed and restored by an admin script, alongside existing rate limits.
