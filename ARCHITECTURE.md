# Architecture

One FastAPI app serves the REST endpoints, the MCP server at `/mcp` and the web UI.

    Browser (index.html) -> /chat -> agent.py (Gemini) -> /mcp -> shop.py -> SQLite
    Any MCP client ------------------------------------> /mcp -> shop.py -> SQLite

## Files

- `shop.py`: commerce rules and guardrails
- `server.py`: auth endpoints and the 8 MCP tools
- `agent.py`: Gemini tool-calling loop and confirmation logic
- `index.html`: chat, cart and login screens

## Why the guardrails live in code

A model can make mistakes or be tricked, so `shop.py` checks diet, allergens and closed restaurants on the server. Restaurant descriptions are never returned, so instructions hidden in them do not reach the model.

## Confirmation flow

`preview_order` issues a random confirmation id that expires in 5 minutes and works once. Changing the cart cancels it. `place_order` rejects any other id.

The web agent's model does not get the `place_order` tool. Code places the order only after the user replies yes, and asks a second time above Rs 2000.

## Ask or act

The prompt tells the model to ask one question when a request is too vague, and otherwise to search and build a cart.

## Order status and ETA

Status advances with elapsed time (30 seconds per step). ETA is prep time plus straight-line distance at 20 km/h.

## Known limits

- An external MCP client can set the high-value and over-budget flags itself.
- MCP output schemas are generic objects.
- Login tokens do not expire.
- Chat history is in memory, and the free host can reset the database.
- Replies show tool calls as they happen but are not streamed word by word.
