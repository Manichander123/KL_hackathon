# How to Run Cyberguard (Frontend + Backend)

## Prerequisites

- **Python** >= 3.10, < 3.14  
- **Node.js** (for the frontend)  
- **UV** (Python): `pip install uv`  
- **API key**: CrewAI uses an LLM (e.g. Groq). Set the required key in the backend (see below).

---

## 1. Backend (FastAPI + CrewAI)

Run everything from the **backend** directory so the report file is written where the API expects it.

```powershell
cd backend
```

### Install dependencies (UV)

```powershell
uv sync
```

Or, if you use CrewAI CLI:

```powershell
crewai install
```

### Environment

Create a `.env` in `backend/` if needed. The crew is configured to use Groq (`groq/llama-3.3-70b-versatile`), so you typically need:

- `GROQ_API_KEY=your_key`

If you switch the model in `src/cyberguard/crew.py` to an OpenAI model, set `OPENAI_API_KEY` instead.

### Start the API server

From the **backend** folder:

```powershell
uv run uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

Or with Python:

```powershell
uv run python -m uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

- API: **http://localhost:8000**  
- Docs: **http://localhost:8000/docs**

Leave this terminal open.

---

## 2. Frontend (React + Vite)

Open a **new** terminal.

```powershell
cd frontend
```

### Install dependencies

```powershell
npm install
```

### (Optional) Point to a different API

If the API is not on `http://localhost:8000`, create or edit `frontend/.env`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

### Start the dev server

```powershell
npm run dev
```

- App: **http://localhost:5173** (or the port Vite prints).

---

## 3. Quick test

1. Open **http://localhost:5173** in the browser.  
2. **Upload CSV**: Control Panel → “Upload CSV” → choose a log CSV (e.g. `backend/data/simulation_logs.csv`).  
3. Or **Run Simulation**: choose an attack type and click “Run Simulation” or “Start Investigation”.  
4. Wait until Backend Status is “Idle”; then check the Incident card and **Report** page for the generated incident report.

---

## One-line recap

**Terminal 1 (backend):**

```powershell
cd backend && uv sync && uv run uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

**Terminal 2 (frontend):**

```powershell
cd frontend && npm install && npm run dev
```

Then open **http://localhost:5173**.
