"""
SecondLife AI - Phase 2 smoke test (no AI credits needed).

How to use (from the repo root, backend venv active):
  1) In backend/.env set MOCK_LLM=true  and restart the backend (uvicorn).
  2) python scripts/smoke_test.py            (copy this file into backend/scripts/)
Optional:  python scripts/smoke_test.py --image path/to/photo.jpg --base http://localhost:8000/api --db secondlife.db

It walks through: register -> login -> analyze -> advise -> listing -> partner offer
-> accept -> complete -> impact, and checks the privacy and role rules.
It prints PASS/FAIL for every check and exits with code 1 if anything failed.
"""
import argparse, io, sqlite3, sys, time, uuid
import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://localhost:8000/api")
ap.add_argument("--image", default=None)
ap.add_argument("--db", default="secondlife.db")   # path to the SQLite file (run from backend/ folder)
ap.add_argument("--city", default="Bengaluru")
args = ap.parse_args()

BASE = args.base.rstrip("/")
PW = "TestPass#123"
RUN = uuid.uuid4().hex[:6]
failed = 0


def check(name, cond, detail=""):
    global failed
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else f"   -> {detail}"))
    if not cond:
        failed += 1


def hdr(tok):
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def image_bytes():
    if args.image:
        return open(args.image, "rb").read(), "image/jpeg" if args.image.lower().endswith((".jpg", ".jpeg")) else "image/png"
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (600, 450), (150, 100, 60))
    d = ImageDraw.Draw(img)
    for i in range(0, 600, 60):
        d.rectangle([i, 0, i + 30, 450], fill=(120, 80, 45))
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    return buf.getvalue(), "image/jpeg"


def verify_in_db(email):
    con = sqlite3.connect(args.db)
    con.execute("UPDATE users SET verified=1 WHERE email=?", (email,))
    con.commit()
    con.close()


c = httpx.Client(timeout=120)

# ---- health
try:
    r = c.get(BASE.replace("/api", "") + "/health")
    check("backend is running (/health)", r.status_code == 200, r.text)
except Exception as e:
    print("FAIL  cannot reach backend:", e)
    sys.exit(1)

# ---- citizens
cit_email = f"cit_{RUN}@test.com"
r = c.post(f"{BASE}/auth/register", json={"email": cit_email, "password": PW, "name": "Test Citizen", "role": "citizen", "city": args.city})
check("citizen registers", r.status_code in (200, 201), r.text)
r = c.post(f"{BASE}/auth/register", json={"email": cit_email, "password": PW, "name": "Test Citizen", "role": "citizen", "city": args.city})
check("duplicate email -> 409", r.status_code == 409, r.status_code)
r = c.post(f"{BASE}/auth/login", json={"email": cit_email, "password": "wrongpass1"})
check("wrong password -> 401", r.status_code == 401, r.status_code)
r = c.post(f"{BASE}/auth/login", json={"email": cit_email, "password": PW})
check("citizen logs in", r.status_code == 200 and "token" in r.json(), r.text)
tok = r.json().get("token")
me = c.get(f"{BASE}/auth/me", headers=hdr(tok))
check("/auth/me works and hides password_hash", me.status_code == 200 and "password_hash" not in me.text, me.text)
check("/auth/me without token -> 401", c.get(f"{BASE}/auth/me").status_code == 401)

other_email = f"cit2_{RUN}@test.com"
r = c.post(f"{BASE}/auth/register", json={"email": other_email, "password": PW, "name": "Other Citizen", "role": "citizen", "city": args.city})
tok_other = r.json().get("token")

# ---- analyze + advise
data, mime = image_bytes()
r = c.post(f"{BASE}/analyze", files={"file": ("test.jpg", data, mime)}, headers=hdr(tok))
check("analyze works", r.status_code == 200 and "item_id" in r.json(), r.text[:300])
item_id = r.json().get("item_id")

r = c.post(f"{BASE}/paths/advise", json={"item_id": item_id, "goal": "money", "city": args.city}, headers=hdr(tok))
check("paths/advise works", r.status_code == 200, r.text[:300])
adv = r.json() if r.status_code == 200 else {}
names = {p.get("path") for p in adv.get("paths", [])}
if not adv.get("safe_mode"):
    check("four paths returned", names == {"make", "donate", "sell", "recycle"}, names)
check("a recommendation exists", bool(adv.get("recommended")), adv.get("recommended"))
r2 = c.post(f"{BASE}/paths/advise", json={"item_id": item_id, "goal": "help", "city": args.city}, headers=hdr(tok))
check("goal changes are accepted", r2.status_code == 200, r2.text[:200])

# ---- listing
r = c.post(f"{BASE}/listings", json={"item_id": item_id, "path": "sell", "title": "Wooden item for sale", "description": "Good condition, smoke test", "price_expected_inr": 300}, headers=hdr(tok))
check("citizen creates sell listing", r.status_code in (200, 201), r.text[:300])
listing = r.json() if r.status_code in (200, 201) else {}
lid = listing.get("id")
check("listing without login refused", c.post(f"{BASE}/listings", json={"item_id": item_id, "path": "sell", "title": "x", "description": "y"}).status_code == 401)

