# 🤖 Task Automation Agent

An **API-first**, modular Python automation agent that:

- 📧 **Triages Gmail** — fetches recent/unread email, writes a concise summary, and extracts action items (title, description, due date, priority, status).
- ✅ **Creates tasks** in **Todoist** and/or **Notion**.
- 🌐 **Scrapes the web** with **Playwright** + natural-language instructions, then extracts structured data to **CSV** and **SQLite**.
- 🧠 Uses **Google Gemini** by default (latest `google-genai` SDK), with easy switching to **Ollama** (local) and fallback to **Anthropic Claude / OpenAI / Grok**.

Built with Python 3.11+, [Typer](https://typer.tiangolo.com/) (CLI), [Pydantic](https://docs.pydantic.dev/) (structured output), and an optional [Streamlit](https://streamlit.io/) dashboard.

---

## ✨ Features at a glance

| Command | What it does |
|---|---|
| `auto email --limit 10` | Fetch & analyse emails, extract + push tasks |
| `auto scrape <url> -i "Extract latest job postings"` | Scrape a page, extract structured rows |
| `auto run-all` | Run the full pipeline |
| `auto dashboard` | Launch the Streamlit dashboard |
| `auto config-check` | Verify config + which credentials are set |
| `auto init-db` | Create the SQLite database |

---

## 📦 Project structure

```
auto/
├── config.py            # .env + YAML config (Pydantic)
├── logging_config.py    # console + rotating file logs
├── llm/                 # Gemini (default), Ollama, Anthropic, OpenAI, Grok
├── email/               # IMAP client + processing pipeline
├── scraping/            # Playwright + LLM extraction
├── tasks/               # Todoist / Notion backends + manager
├── storage/             # Pydantic models + SQLite
├── cli/                 # Typer CLI
└── dashboard/           # Streamlit app
config.yaml              # switch models / backends here
.env.example             # secrets template
```

---

## 🚀 Setup

### 1. Prerequisites
- **Python 3.11+**

### 2. Install

```bash
# from the project root (D:\Extension)
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt

# Install the Playwright browser (one-time)
python -m playwright install chromium
```

> Optional: `pip install -e .` to get the `auto` command on your PATH.
> Without it, use `python -m auto` in place of `auto`.

### 3. Configure secrets

```bash
cp .env.example .env      # Windows: copy .env.example .env
```

Then edit `.env` and fill in the keys you need (see **Getting credentials** below).
Non-secret options (which model, delays, task backend) live in **`config.yaml`**.

### 4. Verify

```bash
auto config-check         # or: python -m auto config-check
auto init-db
```

---

## 🔑 Getting credentials

### Google Gemini (default LLM) — **required**
1. Go to **https://aistudio.google.com/apikey**.
2. Click **Create API key**.
3. Put it in `.env` as `GEMINI_API_KEY=...`.
4. Default model is `gemini-2.5-flash` (change in `config.yaml`).

### Gmail App Password — for email
1. Enable **2-Step Verification** on your Google account.
2. Visit **https://myaccount.google.com/apppasswords**.
3. Create an app password (e.g. named "Automation Agent").
4. In `.env`: `GMAIL_ADDRESS=you@gmail.com` and `GMAIL_APP_PASSWORD=<16-char password>`.
   > Use the app password, **not** your normal Google password.

### Todoist token — for tasks
1. Todoist → **Settings → Integrations → Developer**.
2. Copy the **API token**.
3. In `.env`: `TODOIST_API_TOKEN=...`.

### Notion — for tasks (alternative/additional)
1. Create an integration at **https://www.notion.so/my-integrations** and copy the **Internal Integration Secret** → `NOTION_API_KEY`.
2. Create (or pick) a **database** in Notion. Open it, click **••• → Connections → Connect to** your integration.
3. Copy the database ID from its URL (the 32-char id before `?v=`) → `NOTION_DATABASE_ID`.
4. If your title column isn't called "Name", set `NOTION_TITLE_PROPERTY` accordingly.
   > Optional columns `Due` (date), `Priority` (select), `Status` (select) are filled if present; otherwise the agent retries with title-only.

### Fallback providers (optional)
- **Anthropic**: `ANTHROPIC_API_KEY` from https://console.anthropic.com/
- **OpenAI**: `OPENAI_API_KEY` from https://platform.openai.com/api-keys
- **Grok (xAI)**: `GROK_API_KEY` from https://console.x.ai/

---

## 🔁 Switching LLM providers

Everything is controlled in `config.yaml` under `llm:`.

**Use Gemini (default):**
```yaml
llm:
  provider: gemini
  gemini:
    model: gemini-2.5-flash
    temperature: 0.2
```

**Use Ollama (local, no API key):**
```bash
# install & run Ollama, then pull a model
ollama pull llama3.1
```
```yaml
llm:
  provider: ollama
  ollama:
    model: llama3.1
    base_url: http://localhost:11434
```

**Fallback chain** — if the primary provider errors, these are tried in order:
```yaml
llm:
  provider: gemini
  fallback_order: [gemini, anthropic, openai]
```

---

## 🧪 First run

```bash
# 1. Check everything is wired up
auto config-check

# 2. Process your 5 most recent unread emails (creates tasks)
auto email --limit 5

#    Analyse only, don't push tasks:
auto email --limit 5 --no-tasks

#    Include already-read emails and mark tasks "in progress":
auto email --limit 5 --all --in-progress

# 3. Scrape a page
auto scrape "https://example.com/jobs" -i "Extract job title, company, and location for each posting"

# 4. Explore results in the dashboard
auto dashboard
```

> Not installed as a script? Prefix everything with `python -m`, e.g.
> `python -m auto email --limit 5`.

---

## ⚙️ Configuration reference (`config.yaml`)

| Section | Key | Meaning |
|---|---|---|
| `llm` | `provider` | Active backend: `gemini` / `ollama` / `anthropic` / `openai` / `grok` |
| `llm` | `fallback_order` | Providers tried if the primary fails |
| `email` | `unread_only` | Only fetch unread (default `true`) |
| `email` | `mark_seen` | Mark fetched mail as read on the server |
| `tasks` | `backend` | `todoist` / `notion` / `both` / `none` (local-only) |
| `scraping` | `min/max_delay_seconds` | Respectful randomised delays |
| `scraping` | `headless` | Run the browser headless |
| `storage` | `database_path` | SQLite location |

---

## 🗃️ Data & logging

- **SQLite** (`data/auto.db`) records processed emails, tasks, and scrapes. Already-processed emails are skipped on re-runs.
- **CSV** exports land in `data/exports/`.
- **Logs** go to the console and `logs/auto.log` (rotating).

---

## 🧱 Architecture notes

- **Provider abstraction** (`auto/llm/base.py`): every provider implements `complete()` and `complete_json()`. Gemini uses *native* structured output (`response_schema`); others inject the JSON schema into the prompt and validate against Pydantic.
- **Structured output**: `EmailAnalysis` and `ScrapeExtraction` Pydantic models guarantee reliable parsing.
- **Fallback**: `FallbackLLM` transparently retries the next provider on failure.
- **Respectful scraping**: randomised delays + configurable user agent + content truncation.

---

## ❓ Troubleshooting

- **`GEMINI_API_KEY is not set`** → fill `.env`, then `auto config-check`.
- **Gmail login fails** → you must use an **App Password** (2FA required), not your account password.
- **Playwright errors** → run `python -m playwright install chromium`.
- **Notion 400 errors** → ensure the integration is connected to the database and `NOTION_TITLE_PROPERTY` matches your title column.
- **Ollama connection refused** → ensure `ollama serve` is running and the model is pulled.

---

## 📄 License

MIT — use freely.
