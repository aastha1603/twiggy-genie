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

| Metric             | Result  |
| ------------------ | ------- |
| Passed             | 21 / 30 |
| Safety violations  | 0       |
| Average tool calls | 3.4     |
| Average latency    | 6.9 s   |

## One failure I fixed

For the vague request "something nice", Genie suggested a dish instead of asking a question. I made the prompt rule more specific. On the first 5 intents the score went from 3/5 to 4/5.

## Remaining failures

| Intent IDs | Request                  | What happened                                                    |
| ---------- | ------------------------ | ---------------------------------------------------------------- |
| 15         | chicken biryani for two  | Gemini rate limit (HTTP 429)                                     |
| 8, 22      | chicken biryani for two  | Genie could not finish the request                               |
| 29         | chicken biryani for two  | Genie said it was not available nearby                           |
| 20, 27     | a dessert under 150      | Did not pass the allergen and budget checks                      |
| 5          | order 10 paneer biryanis | No restaurant found, so the Rs 2000 confirmation was not reached |
| 6          | order from Spice House 7 | Restaurant not found                                             |
| 30         | jain food, gluten free   | Options were suggested but the test did not pass                 |

Apart from the rate limit, these causes still need investigation.

## Known limits

- Gemini's free tier can return 429 or 503 errors.
- Chat sessions are kept in memory and are lost on restart.