# ---- partners
buyer_email = f"buyer_{RUN}@test.com"
r = c.post(f"{BASE}/auth/register", json={"email": buyer_email, "password": PW, "name": "Test Buyer", "role": "partner", "org_name": "DEMO Test Buyer", "org_type": "buyer", "city": args.city})
check("buyer partner registers (unverified)", r.status_code in (200, 201), r.text)
tok_b = r.json().get("token")
r = c.get(f"{BASE}/listings", headers=hdr(tok_b))
check("unverified partner is refused (403)", r.status_code == 403, r.status_code)
verify_in_db(buyer_email)
r = c.post(f"{BASE}/auth/login", json={"email": buyer_email, "password": PW})
tok_b = r.json().get("token")
r = c.get(f"{BASE}/listings", headers=hdr(tok_b))
check("verified buyer sees listings", r.status_code == 200, r.text[:200])
rows = r.json() if r.status_code == 200 else []
rows = rows.get("listings", rows) if isinstance(rows, dict) else rows
check("buyer sees the new sell listing", any(x.get("id") == lid for x in rows), "listing not in list")
check("partner view hides seller identity", all(k not in str(rows) for k in ("user_id", cit_email)), "identity leaked")

# recycler must NOT see a sell listing
rec_email = f"rec_{RUN}@test.com"
r = c.post(f"{BASE}/auth/register", json={"email": rec_email, "password": PW, "name": "Test Recycler", "role": "partner", "org_name": "DEMO Recycler", "org_type": "recycler", "city": args.city})
verify_in_db(rec_email)
tok_r = c.post(f"{BASE}/auth/login", json={"email": rec_email, "password": PW}).json().get("token")
r = c.get(f"{BASE}/listings", headers=hdr(tok_r))
rows_r = r.json() if r.status_code == 200 else []
rows_r = rows_r.get("listings", rows_r) if isinstance(rows_r, dict) else rows_r
check("recycler does NOT see a sell listing", all(x.get("id") != lid for x in rows_r), "wrong path visible")

# ---- offer flow
r = c.post(f"{BASE}/listings/{lid}/offers", json={"message": "I can buy it", "offer_price_inr": 250, "contact_note": "Call after 5pm: 90000 00000"}, headers=hdr(tok_b))
check("buyer sends an offer", r.status_code in (200, 201), r.text[:200])
offer_id = r.json().get("id") if r.status_code in (200, 201) else None
r = c.post(f"{BASE}/listings/{lid}/offers", json={"message": "again", "contact_note": "x"}, headers=hdr(tok_b))
check("duplicate offer -> 409", r.status_code == 409, r.status_code)

r = c.get(f"{BASE}/listings/{lid}/offers", headers=hdr(tok))
offs = r.json() if r.status_code == 200 else []
offs = offs.get("offers", offs) if isinstance(offs, dict) else offs
check("owner sees the offer", len(offs) >= 1, r.text[:200])
check("contact note hidden before accept", all(not o.get("contact_note") for o in offs), offs)
check("another citizen cannot see offers", c.get(f"{BASE}/listings/{lid}/offers", headers=hdr(tok_other)).status_code in (403, 404))
check("another citizen cannot accept", c.post(f"{BASE}/offers/{offer_id}/accept", headers=hdr(tok_other)).status_code in (403, 404))

r = c.post(f"{BASE}/offers/{offer_id}/accept", headers=hdr(tok))
check("owner accepts the offer", r.status_code == 200, r.text[:200])
r = c.get(f"{BASE}/listings/{lid}/offers", headers=hdr(tok))
offs = r.json() if r.status_code == 200 else []
offs = offs.get("offers", offs) if isinstance(offs, dict) else offs
check("contact note visible after accept", any(o.get("contact_note") for o in offs), offs)
r = c.post(f"{BASE}/offers/{offer_id}/accept", headers=hdr(tok))
check("accepting twice -> 409", r.status_code == 409, r.status_code)
r = c.post(f"{BASE}/listings/{lid}/complete", headers=hdr(tok))
check("owner completes the listing", r.status_code == 200, r.text[:200])

# ---- impact
r = c.get(f"{BASE}/impact", headers=hdr(tok))
imp = r.json() if r.status_code == 200 else {}
check("impact shows 1+ sold", r.status_code == 200 and imp.get("sold", 0) >= 1, r.text[:200])

# ---- phase 1 still works
prof = {"budget_inr": 300, "tools": ["hammer", "sandpaper"], "skill": 0, "time_hours": 2, "preferences": ["plants"], "owned_materials": [], "forbidden_tools": []}
r = c.post(f"{BASE}/ideas", json={"item_id": item_id, "profile": prof}, headers=hdr(tok))
check("old flow: /ideas works", r.status_code == 200 and len(r.json().get("ranked", [])) > 0, r.text[:200])
if r.status_code == 200 and r.json().get("ranked"):
    iid = r.json()["ranked"][0]["idea"]["id"]
    r = c.post(f"{BASE}/plan", json={"item_id": item_id, "idea_id": iid, "profile": prof, "language": "en"}, headers=hdr(tok))
    check("old flow: /plan works", r.status_code == 200 and "cost_hi" in r.text, r.text[:200])
r = c.post(f"{BASE}/refine", json={"item_id": item_id, "message": "cheaper", "profile": prof}, headers=hdr(tok))
check("old flow: /refine (cheaper) works", r.status_code == 200, r.text[:200])

print("\n" + ("ALL CHECKS PASSED" if failed == 0 else f"{failed} CHECK(S) FAILED"))
sys.exit(1 if failed else 0)
