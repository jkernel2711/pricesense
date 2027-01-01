<div align="center">

# PriceSense

**Follows product prices and what reviewers feel, and guesses where the price goes next.**

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white) ![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)

<img src="docs/screenshot.jpg" width="860" alt="PriceSense">

</div>

Scrapes product pages from live sites, works out how reviewers feel, forecasts prices,
and shows everything on a web dashboard. Includes a 38-product India demo catalogue with ₹ prices
and Indian sale events (Diwali, Independence Day and others).

```
URL ──► scraper ──► SQLite ──► sentiment (LLM / lexicon fallback)
           ▲            │
   scheduler (re-scrape) └──► forecast (damped Holt) ──► FastAPI ──► dashboard
```

## Requirements

- **Python 3.9 or newer** (check with `python --version`)
- Internet access for `pip install` and for scraping. The India catalogue works offline.
- Optional: an API key and model id for LLM sentiment. Without them, the app uses a built-in
  offline sentiment model.

## Setup

On a Mac, double-clicking **`OPEN.command`** does all of this for you. To do it by hand:

```bash
git clone https://github.com/jkernel2711/pricesense.git
cd pricesense
```

### 1. Create a virtual environment

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks the activate script, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use Command Prompt and
`.venv\Scripts\activate.bat`.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Your prompt now starts with `(.venv)`. Run the remaining steps in this same terminal.

### 2. Install the dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

This installs FastAPI, Uvicorn, Requests, BeautifulSoup, lxml, NumPy, the language-model client library,
python-dotenv and pytest.

### 3. Configure (optional)

```bash
# Windows
copy .env.example .env
# macOS / Linux
cp .env.example .env
```

Open `.env` and set `LLM_API_KEY` to your API key and `LLM_MODEL` to the model id you want to use.
The model must support structured JSON output. If either value is empty, the app uses the
offline sentiment model, so you can skip this step.

### 4. Load products

```bash
python -m tracker.seed --india   # 38 Indian products, works offline
python -m tracker.seed --demo    # 5 products scraped live from practice sites (needs internet)
```

Run either or both. Both are safe to run again.

### 5. Start the app

```bash
python -m uvicorn tracker.app:app --port 8080
```

Open **http://127.0.0.1:8080**. Stop the server with `Ctrl+C`.

To use the app later, open a terminal in the project folder, activate the environment
again (step 1, second line only) and run step 5.

### Check the install

```bash
python -m pytest
```

All 20 tests should pass.

## Troubleshooting

| Problem | Fix |
|---|---|
| `python` is not found | On Windows, install Python from python.org and tick "Add python.exe to PATH". On macOS/Linux, use `python3`. |
| `No module named tracker` | Run commands from the project folder, not from inside `tracker/`. |
| `No module named fastapi` (or similar) | The virtual environment isn't active. Activate it (step 1), then retry. |
| Port 8080 already in use | Pick another port: `--port 8090`. |
| `lxml` fails to install | Upgrade pip (step 2) so it downloads a prebuilt wheel. |
| Dashboard is empty | Load products (step 4), or add one with **Track a product**. |
| Start from scratch | Stop the server and delete `data/tracker.db`. It is recreated on next start. |

## Components

| Module | What it does |
|---|---|
| `tracker/scraper.py` | Fetches pages politely: it checks robots.txt, sends an honest User-Agent and waits between requests to the same host. It extracts data from **JSON-LD**, then **microdata**, then **OpenGraph meta**, and has a site adapter for `books.toscrape.com`. It reads name, price, currency, image, rating, availability and reviews. |
| `tracker/sentiment.py` | An LLM (structured JSON output) scores each review and extracts aspect sentiment, pros, cons and a summary. Refusals use a server-side fallback (`fallbacks: "default"`). If the API key or model is not set or the call fails, it falls back to a **lexicon model** that handles negation, intensifiers and common Hinglish words, so the app also works offline. |
| `tracker/forecast.py` | Resamples prices to one per day and fits a damped-trend Holt model (grid-searched on one-step error). It returns a 14-day forecast with 80% intervals, 7- and 30-day change, a buy/wait hint and in-sample MAPE. |
| `tracker/service.py` | Runs scrape → store → analyze, plus a background thread that re-scrapes every `TRACKER_SCRAPE_INTERVAL_MIN` minutes. |
| `tracker/india.py` | India demo catalogue, review samples and the sale-event calendar. |
| `tracker/importer.py` | Imports prices from JSON or CSV feeds. |
| `tracker/seed.py` | Loads the demo and India data. |
| `tracker/app.py` | FastAPI JSON API that also serves the dashboard. |
| `static/` | Dashboard built with vanilla JS and Chart.js. It works on mobile. |
| `tests/` | pytest suite. |

