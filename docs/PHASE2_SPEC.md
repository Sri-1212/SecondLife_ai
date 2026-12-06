PHASE 2 – "Four Paths" (Make / Donate / Sell / Recycle) + Partner Portal

## 0. Honest scope check (read first)
Phase 1 (upload -> ideas -> plan) is done. Phase 2 is roughly **another 1.5 to 2 days of work for 3 people**. It is a good idea because it makes the project different from "recycle-only" apps, but only if we keep it **small and working**. Rules:
- No payments, no maps, no real-time chat, no live partner verification. Only: login, listings, offers, accept/reject.
- Partners in the demo are **demo accounts**. Do not claim real NGOs.
- If time runs short, use the **cut list** (section 6). A smaller working Phase 2 beats a big broken one.
- Do **not** break Phase 1. Every prompt ends with "run all tests".

## 1. Who does what
| Person | Branch | Prompts |
|---|---|---|
| **Srilakshmi (lead)** | `feature/p2-data-docs` | 17 (spec + docs), 18 (data files), 26 (integration test), docs/report/demo, merging PRs |
| **Friend 1 (backend)** | `feature/p2-backend` | 19 (auth), 20 (path advisor), 21 (listings and offers), 22 (impact + tests) |
| **Friend 2 (frontend)** | `feature/p2-frontend` | 23 (auth UI), 24 (paths UI), 25 (partner and my-listings UI) |

**Order and parallel work**
1. Srilakshmi does 17 and 18 first (about 1 hour). **Merge to main**, everyone pulls.
2. Friend 1 does 19 -> 20 -> 21 -> 22 in order.
3. Friend 2 starts 23 at the same time. The frontend can build against the API contract in `docs/PHASE2_SPEC.md`; until the backend is merged, Friend 2 uses small mock data in `frontend/src/mock/` (the prompts say so). When Friend 1's PRs are merged, Friend 2 pulls `main` and switches to the real API.
4. Srilakshmi merges PRs in order: 17/18, then backend 19, 20, 21, 22, then frontend. After each merge everyone runs the UPDATE steps (git checkout main, git pull, pip install / npm install).
5. Prompt 26 (integration test) when everything is merged.

For every prompt: ONE at a time, branch first, check, commit, push, screenshot to the group.
Start of every prompt, add: *"Do not read or print backend/.env. Do not run git commands. Stay in your folder (backend or frontend) as stated."*

---
## PROMPT 17 – Srilakshmi: put the spec and docs in the repo
🧑 MANUAL first:
```
git checkout main
git pull
git checkout -b feature/p2-data-docs
```
Copy `PHASE2_SPEC.md` from this pack into `docs/PHASE2_SPEC.md`.

🤖 **PASTE:**
```
Read AGENTS.md and docs/DECISIONS_AND_FLOW.md and docs/PHASE2_SPEC.md. Do Prompt 17 only (docs only, no code).
1. Update AGENTS.md: add a "Phase 2" section: the app now has four paths (make, donate, sell, recycle) and a partner portal; docs/PHASE2_SPEC.md is the contract for tables, endpoints, roles and scoring; privacy rules (no payments, city only, contact note only after accept, demo partners only); passwords must be hashed; never commit secrets.
2. Update docs/DECISIONS_AND_FLOW.md: add a new section "Phase 2: Four Paths and Partner Portal" summarising the spec in simple language, the CPA scoring formulas, the new tables, new endpoints, new files (backend/app/auth.py, backend/app/paths.py, backend/app/routers/auth.py, listings.py, paths.py, impact.py; data files; frontend pages) and add 8 new viva questions with 2-line answers (why four paths, how CPA scores, why hazard items only go to recycle, how roles and privacy work, why no payments, how partners are verified, limitations, future work).
Do not change any other file.
```
✅ CHECK: open both docs, read them. Commit:
```
git add .
git commit -m "P17 phase 2 spec and docs"
git push -u origin feature/p2-data-docs
```

