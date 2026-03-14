import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, BackgroundTasks, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sse_starlette.sse import EventSourceResponse
import re
from typing import Dict, Any

# Ensure the src directory is on the path to import the package
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(CURRENT_DIR, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from cyberguard.main import run as run_crew  # noqa: E402
from cyberguard.crew import ACTIVE_LLM_BACKEND, ACTIVE_LLM_MODEL  # noqa: E402
from tail_watcher import start_watcher, subscribe, unsubscribe  # noqa: E402
from anomaly_detector import AnomalyDetector  # noqa: E402
from auto_responder import execute_response, get_audit_log  # noqa: E402
import pandas as pd  # noqa: E402

# Shared anomaly detector instance
anomaly_detector = AnomalyDetector()

# Anomaly summary string injected into SENTRY agent context
anomaly_context: Optional[str] = None

# Default dry-run mode from env
AUTO_RESPOND_DRY_RUN = os.environ.get("AUTO_RESPOND_DRY_RUN", "true").strip().lower() != "false"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start the live log ingestor as a background task
    watcher_task = asyncio.create_task(start_watcher())
    yield
    watcher_task.cancel()
    try:
        await watcher_task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="Cyberguard API", version="1.0.0", lifespan=lifespan)

# CORS for local frontend (include 8080 for alternate dev server port)
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Simple in-memory status flag
_status: str = "idle"


def _run_simulation_task():
    global _status, anomaly_context
    try:
        _status = "running"

        # Run anomaly detection on current logs before passing to crew
        csv_path = os.path.join(CURRENT_DIR, "data", "simulation_logs.csv")
        if os.path.exists(csv_path):
            try:
                df = pd.read_csv(csv_path)
                df = anomaly_detector.score_dataframe(df)
                summary = anomaly_detector.get_summary()
                if summary["anomalous_ips"]:
                    anomaly_context = (
                        "Pre-analysis anomaly detection flagged the following IPs as anomalous: "
                        + ", ".join(summary["anomalous_ips"])
                    )
                    os.environ["ANOMALY_CONTEXT"] = anomaly_context
                else:
                    anomaly_context = None
                    os.environ.pop("ANOMALY_CONTEXT", None)
            except Exception:
                pass

        # Call existing business logic (do not modify)
        run_crew()

        # After crew completes, run auto-response engine
        report_path = os.path.join(CURRENT_DIR, "incident_report.md")
        if os.path.exists(report_path):
            try:
                with open(report_path, "r", encoding="utf-8") as f:
                    md = f.read()
                structured = _parse_report_md(md)
                execute_response(structured, dry_run=AUTO_RESPOND_DRY_RUN)
            except Exception:
                pass
    finally:
        _status = "idle"


@app.post("/run-simulation")
def run_simulation(background_tasks: BackgroundTasks):
    global _status
    if _status == "running":
        raise HTTPException(status_code=409, detail="Simulation already running")
    background_tasks.add_task(_run_simulation_task)
    return {"accepted": True}


@app.get("/logs", response_class=PlainTextResponse)
def get_logs(path: Optional[str] = None):
    # Default path inferred from tools usage
    logs_path = path or os.path.join(CURRENT_DIR, "data", "simulation_logs.csv")
    if not os.path.isabs(logs_path):
        logs_path = os.path.abspath(logs_path)
    if not os.path.exists(logs_path):
        raise HTTPException(status_code=404, detail=f"Logs not found: {logs_path}")
    try:
        with open(logs_path, "r", encoding="utf-8") as f:
            content = f.read()
        return PlainTextResponse(content, media_type="text/csv; charset=utf-8")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/report", response_class=PlainTextResponse)