## India data

Amazon.in and Flipkart forbid scraping. Indian D2C stores on Shopify (boAt, Noise, Mamaearth, Minimalist, SUGAR and others) block automated clients with Cloudflare (HTTP 429). The tracker doesn't disguise itself to get around this. That leaves two ways to get Indian products in:

- **Demo catalogue** (`python -m tracker.seed --india`): 38 well-known products across 9 categories. Prices are hand-written approximate typical selling prices and MRPs. History is simulated, with dips during Indian sale events. Reviews are samples written in Indian English with some Hinglish. These products have `origin=catalogue`, are never re-scraped, and are labelled as demo in the UI.
- **Importer** (`python -m tracker.importer prices.csv`, the Import prices dialog, or `POST /api/import`): load JSON or CSV exported from an official source, such as the Amazon Product Advertising API or Flipkart Affiliate API. Each row becomes a real price point. Re-import on a schedule to build history.

Example CSV:

```csv
id,name,brand,category,mrp,price,url
B0XYZ,Airdopes 141,boAt,Audio,4490,1199,https://www.amazon.in/dp/B0XYZ
```

The sale calendar in `tracker/india.py` (approximate dates) is shaded on the chart and feeds the buy/wait advice.

## Configuration

All settings are optional and live in `.env` (see `.env.example`).

| Variable | Default | Meaning |
|---|---|---|
| `LLM_API_KEY` | unset | API key for LLM sentiment. Set together with `LLM_MODEL`. |
| `LLM_MODEL` | unset | Model id used for sentiment. The older `TRACKER_MODEL` name still works if `LLM_MODEL` is empty. |
| `TRACKER_EFFORT` | `low` | `low`, `medium` or `high` |
| `TRACKER_DB` | `data/tracker.db` | SQLite database path |
| `TRACKER_SCRAPE_INTERVAL_MIN` | `360` | Re-scrape interval; `0` turns the scheduler off |
| `TRACKER_HOST_DELAY_SEC` | `2.0` | Minimum seconds between requests to one host |
| `TRACKER_USER_AGENT` | `PriceSentimentTracker/1.0 (...)` | Put your own contact URL or email here |

## API

| Method | Path | |
|---|---|---|
| GET | `/api/products` | list tracked products |
| POST | `/api/products` `{"url": ...}` | scrape and start tracking |
| GET | `/api/products/{id}` | product, history, forecast, sentiment, reviews |
| POST | `/api/products/{id}/refresh` | re-scrape now |
| POST | `/api/products/{id}/reviews` `{"reviews":[{"body","rating?","author?","title?"}]}` | add reviews manually |
| POST | `/api/products/{id}/sentiment` `{"engine":"auto|llm|lexicon"}` | re-run analysis |
| POST | `/api/import` `{"text": "<json or csv>"}` | import prices from a feed |
| GET | `/api/events` | ongoing and upcoming Indian sale events |
| POST | `/api/refresh-all` | re-scrape every live product |
| DELETE | `/api/products/{id}` | stop tracking |

Interactive docs: http://127.0.0.1:8080/docs

## Things to know

- **Real vs demo data.** `--demo` backfills 60 days of *simulated* prices (stored with
  `synthetic=1`, drawn dashed and flagged "includes simulated history") and sample reviews
  tagged `demo`. Real history builds up as the scheduler re-scrapes. Run without `--demo`, or
  delete `data/tracker.db`, to start clean.
- **Which sites work.** Any product page that publishes schema.org `Product` data works,
  which covers most Shopify, WooCommerce and Magento stores. Large marketplaces such as
  Amazon and Flipkart block bots and forbid scraping in their terms. This tool respects
  robots.txt and doesn't try to evade blocking. For those sites, use their official
  affiliate or product APIs.
- **Reviews.** Many stores load reviews through JavaScript widgets, so they don't appear in
  the HTML. You can paste reviews through the dashboard or the API.
- **API usage.** Sentiment uses effort `low` by default. Analysis runs only when new
  reviews arrive, and each call covers at most the 300 most recent reviews. The summary says
  so when it does.
- **Secrets.** `.env` and the database are excluded by `.gitignore`. Never commit your API key.