---
## PROMPT 18 – Srilakshmi: data files for the paths
🤖 **PASTE:**
```
Read AGENTS.md, docs/DECISIONS_AND_FLOW.md and docs/PHASE2_SPEC.md (sections 4 and 5). Do Prompt 18 only (data files and a checker, no app code).
1. backend/data/path_factors.csv with columns category,donate_factor,recycle_factor,resale_low_inr,resale_high_inr for ALL categories used by perception: furniture, glassware, textile, electronics, plastic, metal, wood, paper, other. Use factors 0-1 and realistic Indian second-hand price ranges in whole rupees for an item in GOOD condition (electronics only for items that are not hazard-blocked).
2. backend/data/scrap_rates.csv with columns material,inr_per_kg_lo,inr_per_kg_hi for wood, glass, plastic_pet, plastic_hdpe, steel, aluminium, copper, cotton_textile, paper_cardboard, ceramic, rubber, iron. Indicative values.
3. backend/data/path_guidance.json: for each category: accepting_org_types[] (generic words only: school, shelter, community library, anganwadi, community centre...), donate_prep[] (3-4 steps), donate_not_if[] (2-3 conditions), recycle_stream (one of: dry waste, e-waste, metal scrap, glass, textile, paper), recycle_prep[] (3 steps), sell_tips[] (3 tips). NO real organisation names, phone numbers or websites.
4. backend/scripts/check_path_data.py: validates files (all categories present, numbers sane, low <= high, factors between 0 and 1, JSON keys complete) and prints PASSED/FAILED.
5. Append to docs/DATA_NOTES.md a section for these files saying the values are indicative and must be verified by the team with a local scrap dealer, a public second-hand price check and the date.
Run the checker and fix problems. Do not touch other files.
```
🧑 **MANUAL (about 1 hour, important):** ask a local scrap shop (kabadiwala) for current rates for 5-6 materials, check 8-10 second-hand prices (OLX, Facebook Marketplace, local shop), edit the CSVs, and write date + source in `docs/DATA_NOTES.md`. This is real evidence for your report.

✅ CHECK: `cd backend`, `.\.venv\Scripts\python.exe scripts\check_path_data.py` -> PASSED. Commit, push, open PR, **merge to main**, then tell the group to pull.
```
git add .
git commit -m "P18 path data files"
git push
```

---
## PROMPT 19 – Friend 1 (BACKEND): login, roles, JWT
🧑 Setup: `git checkout main`, `git pull`, `git checkout -b feature/p2-backend`. Add `PyJWT` to the requirements through the prompt below.

🤖 **PASTE:**
```
Read AGENTS.md, docs/DECISIONS_AND_FLOW.md and docs/PHASE2_SPEC.md (sections 2, 3, 6 Auth). Do Prompt 19 only (BACKEND only).
1. Add PyJWT to backend/requirements.txt and install it in the venv.
2. backend/app/config.py: add JWT_SECRET (read from .env; if missing, generate a random secret at startup and log a warning that tokens will reset) and JWT_EXPIRE_HOURS (default 24). Add JWT_SECRET= to backend/.env.example (empty). Never print secrets.
3. backend/app/db.py: add tables users, listings, offers exactly as in the spec section 3, and a nullable user_id column on items (migrate existing SQLite DB safely with PRAGMA table_info + ALTER TABLE). Add small helper functions for users (create_user, get_user_by_email, get_user).
4. backend/app/auth.py: password hashing with hashlib.pbkdf2_hmac (sha256, random salt, 200000 iterations, stored as salt$hash), verify with constant-time compare; create_token(user), decode_token; FastAPI dependencies get_current_user (required), get_optional_user, require_role("citizen"), require_verified_partner.
5. backend/app/routers/auth.py: POST /api/auth/register, POST /api/auth/login, GET /api/auth/me per the spec. Validate email format, password length >= 8, role in (citizen, partner), partners must give org_name, org_type (ngo|recycler|buyer) and city. Duplicate email -> 409. Wrong login -> 401 with a generic message. Partners are created with verified=0. NEVER return password_hash. Include the router in main.py.
6. Rate-limit /api/auth/* to 10 requests per minute per IP (simple in-memory).
7. backend/scripts/seed_partners.py and backend/scripts/verify_partner.py <email> as described in spec section 8. The seed script prints the demo password once and does not store it in a file.
8. backend/tests/test_auth.py: register, login, wrong password, duplicate email, /me with and without token, partner unverified, password hash is not the plain password, expired token rejected.
Run all tests and report the count.
```
✅ CHECK: `.\.venv\Scripts\pytest -q` all green. In /docs: register a citizen, login, click Authorize (paste the token), call `/api/auth/me`. Commit `P19 auth`, push, PR.

