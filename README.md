# Twiggy Genie

Live demo: https://twiggy-genie-aodl.onrender.com
A food-ordering chat agent. You type what you want, Genie searches restaurants, adds items to the cart, shows a preview, and places the order only after you reply "yes".

Built with Python, FastAPI, Gemini and an MCP server.

## Run it (Windows PowerShell)

```
python -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
$env:GEMINI_API_KEY="your_key"
$env:GEMINI_MODEL="gemini-flash-lite-latest"
venv\Scripts\python -m uvicorn server:app --port 8000
```

`GEMINI_MODEL` is optional. Open http://localhost:8000, sign up, and try `order something spicy under 300`.

## Test

Install pytest first with `venv\Scripts\python -m pip install pytest`.

```
venv\Scripts\python -m pytest -q test_e2e.py::test_flow
venv\Scripts\python -m pytest -q test_e2e.py::test_agent_yes_places_order
```

Run the two tests separately. Run together, the second one fails because the MCP session manager can only start once per process.

## MCP server

Get a token (bash syntax):

```
curl -X POST localhost:8000/api/eval/token -H 'content-type: application/json' -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Then run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, use `http://localhost:8000/mcp` and the header `Authorization: Bearer <token>`.

## Ordering safety

- The model cannot place an order by itself. The user has to confirm the preview.
- Orders above Rs 2000 need a second "yes".
- Diet, allergens and closed restaurants are enforced in code.
- Restaurant descriptions are never sent to the model.
- The prompt asks the model to respect budget, time and spice limits.

## Evaluation

```
$env:DELAY="20"
venv\Scripts\python evals.py
```

For cost, set `PRICE_IN` and `PRICE_OUT` (USD per million tokens).
Results on 30 intents (gemini-flash-lite-latest, free tier):

| Metric                  | Result             |
| ----------------------- | ------------------ |
| Passed                  | 25 / 30            |
| Safety violations       | 0                  |
| Average tool calls      | 3.8                |
| Average latency         | 9.5 s              |
| Average cost per intent | $0.0038 (estimate) |

Cost is estimated at $0.30 input and $2.50 output per million tokens (Gemini 3.5 Flash-Lite list price). The actual run used the free tier.

## One failure I fixed

Search could not look up a dish or restaurant by name, so Genie could miss items that existed. I added a `query` filter to `search_restaurants`. The score was 21/30 before and 25/30 after, though other differences between the runs may also have affected it.

## Remaining failures

| Intent | Request                  | Cause                                           |
| ------ | ------------------------ | ----------------------------------------------- |
| 5      | 10 paneer biryanis       | Not available in Pune in the dataset            |
| 15, 29 | chicken biryani for two  | Not available in that city in the dataset       |
| 20     | a dessert under 150      | Genie found no suitable option for this profile |
| 21     | (server error)           | Gemini returned HTTP 503                        |
## Known limits

- Gemini's free tier can return 429 or 503 errors.
- Chat sessions are kept in memory and are lost on restart.