def get_report(path: Optional[str] = None):
    report_path = path or os.path.join(CURRENT_DIR, "incident_report.md")
    if not os.path.isabs(report_path):
        report_path = os.path.abspath(report_path)
    if not os.path.exists(report_path):
        raise HTTPException(status_code=404, detail=f"Report not found: {report_path}")
    try:
        with open(report_path, "r", encoding="utf-8") as f:
            content = f.read()
        return PlainTextResponse(content, media_type="text/markdown; charset=utf-8")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/status")
def get_status():
    return {"status": _status}


@app.get("/llm-status")
async def get_llm_status():
    """Return current LLM backend info and Ollama availability."""
    import httpx
    ollama_available = False
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get("http://localhost:11434/api/tags")
            ollama_available = resp.status_code == 200
    except Exception:
        pass
    return {
        "backend": ACTIVE_LLM_BACKEND,
        "model": ACTIVE_LLM_MODEL,
        "ollama_available": ollama_available,
    }


@app.get("/anomaly-report")
def get_anomaly_report():
    """Return the anomaly detection summary from the last scoring run."""
    return anomaly_detector.get_summary()


@app.post("/upload-logs")
def upload_logs(background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    """
    Accept a CSV upload and save it to the expected data directory, then trigger the existing run.
    """
    try:
        data_dir = os.path.join(CURRENT_DIR, "data")
        os.makedirs(data_dir, exist_ok=True)
        dest_path = os.path.join(data_dir, "simulation_logs.csv")
        with open(dest_path, "wb") as out:
            out.write(file.file.read())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded file: {e}")

    # Trigger the pipeline without blocking
    background_tasks.add_task(_run_simulation_task)
    return {"accepted": True}


@app.get("/report/raw", response_class=PlainTextResponse)
def get_report_raw(path: Optional[str] = None):
    # Alias to existing /report
    return get_report(path)


def _parse_report_md(md_text: str) -> Dict[str, Any]:
    """Parse key fields from the incident_report.md without modifying it."""
    # Very lightweight regex-based extraction to avoid business logic duplication
    def find(pattern: str, flags=0) -> Optional[str]:
        m = re.search(pattern, md_text, flags)
        return m.group(1).strip() if m else None

    risk_score = (
        find(r"(?i)risk\s*score\s*[:\*\-]+\s*(\d+)")
        or find(r"(?i)total\s*risk\s*score\s*[:\*]+\s*(\d+)")
        or find(r"(?i)(\d{1,3})\s*/\s*100")
    )
    severity = (
        find(r"(?i)severity\s*[:\-]\s*(.+)")
        or find(r"(?i)\*\*(low|medium|high|critical)\s*severity\*\*", re.IGNORECASE)
    )
    if severity:
        severity = severity.strip().upper() if isinstance(severity, str) else severity

    structured: Dict[str, Any] = {
        "incident_id": find(r"(?i)incident\s*id\s*[:\-]\s*(.+)"),
        "timestamps": {
            "created": find(r"(?i)created\s*[:\-]\s*(.+)"),
            "updated": find(r"(?i)updated\s*[:\-]\s*(.+)"),
        },
        "attack_type": find(r"(?i)attack\s*type\s*[:\-]\s*(.+)") or find(r"(?i)(brute\s*force|sql\s*injection|port\s*scan|web\s*scanning|reconnaissance[^\n]*)", re.IGNORECASE),
        "risk_score": risk_score,
        "severity": severity or find(r"(?i)severity\s*label\s*[:\-]\s*(.+)"),
        "source_ip": find(r"(?i)(?:source\s*ip|ip\s*address|indicators\s*of\s*compromise|iocs)\s*[:\-]\s*([\d\.\s,]+)", re.MULTILINE) or find(r"(?:\*\*)?(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?:\*\*)?\s*[:\-]"),
        "targeted_service": find(r"(?i)(?:target(?:ed)?\s*service|service|weaponization\s*&\s*delivery)\s*[:\-]\s*(.+)"),
        "evidence": None,
        "recommended_actions": [],
        "agent_notes": [],
        "timeline": [],
    }

    # Evidence block: lines under a header containing 'Evidence' or 'Technical Details'
    evidence_match = re.search(r"(?is)^(?:#+\s*)?evidence.*?\n(.*?)(?:\n\s*#+|\Z)", md_text, re.MULTILINE)
    if evidence_match:
        structured["evidence"] = evidence_match.group(1).strip()
    else:
        tech_match = re.search(r"(?is)^(?:#+\s*)?technical\s*details.*?\n(.*?)(?:\n\s*#+|\Z)", md_text, re.MULTILINE)
        if tech_match:
            structured["evidence"] = tech_match.group(1).strip()

    # Recommended actions list: bullets under 'Recommended' or 'Remediation'
    actions_match = re.search(r"(?is)^(?:#+\s*)?(recommended\s*actions|remediation).*?\n(.*?)(?:\n\s*#+|\Z)", md_text, re.MULTILINE)
    if actions_match:
        actions_block = actions_match.group(2)
        actions = [
            re.sub(r"^[\-\*\d\.)\s]+", "", line).strip()
            for line in actions_block.splitlines()
            if line.strip().startswith(("-", "*", "1.", "2.", "3."))
        ]
        structured["recommended_actions"] = [a for a in actions if a]

    # Agent notes: lines like [AGENT] Note text
    notes = re.findall(r"^\s*\[(\w+)\]\s*[:\-]?\s*(.+)$", md_text, re.MULTILINE)
    if notes:
        structured["agent_notes"] = [{"agent": a, "note": t.strip()} for a, t in notes]

    # Timeline: lines with timestamp - event
    timeline = re.findall(r"^\s*(\d{2}:\d{2}:\d{2})\s*[-–]\s*(.+)$", md_text, re.MULTILINE)
    if timeline:
        structured["timeline"] = [{"time": t, "event": e.strip()} for t, e in timeline]

    return structured


@app.get("/report/structured")
def get_report_structured(path: Optional[str] = None):
    report_path = path or os.path.join(CURRENT_DIR, "incident_report.md")
    if not os.path.isabs(report_path):
        report_path = os.path.abspath(report_path)
    if not os.path.exists(report_path):
        raise HTTPException(status_code=404, detail=f"Report not found: {report_path}")
    try:
        with open(report_path, "r", encoding="utf-8") as f:
            md = f.read()
        return _parse_report_md(md)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# SSE stream — live log rows from tail_watcher
# ---------------------------------------------------------------------------

@app.get("/stream")
async def stream_logs():
    """Server-Sent Events endpoint streaming new log rows in real time."""
    q = subscribe()

    async def event_generator():
        try:
            while True:
                try:
                    row = await asyncio.wait_for(q.get(), timeout=30.0)
                    yield json.dumps({"type": "log", "data": row})
                except asyncio.TimeoutError:
                    # Send keep-alive comment to prevent connection timeout
                    yield ": keepalive"
        except asyncio.CancelledError:
            pass
        finally:
            unsubscribe(q)

    return EventSourceResponse(event_generator())


# ---------------------------------------------------------------------------
# Auto-Response Engine endpoints
# ---------------------------------------------------------------------------

from pydantic import BaseModel  # noqa: E402


class AutoRespondRequest(BaseModel):
    dry_run: bool = True


@app.post("/auto-respond")
def trigger_auto_respond(body: AutoRespondRequest):
    """Manually trigger auto-response with configurable dry_run flag."""
    report_path = os.path.join(CURRENT_DIR, "incident_report.md")
    if not os.path.exists(report_path):
        raise HTTPException(status_code=404, detail="No incident report found")
    with open(report_path, "r", encoding="utf-8") as f:
        md = f.read()
    structured = _parse_report_md(md)
    actions = execute_response(structured, dry_run=body.dry_run)
    return {"actions": actions}


@app.get("/response-audit")
def get_response_audit():
    """Return the full auto-response audit log."""
    return get_audit_log()