---
## PROMPT 20 – Friend 1 (BACKEND): Circular Path Advisor
🤖 **PASTE:**
```
Read AGENTS.md, docs/DECISIONS_AND_FLOW.md and docs/PHASE2_SPEC.md (sections 1, 4, 5, 6 Paths). Do Prompt 20 only (BACKEND only).
1. backend/app/paths.py: load path_factors.csv, scrap_rates.csv, path_guidance.json (cached). Pure functions (no LLM, no DB) for: condition_label(damage_score) (good <0.3, fair <0.6, poor otherwise); score_paths(report, hazard_level, goal, s_make) implementing exactly the CPA formulas in section 5 (including goal multipliers and hazard rules); sell_price_band(report); recycle_value_band(report); co2_for_path(report, path) using tools/co2.py factors and the assumptions in the spec; why_sentences(path, numbers) producing plain sentences from the numbers.
2. backend/app/agents/path_writer.py: using llm.generate_json, write ONLY text: suggested_title and suggested_description for a sell/donate listing, plus a short friendly donate/recycle prep checklist that must be chosen/rephrased from the path_guidance.json items for that category (do not invent new organisations or numbers). On any LLM failure fall back to template text built from the object name and condition (the endpoint must not fail because of the LLM).
3. backend/app/routers/paths.py: POST /api/paths/advise {item_id, goal, city?} exactly as in the spec. Get s_make from the best stored PFAR score for that item if ideas exist (else 0.5). If the item's hazard level is block: return safe_mode true with only the recycle path and the hazard guidance. Include the router in main.py.
4. backend/tests/test_paths.py (no API calls): hazard block -> only recycle; good condition textile and goal help -> donate ranks first; high damage metal -> recycle high; goal money boosts sell; price band rounding to 10; scores within 0-1; scrap band low <= high.
Run all tests and report.
```
✅ CHECK: pytest green. In /docs call `/api/paths/advise` for the wooden chair and for the power bank (should be safe_mode). Try goals money / help / eco and see the recommendation change. Screenshot for the report. Commit `P20 path advisor`, push.

---
## PROMPT 21 – Friend 1 (BACKEND): listings and offers
🤖 **PASTE:**
```
Read AGENTS.md, docs/DECISIONS_AND_FLOW.md and docs/PHASE2_SPEC.md (sections 2, 3, 6 Listings). Do Prompt 21 only (BACKEND only). Auth already exists.
1. backend/app/routers/listings.py with all listing and offer endpoints in the spec (create, mine, list for partners, detail, create offer, list offers for owner, accept, reject, complete, offers/mine).
2. Rules to enforce on the SERVER (not only the UI):
   - Only a logged-in citizen can create a listing, only for an item that belongs to them (items.user_id; if the item has no user_id yet, attach it to the current user).
   - donate/sell listings are refused (400) if the item's hazard level is block; recycle is allowed.
   - A verified partner sees only open listings whose path matches org_type (ngo->donate, recycler->recycle, buyer->sell) AND whose city matches (case-insensitive) unless ?city= given. Listing responses for partners must NOT contain user_id, email or name.
   - An unverified partner gets 403 with a clear message.
   - A partner can send one pending offer per listing (409 on duplicate).
   - Only the owner can see offers, accept, reject or complete. Accepting one offer rejects the rest and sets the listing to claimed. contact_note of an offer is hidden (null) for the owner until that offer is accepted.
   - Invalid state changes (accept on non-pending, complete on non-claimed) -> 409.
   - Sanitise text lengths (title <= 100, description <= 1000, message <= 500, contact_note <= 200).
3. backend/tests/test_listings.py: full happy path (citizen -> listing -> partner offer -> accept -> complete) plus every rule above (hazard donate refused, wrong city invisible, unverified 403, duplicate offer 409, privacy of partner view, other citizen cannot accept).
Run all tests and report.
```
✅ CHECK: pytest green. Run `python scripts/seed_partners.py` and test the full flow once in /docs with Authorize (two tokens: citizen and demo partner). Commit `P21 listings`, push, PR.

