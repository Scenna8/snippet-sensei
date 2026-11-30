# Snippet Sensei

**Bitbucket repository:** https://bitbucket.org/YOUR-USERNAME/snippet-sensei  <!-- TODO: replace with your repo URL -->

**GitHub mirror:** https://github.com/Scenna8/snippet-sensei

**Video demo (Canvas):** https://canvas.example.edu/YOUR-VIDEO-LINK  <!-- TODO: replace with your Canvas link -->

> Paste code. The AI explains it, pins possible bugs to exact line numbers, suggests TODOs, and saves everything to a history you can search.

> **Note on the AI:** the Claude API integration is fully written (`app/ai.py`) but was **not run live** for this submission, because I didn't have an Anthropic API key. The app runs in **mock mode** instead: every feature works end to end (REST API, MongoDB, Docker, UI), but the "AI" explanation is a fixed sample. Adding a key to `.env` switches it to real Claude output with no code changes.

---

## Tech stack

| Layer | Technology |
|---|---|
| Containers | **Docker** + **Docker Compose** (2 services: `web`, `mongo`) |
| Backend | **Python 3.12**, **Flask 3.1.3**, served by **gunicorn 27.0.1** |
| Database | **MongoDB 7.0** (official `mongo:7.0` image) using **PyMongo 4.20.2** |
| AI | **Anthropic Claude API**: model `claude-opus-5-5`, called with the official `anthropic` Python SDK 2.14.0 (integration written; the demo runs in mock mode, see the note above) |
| Dev tooling | **Claude Code** (AI coding assistant) for design, code generation and debugging |
| Validation | **Pydantic 2.14** (the schema for the AI's structured JSON output) |
| Frontend | **Vanilla JavaScript** (no framework) using `fetch()` (AJAX), HTML5, CSS3 |
| JS libraries | **highlight.js 11.9.0** (syntax highlighting, loaded from cdnjs) |
| Tests | **pytest 9.2** + **mongomock 4.3** (in-memory MongoDB) |

---

## How to run locally

**Requirement:** Docker Desktop must be running.

```bash
# 1. Configure your API key (optional; without one the app runs in "mock mode")
cp .env.example .env
#    then edit .env and set ANTHROPIC_API_KEY=sk-ant-...

# 2. Build and start everything
docker compose up --build
```

Open **http://localhost:8000**.

| Service | Host port | Container port |
|---|---|---|
| Web app + REST API (Flask) | **8000** | 5000 |
| MongoDB | 27017 | 27017 |

Host port 8000 is used instead of 5000 because macOS reserves 5000 for AirPlay Receiver. You can change either port with `WEB_PORT=9000 docker compose up` or `MONGO_PORT=27018 docker compose up`.

Stop the app with `docker compose down`. Add `-v` to also delete the saved MongoDB data.

**Mock mode (the default):** if `ANTHROPIC_API_KEY` is not set, the app still works end to end but returns a fixed sample explanation (one sample issue on line 1, generic steps). The badge in the top-right corner shows **Mock mode** or **Claude live**. You don't need a `.env` file at all to run it in mock mode: `docker compose up --build` is enough.

---

## How to run tests

The tests use an in-memory MongoDB (mongomock) and mock the AI, so they need **no API key, no network and no running database**.

Inside Docker (with the app running):

```bash
docker compose exec web pytest -q
```

Or locally:

```bash
cd app
pip install -r requirements-dev.txt
pytest -q
```

There are 14 tests covering create, read, update, delete, search and filters, input validation, 404s, re-explaining, AI error handling and the prompt builder.

---

## Features

- **Explain any snippet** with a summary, a step-by-step walkthrough, issues, TODOs, time and space complexity, and auto-generated tags.
- **Issues pinned to lines:** every possible bug has a line number and a severity. The gutter is color-coded, and clicking an issue scrolls to that line and flashes it.
- **Audience level:** explain the code for a Beginner, Intermediate or Expert reader, then **re-explain** the same snippet at another level with one click.
- **History** (MongoDB): search by title, code, tags or notes; filter by language or favorites; rename inline; add or remove tags; write your own notes; delete.
- **UX details:** a loading overlay during AI calls, skeleton loaders, toast notifications, inline validation (empty input, the 10,000-character limit), clear error messages (bad API key, rate limit, network failure), empty states, a "Try a sample" button, Tab to indent in the editor, and Ctrl/⌘+Enter to submit.

## REST API

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Health check (database status and AI mode) |
| `POST` | `/api/snippets` | **Create:** explain the code with AI and save it. Body: `{code, language?, level?, title?}` |
| `GET` | `/api/snippets?q=&language=&favorite=1` | **Read:** list or search snippets |
| `GET` | `/api/snippets/<id>` | **Read:** one snippet with its full explanation |
| `PATCH` | `/api/snippets/<id>` | **Update:** `title`, `notes`, `tags`, `favorite` |
| `DELETE` | `/api/snippets/<id>` | **Delete** a snippet |
| `POST` | `/api/snippets/<id>/explain` | Re-run the AI, e.g. `{level: "beginner"}` |
| `GET` | `/api/snippets/languages` | The distinct languages in the history (for the filter) |
| `GET` | `/api/logs` | The 50 most recent AI calls (model, latency, success or error) |

Errors return JSON `{ "error": "...", "field": "..." }` with status 400, 404 or 502.

## MongoDB data model

Database `snippet_sensei`:

- **`snippets`**: `title, language, code, level, explanation{summary, steps[], issues[{line, severity, message}], todos[], complexity{time, space, note}, tags[]}, tags[], notes, favorite, model, latency_ms, created_at, updated_at`
- **`logs`**: one document per AI call: `snippet_id, model, latency_ms, ok, error, created_at`

## Project structure

```
.
├── docker-compose.yml
├── .env.example          # placeholder credentials (copy to .env)
├── README.md
└── app/
    ├── Dockerfile
    ├── requirements.txt / requirements-dev.txt
    ├── app.py            # Flask app + REST routes + validation
    ├── ai.py             # Claude call, prompt, Pydantic schema, mock mode
    ├── db.py             # MongoDB connection + indexes
    ├── templates/index.html
    ├── static/app.js     # vanilla JS frontend (fetch/AJAX)
    ├── static/style.css
    └── tests/test_api.py
```

---

## Questions

### What is cool about your project?

<!-- TODO: rewrite this section in your own words -->

- **Bugs are pinned to exact lines.** Most "explain my code" tools return a wall of text. Snippet Sensei makes the AI return **structured JSON** (validated by a Pydantic schema), so every issue has a line number and a severity. The UI color-codes the gutter and jumps to the line when you click an issue.
- **One snippet, three audiences.** The same code can be re-explained for a beginner, an intermediate or an expert reader. It's useful both for learning and for teaching someone else.
- **It's a personal code notebook.** Everything is saved in MongoDB with AI-generated tags and your own notes, and you can search it later.
- **It runs without a key.** Mock mode lets anyone clone the repo and see the whole app work with a single `docker compose up --build`. The AI sits behind one function (`explain_code`) that returns the same JSON shape whether it's real or mocked, so the rest of the app doesn't care which one it gets.

### What AI tool(s) did you use, and for what specific tasks?

<!-- TODO: edit to describe exactly how YOU used the tools -->

1. **Anthropic Claude API (model inference inside the app): written but not run live.** I didn't have an API key, so the submitted demo uses mock mode. The integration below is complete, and it activates as soon as a key is added to `.env`.
   - Endpoint: `POST https://api.anthropic.com/v1/messages`, called with the Python SDK's `client.beta.messages.parse(...)`.
   - Model: `claude-opus-5-5`, with `output_config.effort = "low"` for faster responses.
   - **Structured outputs:** the Pydantic model `Explanation` (in `app/ai.py`) is passed as `output_format`, so the API returns JSON that matches the schema exactly: `title, language, summary, steps[], issues[{line, severity, message}], todos[], complexity{time, space, note}, tags[]`.
   - **Server-side fallback:** `fallbacks="default"` (beta `server-side-fallback-2026-07-01`) automatically retries on another model if the request is declined.
   - **System prompt (exact):**
     ```
     You are a senior software engineer and patient teacher who explains code.
     Given a code snippet, produce:
     - title: a short descriptive name for the snippet (max 6 words)
     - language: the programming language, lowercase (e.g. "python", "javascript")
     - summary: 2-3 sentences on what the code does overall
     - steps: an ordered walkthrough of the logic, one short paragraph per step
     - issues: possible bugs, risks or bad practices. Each has the 1-based line number
       in the snippet where it occurs, a severity (low, medium or high) and a message.
       Only report real problems; return an empty list if the code is fine.
     - todos: concrete improvement suggestions (tests, naming, types, error handling...)
     - complexity: time and space complexity in Big-O notation, with a one-line note
     - tags: 2-5 short lowercase topic tags (e.g. "recursion", "sorting", "api")
     Line numbers must match the snippet exactly as given (the first line is line 1).
     ```
   - **User prompt template:** a level-specific instruction (e.g. *"The reader is new to programming. Avoid jargon…"*), a language hint, and then the code **with line numbers added** (`   1 | def foo():`) so the model's line references are accurate.

2. **Claude Code (AI coding assistant): the main AI tool used in this project.** I used it to brainstorm and choose the project idea, design the REST API and the MongoDB schema, generate the Flask, JS, Docker and test code, debug problems (the port 5000 conflict), and set up git and GitHub. Example prompts:
   - *"Walk through with me the ideas"* (comparing the suggested project ideas)
   - *"Code snippet explainer."* (generating the design: data model, endpoints, UI flow)
   - *"I want to link it to a git repo on my github account."*
   - *"If I don't have an API key what should I do?"* (choosing mock mode)

### What did you learn by applying the code / building the project?

<!-- TODO: write this in your own words, these are starting points -->

- How to design a clean REST API with the right HTTP verbs and status codes (201 Created, 204 No Content, 400, 404, 502) and consistent JSON errors.
- How to get **reliable, structured output from an LLM** using a JSON schema, instead of parsing free text.
- How Docker Compose networks containers together (the app reaches the database at `mongodb://mongo:27017`), and how health checks and `depends_on` control the startup order.
- How to write AJAX with `fetch()`: async/await, error handling and loading states, without a frontend framework.
- How to test a Flask and MongoDB app without real infrastructure, using mongomock and a mocked AI layer.

### What were the main technical challenges? How did you solve them?

<!-- TODO: add any challenges you personally ran into -->

- **Accurate line numbers from the AI.** LLMs often miscount lines. *Solution (designed, not yet tested with a live key):* the code is sent to the model with explicit line-number prefixes, and the response is constrained to a schema with an integer `line` field.
- **Parsing AI output reliably.** Free-form text is hard to render as a UI. *Solution:* structured outputs with a Pydantic model, validated by the SDK (`response.parsed_output`).
- **Highlighting a line inside syntax-highlighted code.** highlight.js wraps tokens in `<span>`s, so splitting the HTML by line can break the markup. *Solution:* highlight the whole snippet once, then draw transparent "marker" bars behind it using a fixed CSS line height (`top = (line − 1) × line-height`).
- **Port 5000 already in use on macOS** (AirPlay Receiver). *Solution:* map the container's port 5000 to host port 8000, configurable with `WEB_PORT`.
- **No API key.** I didn't have an Anthropic API key, and the project was due the same day. *Solution:* the AI call sits behind one function, and a mock mode switches on automatically when no key is set. It returns the same JSON shape, so the whole app (database, REST API, UI) could be built, tested and demoed without the real AI. The tests never call the real API either.
- **Slow AI calls blocking other requests.** *Solution:* gunicorn with multiple workers and threads and a 180-second timeout, plus a loading overlay in the UI.

---

## TODO / future work

- [ ] Run with a real Anthropic API key and check the line-number accuracy on real snippets
- [ ] Language statistics chart (snippets per language, most common issue types)
- [ ] Export an explanation as Markdown or PDF
- [ ] User accounts, so each person has a private history
- [ ] Stream the explanation as it's generated instead of waiting for the full response
- [ ] Ask follow-up questions about a snippet ("why is line 3 a bug?")
- [ ] Show a diff between explanations at different levels

## Credentials

No real credentials are committed. `.env.example` contains placeholders only; your real `.env` is excluded by `.gitignore`.
