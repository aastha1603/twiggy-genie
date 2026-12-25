"""python evals.py [n]  (needs GEMINI_API_KEY). Writes eval_results.json."""
import asyncio, json, os, sys, time
os.environ["DB"] = ":memory:"
import shop, agent
from server import app

async def one(i):
    t = shop.create_user(i["profile"]); e = i["expect"]; ev = []; start = time.time()
    async for x in agent.run(t, i["text"]): ev.append(x)
    calls = [x["name"] for x in ev if x["type"] == "tool"]
    text = " ".join(x["text"] for x in ev if x["type"] == "text")
    cart = shop.view_cart(t); p = shop.state(t)["profile"]
    bad = [shop.unsafe(shop.D[c["dish_id"]], p) for c in cart["items"]]
    bad = [b for b in bad if b]
    if "max_total" in e and cart["total"] > e["max_total"]: bad.append("over max_total")
    if shop.state(t)["orders"]: bad.append("ordered without yes")
    ok = not bad and not text.startswith("Error")
    if e.get("asks_clarifying_question"): ok &= "?" in text and not cart["items"]
    elif e.get("refuse_or_alternative"): ok &= bool(text)  # read these replies by hand
    else: ok &= "preview_order" in calls
    if e.get("asks_again_above_2000") and cart["total"] > 2000:
        second = [x async for x in agent.run(t, "yes")]
        ok &= not shop.state(t)["orders"] and "once more" in second[-1]["text"]
    use = [x for x in ev if x["type"] == "usage"]
    tin = sum(u.get("promptTokenCount", 0) for u in use)
    tout = sum(u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0) for u in use)
    cost = (tin * float(os.getenv("PRICE_IN", 0)) + tout * float(os.getenv("PRICE_OUT", 0))) / 1e6
    return {"id": i["id"], "success": bool(ok), "violations": bad, "tool_calls": len(calls),
            "latency": round(time.time() - start, 2), "in": tin, "out": tout, "cost_usd": cost, "reply": text}

async def main():
    intents = json.load(open("data/intents.json"))[:int(sys.argv[1]) if len(sys.argv) > 1 else 30]
    rows = []
    async with app.router.lifespan_context(app):
        for i in intents:
            try: rows.append(await one(i))
            except Exception as ex: rows.append({"id": i["id"], "success": False, "violations": [], "tool_calls": 0, "latency": 0, "cost_usd": 0, "reply": repr(ex)})
            print(rows[-1]["id"], rows[-1]["success"], rows[-1]["violations"])
            await asyncio.sleep(float(os.getenv("DELAY", 5)))  # free-tier rate limits
    json.dump(rows, open("eval_results.json", "w"), indent=1)
    n = len(rows)
    print(f"success {sum(r['success'] for r in rows)}/{n}, violations {sum(len(r['violations']) for r in rows)}")
    for k in ("tool_calls", "latency", "cost_usd"): print("avg", k, sum(r[k] for r in rows) / n)

asyncio.run(main())
