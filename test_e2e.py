import os; os.environ["DB"] = ":memory:"
from fastapi.testclient import TestClient
from server import app

def test_flow():
    with TestClient(app) as c:
        t = c.post("/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}).json()["token"]
        def call(name, **args):
            return c.post("/mcp", headers={"Authorization": f"Bearer {t}", "Accept": "application/json, text/event-stream"},
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}).json()["result"]
        d = call("search_restaurants", max_price=300)["structuredContent"]["restaurants"][0]["matches"][0]
        assert not call("add_to_cart", dish_id=d["id"])["isError"]
        assert call("place_order", confirmation_id="fake")["isError"]
        cid = call("preview_order")["structuredContent"]["confirmation_id"]
        assert call("place_order", confirmation_id=cid)["structuredContent"]["status"] == "PLACED"
        assert call("place_order", confirmation_id=cid)["isError"]

def test_agent_yes_places_order():
    import asyncio, shop, agent
    async def go():
        async with app.router.lifespan_context(app):
            t = shop.create_user({"diet": "nonveg", "city": "Bengaluru"})
            d = shop.search_restaurants(t, max_price=300)["restaurants"][0]["matches"][0]
            shop.add_to_cart(t, d["id"])
            agent.SESSIONS[t] = {"history": [], "pending": shop.preview_order(t)}
            [e async for e in agent.run(t, "yes")]
            assert shop.state(t)["orders"]
    asyncio.run(go())