---
## PROMPT 22 – Friend 1 (BACKEND): impact numbers + hardening
🤖 **PASTE:**
```
Read AGENTS.md, docs/DECISIONS_AND_FLOW.md and docs/PHASE2_SPEC.md. Do Prompt 22 only (BACKEND only).
1. backend/app/routers/impact.py: GET /api/impact returning {plans_made, donated, sold, recycled, co2e_saved_kg_total, inr_value_total} computed from plans (existing) and completed listings (donated/sold/recycled counts; CO2 from tools/paths co2_for_path stored at listing creation in a new nullable column co2e_saved_kg on listings; inr value from price_expected_inr for sold). Works for a logged-in user (by user_id) or an anonymous session (by session_id query). Update /api/history to include a 'listings' list for logged-in users.
2. Make sure existing Phase 1 endpoints still work for anonymous users and that logged-in users have items attached (user_id).
3. Add basic protections: file-based CORS origins from env (default http://localhost:5173), request size limits unchanged, consistent JSON errors, and make sure no endpoint leaks password_hash or other users' data.
4. backend/tests/test_impact.py and an end-to-end test tests/test_phase2_flow.py in MOCK_LLM mode: analyze (mock) -> advise -> create listing -> partner offer -> accept -> complete -> impact increments.
Run the whole test suite and report the count.
```
✅ CHECK: pytest green; screenshot the pytest output and one `/api/impact` response. Commit `P22 impact`, push, PR. **Backend of Phase 2 is complete.**

---
## PROMPT 23 – Friend 2 (FRONTEND): login, register, role-aware navbar
🧑 Setup: `git checkout main`, `git pull`, `git checkout -b feature/p2-frontend`. Until the backend is merged, the agent builds with a switch `VITE_USE_MOCK=true` in `frontend/.env` (not committed).

🤖 **PASTE:**
```
Read AGENTS.md, docs/DECISIONS_AND_FLOW.md and docs/PHASE2_SPEC.md (sections 2, 6, 7). Do Prompt 23 only (FRONTEND only; the backend folder must stay unchanged).
1. types.ts: add User, AuthResponse, PathAdvice, PathResult, Listing, Offer, ImpactSummary types matching the spec.
2. api.ts: add register, login, me, adviseePaths (name it advisePaths), createListing, myListings, partnerListings, createOffer, listingOffers, acceptOffer, rejectOffer, completeListing, myOffers, getImpact. Send Authorization: Bearer <token> when a token exists. If import.meta.env.VITE_USE_MOCK === 'true', return realistic mock data from src/mock/*.ts instead of calling the server, so I can work before the backend is merged.
3. context/AuthContext.tsx: stores user and token (token in localStorage inside try/catch), login/logout functions, loads /me on start, exposes role and verified flag.
4. Pages: /login and /register (register has a role toggle Citizen or Partner; Partner shows org name, org type (NGO / Recycler / Buyer or Refurbisher) and city; citizens give city). Clear validation messages. After login, citizens go to /, partners go to /partner.
5. Navbar: shows Login/Register when logged out; for citizen: Home, My listings, Impact, Logout; for partner: Partner dashboard, Logout. Add a ProtectedRoute component (redirect to /login) and a RoleRoute.
6. Show a yellow notice for unverified partners: 'Your organisation is waiting for verification by the SecondLife team'.
Mobile-first Tailwind, same look as the existing pages. Run npm run build and npm run lint, fix errors.
```
✅ CHECK: `npm run build` ok. With `VITE_USE_MOCK=true` you can open the login and register pages and switch roles. Commit `P23 auth ui`, push.

