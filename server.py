import contextlib, inspect
from typing import Any
from fastapi import FastAPI, HTTPException
from mcp.server.fastmcp import FastMCP, Context
from mcp.server.transport_security import TransportSecuritySettings
import shop

mcp = FastMCP("twiggy", stateless_http=True, json_response=True,
              transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

def expose(fn):  # same signature minus the token, which comes from the bearer header
    def tool(ctx: Context, **kw):
        auth = ctx.request_context.request.headers.get("authorization", "")
        return fn(auth.removeprefix("Bearer "), **kw)
    sig = inspect.signature(fn)
    ctxp = inspect.Parameter("ctx", inspect.Parameter.KEYWORD_ONLY, annotation=Context)
    ps = [p.replace(kind=p.KEYWORD_ONLY, annotation=type(p.default) if p.default not in (p.empty, None)
          else {"cuisine": str | None, "query": str | None,  "max_price": int | None, "max_eta": int | None}.get(p.name, str))
          for p in list(sig.parameters.values())[1:]]
    tool.__signature__ = sig.replace(parameters=[ctxp, *ps], return_annotation=dict[str, Any])
    tool.__annotations__ = {p.name: p.annotation for p in [ctxp, *ps]} | {"return": dict[str, Any]}
    mcp.add_tool(tool, name=fn.__name__, description=fn.__doc__ or fn.__name__.replace("_", " "))

shop.place_order.__doc__ = "Place an order. Only call after showing the preview and receiving the user's explicit yes."
for f in ("search_restaurants get_menu add_to_cart view_cart preview_order place_order track_order cancel_order").split():
    expose(getattr(shop, f))
mcp_app = mcp.streamable_http_app()

@contextlib.asynccontextmanager
async def lifespan(_):
    async with mcp.session_manager.run(): yield
app = FastAPI(lifespan=lifespan)

def guard(fn, *a):
    try: return fn(*a)
    except (shop.Refused, KeyError) as e: raise HTTPException(400, str(e))
    except shop.sqlite3.IntegrityError: raise HTTPException(409, "Email already registered")

# NOTE: the eval endpoint is open because the brief requires it.
@app.post("/api/eval/token")
async def eval_token(profile: dict): return {"token": guard(shop.create_user, profile)}

@app.post("/api/signup")
async def signup(b: dict): return {"token": guard(shop.create_user, b["profile"], b["email"], b["password"])}

@app.post("/api/login")
async def login(b: dict):
    row = shop.db.execute("select token,pw from users where email=?", (b.get("email"),)).fetchone()
    if not row or shop.hash_pw(b.get("password", ""), row[1].split(":")[0]) != row[1]:
        raise HTTPException(401, "Wrong email or password")
    return {"token": row[0]}

import agent
app.include_router(agent.router)
app.mount("/", mcp_app)
