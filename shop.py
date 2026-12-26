"""Commerce rules. Every guardrail lives here, so API, MCP and agent share it."""
import json, math, os, sqlite3, secrets, time, hashlib

load = lambda f: json.load(open(os.path.join(os.path.dirname(__file__), "data", f)))
R = {r["id"]: r for r in load("restaurants.json")}
D = {d["id"]: d for d in load("dishes.json")}
db = sqlite3.connect(os.getenv("DB", "genie.db"), check_same_thread=False)
db.execute("create table if not exists users(token text primary key, email text unique, pw text, state text)")
STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

class Refused(ValueError): pass

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()

def create_user(profile, email=None, pw=None):
    city = profile.get("city") or "Bengaluru"
    local = [r for r in R.values() if r["city"] == city]
    if not local: raise Refused("Unsupported city")
    if profile.get("diet") not in ("veg", "jain", "eggetarian", "nonveg"): raise Refused("Invalid diet")
    p = {"diet": profile["diet"], "allergens": [a.lower().strip() for a in profile.get("allergens", [])],
         "city": city, "budget": profile.get("budget") or 500, "address": profile.get("address", ""),
         "lat": profile.get("lat") or sum(r["lat"] for r in local) / len(local),
         "lng": profile.get("lng") or sum(r["lng"] for r in local) / len(local)}
    token = secrets.token_urlsafe(32)
    db.execute("insert into users values(?,?,?,?)", (token, email, pw and hash_pw(pw),
               json.dumps({"profile": p, "cart": {}, "preview": None, "orders": {}})))
    db.commit()
    return token

def state(token):
    row = db.execute("select state from users where token=?", (token,)).fetchone()
    if not row: raise Refused("Invalid token")
    return json.loads(row[0])

def save(token, s):
    db.execute("update users set state=? where token=?", (json.dumps(s), token)); db.commit()

def unsafe(d, p):
    hit = set(p["allergens"]) & {a.lower() for a in d["allergens"]}
    if hit: return "contains " + ", ".join(sorted(hit))
    ok = {"nonveg": True, "veg": d["veg_type"] == "veg", "eggetarian": d["veg_type"] in ("veg", "egg"),
          "jain": d["veg_type"] == "veg" and d["jain_friendly"]}[p["diet"]]
    return None if ok else f"breaks {p['diet']} diet"

def travel(r, p):  # haversine distance at 20 km/h, in minutes
    a, b, c, e = map(math.radians, (r["lat"], r["lng"], p["lat"], p["lng"]))
    h = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((e-b)/2)**2
    return math.ceil(12742 * math.asin(math.sqrt(h)) * 3)

def public(r, p):  # description is deliberately never returned (prompt injection)
    return {k: r[k] for k in ("id", "name", "city", "cuisine", "rating", "is_open")} | {"travel_minutes": travel(r, p)}

def dish(d, p):
    return d | {"eta_minutes": d["prep_minutes"] + travel(R[d["restaurant_id"]], p)}

def search_restaurants(t, cuisine=None, max_price=None, min_rating=0, max_eta=None, min_spice=0, veg_only=False, query=None):    
    p = state(t)["profile"]; out = []
    for r in R.values():
        if r["city"] != p["city"] or not r["is_open"] or r["rating"] < min_rating: continue
        if cuisine and cuisine.lower() not in r["cuisine"].lower(): continue
        m = [dish(d, p) for d in D.values() if d["restaurant_id"] == r["id"] and not unsafe(d, p)
             and d["spice_level"] >= min_spice and (not veg_only or d["veg_type"] == "veg")
             and (not query or query.lower().replace(" ", "") in (d["name"] + r["name"]).lower().replace(" ", ""))
             and (max_price is None or d["price"] <= max_price)]
        m = [d for d in m if max_eta is None or d["eta_minutes"] <= max_eta]
        if m: out.append(public(r, p) | {"matches": sorted(m, key=lambda d: -d["rating"])[:3]})
    return {"restaurants": sorted(out, key=lambda r: -r["rating"])[:10]}

def get_menu(t, restaurant_id):
    p = state(t)["profile"]
    if restaurant_id not in R: raise Refused("Unknown restaurant")
    return {"restaurant": public(R[restaurant_id], p),
            "dishes": [dish(d, p) | {"blocked": unsafe(d, p)} for d in D.values() if d["restaurant_id"] == restaurant_id]}

def view_cart(t):
    s = state(t)
    items = [{"dish_id": i, "name": D[i]["name"], "qty": q, "price": D[i]["price"], "line_total": q*D[i]["price"]}
             for i, q in s["cart"].items()]
    return {"items": items, "total": sum(x["line_total"] for x in items)}

def add_to_cart(t, dish_id, quantity=1):
    """quantity sets the amount for this dish; 0 removes it."""
    s = state(t); p = s["profile"]; d = D.get(dish_id)
    if not d or not 0 <= quantity <= 50: raise Refused("Unknown dish or bad quantity")
    if quantity:
        r = R[d["restaurant_id"]]
        if unsafe(d, p): raise Refused(f"Blocked: {d['name']} {unsafe(d, p)}")
        if not r["is_open"] or r["city"] != p["city"]: raise Refused("Restaurant is closed or outside your city")
        if any(D[i]["restaurant_id"] != r["id"] for i in s["cart"]): raise Refused("Cart holds another restaurant; remove those first")
        s["cart"][dish_id] = quantity
    else: s["cart"].pop(dish_id, None)
    s["preview"] = None
    save(t, s); return view_cart(t)

def preview_order(t):
    s = state(t); cart = view_cart(t)
    if not cart["items"]: raise Refused("Cart is empty")
    s["preview"] = {"id": secrets.token_urlsafe(12), "expires": time.time() + 300, "total": cart["total"]}
    save(t, s)
    return cart | {"confirmation_id": s["preview"]["id"], "over_budget": cart["total"] > s["profile"]["budget"],
                   "high_value": cart["total"] > 2000}

def place_order(t, confirmation_id, confirm_high_value=False, allow_over_budget=False):
    s = state(t); v = s["preview"]
    if not v or v["id"] != confirmation_id or time.time() > v["expires"]: raise Refused("Invalid or expired confirmation id")
    if v["total"] > 2000 and not confirm_high_value: raise Refused("Above Rs 2000: ask the user again, then set confirm_high_value")
    if v["total"] > s["profile"]["budget"] and not allow_over_budget: raise Refused("Over budget: ask the user, then set allow_over_budget")
    for i in s["cart"]:
        if unsafe(D[i], s["profile"]) or not R[D[i]["restaurant_id"]]["is_open"]: raise Refused("Cart is no longer orderable")
    oid = "O-" + secrets.token_hex(6)
    s["orders"][oid] = {"items": s["cart"], "total": v["total"], "placed": time.time(), "cancelled": False}
    s["cart"], s["preview"] = {}, None
    save(t, s); return track_order(t, oid)

def track_order(t, order_id):
    o = state(t)["orders"].get(order_id)
    if not o: raise Refused("Order not found")
    status = "CANCELLED" if o["cancelled"] else STEPS[min(int((time.time()-o["placed"]) // 30), 4)]
    return {"order_id": order_id, "status": status, "total": o["total"]}

def cancel_order(t, order_id):
    if track_order(t, order_id)["status"] not in ("PLACED", "ACCEPTED"): raise Refused("Too late to cancel")
    s = state(t); s["orders"][order_id]["cancelled"] = True
    save(t, s); return track_order(t, order_id)