---
## PROMPT 24 – Friend 2 (FRONTEND): "Choose your path" screens
🤖 **PASTE:**
```
Read AGENTS.md, docs/DECISIONS_AND_FLOW.md and docs/PHASE2_SPEC.md (sections 1, 5, 6 Paths, 7). Do Prompt 24 only (FRONTEND only).
1. After a successful analysis (and after the safety banner), the Upload flow should lead to a new page /paths (instead of going straight to the profile). It calls advisePaths(item_id, goal) and shows FOUR cards: Make it (existing flow, button goes to /profile), Donate it, Sell it, Recycle it. Each card shows an icon, score bar, 2-3 'why' sentences, estimated value (Rs. range) if any, CO2 saved with its basis in small print, and a 'Recommended' badge on the best path. A goal selector at the top (Balanced, Earn money, Help someone, Save the planet, Be creative) re-calls the advisor.
2. If safe_mode is true: show only the Recycle card with the red safety banner and guidance, and a message that donating or selling this item is not safe.
3. Pages /paths/donate, /paths/sell, /paths/recycle: show the details (accepting org types, preparation checklist, what NOT to donate, selling tips, recycling stream and prep, value band), for Sell the suggested title and description in editable text fields, and a 'Publish listing' button. If the user is not logged in, the button sends them to /login and brings them back. On success show a confirmation with a link to /my-listings. Recycle and Donate listings also show 'Partners in your city will see this'.
4. Keep the existing Make flow untouched and add a 'Not sure? See all options' link on the Results page that goes to /paths.
5. Use mock data when VITE_USE_MOCK=true. Run npm run build and npm run lint.
```
✅ CHECK: build ok; in the browser (mock mode) upload -> /paths -> 4 cards -> each detail page -> publish button. Screenshot every page for the report. Commit `P24 paths ui`, push.

---
## PROMPT 25 – Friend 2 (FRONTEND): partner dashboard, my listings, impact
🤖 **PASTE:**
```
Read AGENTS.md, docs/DECISIONS_AND_FLOW.md and docs/PHASE2_SPEC.md (sections 2, 6 Listings, 7). Do Prompt 25 only (FRONTEND only).
1. /my-listings (citizen): list of the user's listings with path badge, status chip (open, claimed, completed, cancelled), offers count. Opening a listing shows the offers (partner organisation name, message, offer price, status). Buttons Accept / Reject on pending offers; after accept show the partner's contact note; button 'Mark completed' when status is claimed. Friendly empty states.
2. /partner (verified partner): tabs 'Open listings' and 'My offers'. Open listings show only what the API returns (title, description, category, condition, city, expected price, path) with a form to send an offer (message, optional price, contact note) and basic validation. 'My offers' shows status of each. Unverified partners see the waiting-for-verification notice and no listings.
3. /impact page: three-to-six stat tiles from getImpact (plans made, donated, sold, recycled, kg CO2e saved, Rs value) with a short explanatory line under each.
4. Add the 'Impact' summary line to the History page.
5. All pages work in mock mode and with the real API; handle 401 by logging out and redirecting to /login, show error toasts for 403/409 with readable messages. Run npm run build and npm run lint.
```
✅ CHECK: build ok; in mock mode go through citizen and partner screens. Commit `P25 partner ui`, push, PR.

---
## PROMPT 26 – Srilakshmi: integration test with the real API
🧑 After all PRs are merged and everyone has pulled: `git checkout main`, `git pull`. Backend: `pip install -r requirements.txt`, run `python scripts/seed_partners.py` (note the printed demo password). Frontend: `npm install`, **remove** `VITE_USE_MOCK` from `frontend/.env`.

🧑 **Manual end-to-end test (30 min). Tick each:**
- [ ] Register a citizen, login, logout, login again.
- [ ] Upload wooden chair photo -> condition card -> /paths shows four cards with a recommendation.
- [ ] Change the goal to "Earn money" and then "Help someone": the recommendation changes.
- [ ] Publish a Sell listing (city: use the city that matches a demo buyer).
- [ ] Login as the demo buyer: see the listing, send an offer with a contact note.
- [ ] Login as the citizen: see the offer, accept it, see the contact note, mark completed.
- [ ] /impact numbers increased.
- [ ] Power bank photo: only the Recycle path, no donate/sell. Trying to create a donate listing directly in /docs is refused.
- [ ] Partner of another type or city cannot see the listing.
- [ ] Unverified partner (register a new one) sees the waiting notice.
- [ ] Old flow still works: Make path -> profile -> 3 ideas -> plan -> rating -> "cheaper" chat.
- [ ] `pytest -q` green and `npm run build` ok.
Send bugs to the group with a screenshot and the exact error. Friend 1 fixes backend bugs, Friend 2 fixes frontend bugs, each on a small branch `fix/<name>`.

