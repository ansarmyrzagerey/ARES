<div align="center">

# ARES

**AI-Driven Resilient & Evolutionary Systems**

AI-driven authentication with real-time risk scoring, fraud analysis, and self-healing browser tests.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776ab.svg)](https://www.python.org)
[![React 19](https://img.shields.io/badge/React-19-61dafb.svg)](https://react.dev)
[![Django](https://img.shields.io/badge/Django-REST-092e20.svg)](https://www.django-rest-framework.org)
[![Selenium](https://img.shields.io/badge/Selenium-Self--Healing-43b02a.svg)](https://www.selenium.dev)

</div>

---

## Overview

ARES is a full-stack authentication system backed by an adaptive risk engine and an LLM-powered fraud analyser. Every login attempt is scored against multiple risk signals — new IPs, recent failures, suspicious OAuth activity — and flagged logins are routed through an OpenAI-driven fraud pipeline that can challenge, lock, or suspend accounts in real time.

The project ships with a **self-healing Selenium test framework** that automatically repairs broken CSS/XPath selectors at runtime using a combination of DOM heuristics and LLM-based repair, so end-to-end tests stay green even when the UI changes.

### Key Features

| Area                      | Highlights                                                                                |
| ------------------------- | ----------------------------------------------------------------------------------------- |
| **Risk Scoring**          | Deterministic, multi-signal risk engine (IP history, failed attempts, OAuth anomalies)    |
| **Fraud Analysis**        | LLM + rule-based fraud pipeline with structured decision logging                          |
| **Account State Machine** | `active → challenged → locked → suspended` lifecycle with admin overrides                 |
| **OAuth Integration**     | Google & Facebook sign-in via `django-allauth`                                            |
| **Self-Healing Tests**    | Selenium wrapper that intercepts selector failures and repairs them via heuristics or LLM |
| **Heal Logging**          | Every repair attempt is recorded to `tests/artifacts/heal_log.jsonl`                      |

---

## Tech Stack

- **Frontend:** React 19 · TypeScript · Vite
- **Backend:** Django · Django REST Framework · SQLite
- **AI / LLM:** OpenAI API (fraud analysis + selector repair)
- **Testing:** Pytest · Selenium · Custom self-healing framework

---

## Project Structure

```
ARES/
├── backend/
│   ├── accounts/          # Auth, risk scoring, fraud analysis, models
│   ├── config/            # Django settings & URL config
│   ├── manage.py
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── pages/         # Login, Signup, Dashboard, Forgot Password
│       ├── api.ts         # API client
│       ├── validation.ts  # Shared form validation
│       └── App.tsx        # Router & layout
├── tests/
│   ├── backend/           # Unit tests (risk, fraud, state machine, APIs)
│   ├── cases/             # Selenium E2E tests
│   ├── framework/
│   │   └── healing/       # Self-healing driver, heuristic matcher, LLM repair
│   ├── conftest.py        # Fixtures (WebDriver, URLs, credentials)
│   └── helpers.py         # HTTP helpers for test flows
├── docs/
│   └── prompts/           # LLM prompt templates
├── report/                # LaTeX project report & figures
├── .env.example
├── pytest.ini
└── LICENSE
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- Chrome (Firefox recommended for cross-browser runs)
- An [OpenAI API key](https://platform.openai.com/api-keys) for fraud analysis & self-healing

### 1 · Environment

Copy the example env file and fill in your keys:

```bash
cp .env.example .env
```

| Variable                                           | Purpose                                           |
| -------------------------------------------------- | ------------------------------------------------- |
| `OPENAI_API_KEY`                                   | Required — LLM fraud analysis & selector repair   |
| `ARES_FRONTEND_URL`                                | Frontend origin (default `http://localhost:5173`) |
| `ARES_GOOGLE_CLIENT_ID` / `ARES_GOOGLE_SECRET`     | Google OAuth 2.0                                  |
| `ARES_FACEBOOK_CLIENT_ID` / `ARES_FACEBOOK_SECRET` | Facebook OAuth 2.0                                |

### 2 · Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver      # → http://localhost:8000
```

### 3 · Frontend

```bash
cd frontend
npm install
npm run dev                     # → http://localhost:5173
```

### 4 · Seed Demo Data

```bash
cd backend
python manage.py seed_demo_data
```

This creates the following users (all demo accounts share the password `DemoPass123!`):

| Email                           | State                             |
| ------------------------------- | --------------------------------- |
| `admin@example.com`             | Admin (password: `AdminPass123!`) |
| `demo_active_local@example.com` | Active (known IP)                 |
| `demo_active_newip@example.com` | Active (new IP)                   |
| `demo_locked@example.com`       | Locked                            |
| `demo_challenged@example.com`   | Challenged                        |
| `demo_suspended@example.com`    | Suspended                         |

---

## Running Tests

```bash
# Activate the backend venv first
source backend/venv/bin/activate   # Windows: .\backend\venv\Scripts\Activate.ps1
pip install -r tests/requirements.txt

# Backend unit tests
pytest tests/backend/ -v

# E2E tests (start both backend & frontend first, then seed demo data)
ARES_HEADLESS=1 pytest tests/cases/ -v
# Windows:
#   $env:ARES_HEADLESS = "1"
#   pytest tests/cases/ -v
```

Self-healing logs are written to `tests/artifacts/heal_log.jsonl`.

---

## How Self-Healing Works

```
Selenium find_element fails
        │
        ▼
  ┌─────────────┐     found     ┌──────────┐
  │  Heuristic   │ ──────────► │  Resume   │
  │  Matcher     │              │  Test     │
  └──────┬──────┘              └──────────┘
         │ not found
         ▼
  ┌─────────────┐     found     ┌──────────┐
  │  LLM Repair  │ ──────────► │  Resume   │
  │  (OpenAI)    │              │  Test     │
  └──────┬──────┘              └──────────┘
         │ not found
         ▼
    Test Fails
```

1. **Intercept** — `HealingWebDriver` wraps the standard Selenium driver and catches `NoSuchElementException`.
2. **Heuristic match** — The DOM snapshotter captures the page, and the heuristic matcher searches for a likely replacement using attribute similarity.
3. **LLM repair** — If heuristics fail, a DOM snippet is sent to OpenAI to generate a new selector.
4. **Registry** — Successful repairs are cached in a registry so the same fix is reused instantly next time.

---

## License

This project is licensed under the [MIT License](LICENSE).

---

## Authors

- **Ansar Myrzagerey**
- **Rasul Ibrahimzade**
- **Alhassan Raad Jassim Al-Badri**

Built as part of **CS 458 — Software Verification & Validation** (Bilkent University, 2026 Spring).
