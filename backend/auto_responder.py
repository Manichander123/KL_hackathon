"""
Auto-Response Engine — generates and optionally executes containment actions
based on the structured incident report.
"""

import json
import logging
import os
import platform
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).parent
AUDIT_PATH = BACKEND_DIR / "data" / "response_audit.json"


def _load_audit() -> List[Dict]:
    """Load the response audit log from disk."""
    if AUDIT_PATH.exists():
        try:
            with open(AUDIT_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return []
    return []


def _save_audit(entries: List[Dict]) -> None:
    """Persist the audit log to disk."""
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(AUDIT_PATH, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=2, default=str)


def execute_response(report: Optional[Dict] = None, dry_run: bool = True) -> List[Dict]:
    """
    Read the structured report and execute containment actions.

    Args:
        report: The structured report dict (from /report/structured).
        dry_run: If True (default), only log commands without executing.

    Returns:
        List of action records appended to the audit log.
    """
    if report is None:
        return []

    actions: List[Dict] = []
    severity = (report.get("severity") or "").upper()
    source_ip_raw = report.get("source_ip") or ""

    # Only respond to CRITICAL or HIGH severity
    if severity not in ("CRITICAL", "HIGH"):
        logger.info("Severity is %s — no auto-response triggered.", severity)
        return actions

    # Parse source IPs (may be comma-separated or space-separated)
    import re
    ips = re.findall(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}", source_ip_raw)

    if not ips:
        logger.info("No source IPs found in report — no auto-response triggered.")
        return actions

    is_linux = platform.system().lower() == "linux"

    for ip in ips:
        command = f"iptables -A INPUT -s {ip} -j DROP"
        executed = False

        if not dry_run and is_linux:
            try:
                subprocess.run(
                    ["iptables", "-A", "INPUT", "-s", ip, "-j", "DROP"],
                    check=True,
                    capture_output=True,
                    timeout=10,
                )
                executed = True
                logger.warning("EXECUTED iptables block on %s", ip)
            except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired) as e:
                logger.error("Failed to execute iptables for %s: %s", ip, e)
                executed = False
        else:
            logger.info("DRY RUN: would execute: %s", command)

        action_record = {
            "timestamp": datetime.now().isoformat(),
            "ip": ip,
            "action": command,
            "dry_run": dry_run,
            "executed": executed,
        }
        actions.append(action_record)

    # Persist to audit log
    audit = _load_audit()
    audit.extend(actions)
    _save_audit(audit)

    return actions


def get_audit_log() -> List[Dict]:
    """Return the full response audit log."""
    return _load_audit()