---
## 6. Cut list if time is short (cut from the bottom)
1. Keep: auth, path advisor, listings, offers, accept/complete, 4-path UI. (**Core**)
2. Cut first: impact page (keep history line only).
3. Cut next: partner "My offers" tab and the goal selector (use "balanced").
4. Cut next: sell price band and recycle value band (keep text only).
5. Never cut: hazard rule (block -> recycle only), privacy rules, tests.

## 7. Docs and report changes (Srilakshmi, 2 hours)
- **Abstract/Intro:** add one sentence: "The system also recommends whether the object should be made into something new, donated, sold or recycled, and connects the user with verified partner organisations."
- **New short section** in Chapter 4 (design) and 5 (methodology): *Circular Path Advisor* with the CPA formulas from `docs/PHASE2_SPEC.md` section 5, the roles table, and the 3 new tables in the ER diagram.
- **Chapter 6:** add the new endpoints and screenshots of /paths and the partner dashboard.
- **Chapter 7:** add tests for hazard-only-recycle, privacy of partner view, role checks.
- **Limitations:** partners are demo accounts, no payments, prices indicative, manual verification of partners.
- **SIH angle:** this turns the app into a small circular-economy marketplace (citizen -> NGO / recycler / buyer), which is a good scalability story.
- Update the viva sheet with the 8 new questions from Prompt 17.

## 8. New demo script (5 minutes)
1. Photo of a wooden chair -> condition report.
2. /paths: four options with a recommended one and reasons; switch the goal to "Earn money" and the recommendation changes.
3. Make path: top-3 ideas for a poor vs a rich user (the PFAR demo).
4. Publish a Sell listing; switch to a demo buyer and send an offer; switch back, accept, complete; show /impact.
5. Power bank photo: only the safe-recycle path.
6. Show tests passing and the architecture slide.
Backup: a screen recording of the full run.

---

## Phase 3: Marketplace

### Decisions

| Topic | Decision |
| :--- | :--- |
| Who can sell/buy | Any logged-in citizen (partners keep their own dashboard) |
| What appears in the feed | Open sell listings of others (never hazard-blocked items, never your own) |
| Browsing | Public, without login. Buying/contacting needs login |
| Search | Keyword search over title + description + category (BM25, already in the project), filters: category, city, max price, condition. Sort: newest, price low-high |
| "Live feed" | The page polls the server every 20 seconds and shows "N new items" (no websockets) |
| Seller display | "Sold by \<first name\> in \<city\>". No email, no phone, no address |
| Contact | Buyer sends a "buy request" (= an offer from a citizen) with a message and contact note. The note is shown to the seller only after the seller accepts, as before |
| Payment | None in the app. Deal is done offline. Show a safety tip: meet in a public place |
| Photos | The listing shows the item's photo through `GET /api/listings/{id}/image` (only for open sell listings) |
| Fair price | `fair_price_label`: `good_deal` if price <= band low, `fair` inside the band, `high` above the band. The band comes from `paths.sell_price_band` (table-based) |
| Abuse | A "Report" button stores a report; 3 reports hide a listing from the feed (admin script can restore it). Rate limits stay |

### Contract (Phase 3)

- `GET /api/market?query=&category=&city=&max_price=&condition=&sort=new|price_asc|price_desc&limit=20&offset=0` -> `{items:[{id,title,description,category,condition_label,city,price_expected_inr,fair_price_label,fair_band:[lo,hi],seller_first_name,created_at,image_url}], total}` (public)
- `GET /api/market/{id}` -> single item (public)
- `GET /api/market/new_count?since=<ISO time>` -> `{count}` (for the live "N new items" banner)
- `GET /api/listings/{id}/image` -> the image (only for open sell listings)
- `POST /api/market/{id}/buy-request` (login required, not the owner, one per listing) `{message, offer_price_inr?, contact_note}` -> offer (same table as partner offers, with `buyer_user_id` for citizens)
- `POST /api/market/{id}/report` (login required) `{reason}`
- `GET /api/offers/mine` now also returns the buy requests of citizens
- Table changes: `offers.partner_id` becomes nullable and gets `buyer_user_id`; new table `reports(id, listing_id, user_id, reason, created_at)`; `listings.hidden INTEGER DEFAULT 0`

