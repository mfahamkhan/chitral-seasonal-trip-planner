# Seasonal Route & Weather-Risk Trip Planner for Chitral

A lightweight trip-planning application for Chitral, Pakistan. The frontend uses plain HTML, CSS and vanilla JavaScript. FastAPI exposes the existing Python risk engine, weather service and itinerary generator.

> **Safety disclaimer:** Mountain weather and road conditions in Chitral can change rapidly. Risk assessments and travel buffers are indicative only and do not guarantee safe passage. Always verify current weather, road accessibility, and official local advisories before departure. Never attempt to travel on officially closed or unsafe routes.

## Architecture

```text
HTML / CSS / vanilla JavaScript
             │ fetch()
             ▼
         FastAPI API
        /     |      \
       ▼      ▼       ▼
 risk engine weather  itinerary service
       │     service  (optional LLM wording)
       ▼       │
 buffer       Open-Meteo / labelled sample data
 calculator
             │
             ▼
   Local Chitral JSON dataset
```

Risk scoring and travel-buffer calculations remain deterministic Python logic. The LLM receives the completed risk result as read-only context and can only word the dataset-grounded itinerary. If the LLM is not configured or fails its grounding checks, the existing template itinerary is used. Confirmed road closures and other existing safety restrictions continue to block itinerary generation.

## Project structure

```text
project/
├── api/
│   └── index.py             FastAPI application and API endpoints
├── public/
│   └── index.html           Frontend markup (Vercel static entry page)
├── assets/
│   ├── style.css            Frontend styling (served at /assets/style.css)
│   └── script.js            Browser interactions and API calls
├── config.py                Existing scoring and service configuration
├── data/
│   └── chitral_destinations.json
├── engine/
│   ├── risk_engine.py       Existing deterministic risk logic
│   └── buffer_calculator.py Existing travel-buffer logic
├── services/
│   ├── weather_service.py   Existing weather integration and fallback
│   └── itinerary_service.py Existing grounded itinerary generation
├── utils/
│   └── data_loader.py
├── tests/
│   ├── test_api.py
│   └── test_scenarios.py    Existing offline scenario tests
├── requirements.txt
├── pyproject.toml
├── .python-version
├── vercel.json
├── .env.example
└── README.md
```

## Requirements

- Python 3.10 or newer
- pip
- A browser
- Internet access only for live weather or a configured LLM. Sample weather and template itineraries work without those services.

## Run locally

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn api.index:app --reload
```

Open **http://127.0.0.1:8000**. Interactive API documentation is at **http://127.0.0.1:8000/docs**.

For Windows PowerShell, activate the environment with:

```powershell
.venv\Scripts\Activate.ps1
```

The default weather mode is labelled sample data, so the application can be demonstrated without an API key. Select live forecast to request Open-Meteo data; dates outside the forecast window or failed requests use the existing clearly labelled sample fallback. Manual mode accepts user-entered conditions and treats blank values cautiously.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Application health check |
| GET | `/api/destinations` | Returns origin and destination records |
| POST | `/api/assess` | Returns weather, deterministic risk assessment, buffer and advisories |
| POST | `/api/itinerary` | Generates a dataset-grounded itinerary using the same server-side assessment |

The itinerary endpoint recomputes the risk result on the server. It does not accept or trust a risk score supplied by the browser.

## Tests

Run all existing scenario tests and the API tests:

```bash
python -m unittest discover -s tests -v
```

Run the original low-risk and high-risk scenario demonstration:

```bash
python tests/test_scenarios.py
```

The tests do not require live weather or LLM credentials.

## Environment variables

All values are optional. Copy `.env.example` to `.env` for local use. On Vercel, add only the variables you need under **Project → Settings → Environment Variables**.

| Variable | Purpose |
|---|---|
| `WEATHER_API_KEY` | Optional Open-Meteo customer API key; the public forecast endpoint does not require one |
| `LLM_API_URL` | OpenAI-compatible chat-completions endpoint |
| `LLM_MODEL` | Model name accepted by that endpoint |
| `LLM_API_KEY` | Optional provider key, if required |

Never commit `.env` or real credentials. `.env.example` contains placeholders only. A local Ollama URL is not reachable from Vercel unless the deployment can access that host over the network.

## Deploy to Vercel through GitHub

1. Create a GitHub repository without initializing another README or `.gitignore`.
2. From the project root, run:

   ```bash
   git init
   git branch -M main
   git add .
   git commit -m "Prepare Chitral trip planner for Vercel"
   git remote add origin https://github.com/YOUR_USERNAME/chitral-seasonal-trip-planner.git
   git push -u origin main
   ```

3. Sign in at https://vercel.com using GitHub.
4. Select **Add New → Project**, import the repository, and keep the project root as the Root Directory.
5. Vercel uses `vercel.json` and `api/index.py` for the Python function. Do not select a separate frontend build command or output directory.
6. Add optional environment variables under **Settings → Environment Variables**. Redeploy after changing them.
7. Deploy. Check the generated domain, `/api/health`, `/api/destinations`, and `/docs`.

Vercel runs the FastAPI application as a Python serverless function. This project does not write user data to local disk or rely on a long-running process. The HTML entry page is in `public/`, while CSS and JavaScript are in the top-level `assets/` directory and mounted by FastAPI at `/assets`. The Vercel function configuration includes the asset and dataset directories.

## Risk model and limitations

The existing scoring weights, thresholds, category boundaries, safety floors and travel-buffer rules are centralized in `config.py`; they were not changed for the deployment conversion. They are project heuristics, not a calibrated prediction model. Weather is checked at the destination rather than along the entire route, and there is no live road-closure feed. Road status must be supplied by the traveler based on current official/local information. The dataset is not an official road or tourism advisory; consult its source notes and verify key details locally.
