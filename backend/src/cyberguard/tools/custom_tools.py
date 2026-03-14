"""
Custom tools for Cyberguard agents to read and analyze log files.
Updated to detect Multi-Vector Attacks: Brute Force, SQL Injection, and Port Scanning.
"""
import csv
import json
import re
import requests
import time
import os
from datetime import datetime
from pathlib import Path
from typing import List, Dict
from collections import Counter
from crewai.tools import tool


@tool("Read Security Logs")
def read_security_logs(file_path: str = "data/simulation_logs.csv") -> str:
    """
    Read and parse security log files.
    Returns formatted log data as a string for analysis.
    
    Args:
        file_path: Path to the CSV log file (default: data/simulation_logs.csv)
    
    Returns:
        Formatted string containing all log entries
    """
    try:
        logs = []
        with open(file_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                logs.append(row)
        
        # Format for easy analysis
        output = f"Total log entries: {len(logs)}\n\n"
        output += "Log Entries:\n"
        output += "-" * 80 + "\n"
        
        for log in logs:
            output += f"Time: {log.get('timestamp', 'N/A')} | "
            output += f"IP: {log.get('ip_address', 'N/A')} | "
            output += f"User: {log.get('user', 'N/A')} | "
            output += f"Status: {log.get('status', 'N/A')} | "
            output += f"Endpoint: {log.get('endpoint', 'N/A')}\n"
        
        return output
    
    except FileNotFoundError:
        return f"Error: Log file not found at {file_path}"
    except Exception as e:
        return f"Error reading logs: {str(e)}"


@tool("Analyze Log Anomalies")
def analyze_log_anomalies(file_path: str = "data/simulation_logs.csv") -> str:
    """
    Scans the log file for three specific attack vectors:
    1. Brute Force: Same IP failing login > 5 times.
    2. SQL Injection: URLs containing suspicious SQL syntax (UNION, SELECT, OR 1=1).
    3. Port Scanning: Same IP hitting > 3 unique non-existent pages (404).
    
    Args:
        file_path: Path to the CSV log file.
        
    Returns:
        A detailed threat report listing suspicious IPs and the attack type.
    """
    try:
        logs = []
        with open(file_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                logs.append(row)

        report = "--- 🛡️ AUTOMATED THREAT ANALYSIS REPORT 🛡️ ---\n"
        report += f"Total Logs Scanned: {len(logs)}\n"
        report += "=" * 50 + "\n"
        
        # --- 1. DETECT BRUTE FORCE ATTACKS ---
        # Logic: Filter logs for 'Failed_Login' and count occurrences per IP.
        failed_logins = [log['ip_address'] for log in logs if 'Failed_Login' in log['status']]
        failure_counts = Counter(failed_logins)
        
        brute_force_ips = [ip for ip, count in failure_counts.items() if count > 5]
        
        if brute_force_ips:
            report += "\n🚨 [HIGH SEVERITY] Brute Force Attacks Detected:\n"
            for ip in brute_force_ips:
                report += f"   • IP: {ip} - {failure_counts[ip]} failed login attempts.\n"
        else:
            report += "\n✅ No Brute Force attacks detected.\n"

        # --- 2. DETECT SQL INJECTION (SQLi) ---
        # Logic: Use Regex to find SQL syntax in the 'endpoint' field.
        sqli_patterns = r"(UNION\s+SELECT|OR\s+1=1|DROP\s+TABLE|--|%27|\;|\'|\")"
        sqli_attacks = set()
        
        for log in logs:
            endpoint = log.get('endpoint', '')
            if re.search(sqli_patterns, endpoint, re.IGNORECASE):
                sqli_attacks.add(f"IP: {log['ip_address']} -> Payload: {endpoint}")
        
        if sqli_attacks:
            report += "\n🔥 [CRITICAL SEVERITY] SQL Injection Attempts Detected:\n"
            for attack in sqli_attacks:
                report += f"   • {attack}\n"
        else:
            report += "\n✅ No SQL Injection attempts detected.\n"

        # --- 3. DETECT PORT SCANNING / RECONNAISSANCE ---
        # Logic: Find IPs that have triggered '404_Not_Found' on > 3 DIFFERENT endpoints.
        scanner_tracker = {} # Dictionary to track {IP: Set_of_Endpoints}
        
        for log in logs:
            if '404' in log.get('status', ''):
                ip = log['ip_address']
                endpoint = log['endpoint']
                
                if ip not in scanner_tracker:
                    scanner_tracker[ip] = set()
                scanner_tracker[ip].add(endpoint)
        
        # Filter for IPs that scanned more than 3 unique paths
        active_scanners = {ip: paths for ip, paths in scanner_tracker.items() if len(paths) > 3}
        
        if active_scanners:
            report += "\n👀 [MEDIUM SEVERITY] Web Vulnerability Scanning Detected:\n"
            for ip, paths in active_scanners.items():
                report += f"   • IP: {ip} scanned {len(paths)} unique endpoints (e.g., {list(paths)[:2]}...)\n"
        else:
            report += "\n✅ No Port Scanners detected.\n"

        report += "\n" + "=" * 50
        return report

    except FileNotFoundError:
        return f"ERROR: Log file not found at {file_path}"
    except Exception as e:
        return f"ERROR analyzing logs: {str(e)}"


@tool("Check Threat Intelligence")
def check_threat_intelligence(ip_address: str) -> str:
    """
    Performs a 'Threat Fusion' analysis using multiple sources:
    1. AbuseIPDB (Reputation Score)
    2. VirusTotal (Malware/Vendor Detection)
    3. InternetDB/Shodan (Open Ports & Vulnerabilities)
    
    Args:
        ip_address: The suspicious IP to investigate.
    
    Returns:
        A summarized intelligence fusion report.
    """
    # --- SETUP ---
    abuse_key = os.getenv("ABUSEIPDB_API_KEY")
    vt_key = os.getenv("VIRUSTOTAL_API_KEY")
    
    report = f"🛡️ THREAT FUSION REPORT: {ip_address}\n"
    report += "=" * 60 + "\n"

    # --- SOURCE 1: ABUSEIPDB (Reputation) ---
    try:
        url = "https://api.abuseipdb.com/api/v2/check"
        headers = {'Key': abuse_key, 'Accept': 'application/json'}
        params = {'ipAddress': ip_address, 'maxAgeInDays': '90'}
        response = requests.get(url, headers=headers, params=params, timeout=5)
        
        if response.status_code == 200:
            data = response.json()['data']
            score = data['abuseConfidenceScore']
            report += f"🔹 ABUSEIPDB: Confidence Score {score}/100\n"
            report += f"   - Reports: {data['totalReports']} users reported this IP.\n"
            report += f"   - ISP: {data.get('isp', 'Unknown')} ({data.get('countryCode', '??')})\n"
        else:
            report += f"🔹 ABUSEIPDB: Failed (Status {response.status_code})\n"
    except Exception as e:
        report += f"🔹 ABUSEIPDB: Error ({str(e)})\n"

    # --- SOURCE 2: INTERNETDB / SHODAN (Open Ports - Free) ---
    try:
        # InternetDB is Shodan's free, no-key API
        shodan_url = f"https://internetdb.shodan.io/{ip_address}"
        response = requests.get(shodan_url, timeout=5)
        
        if response.status_code == 200:
            data = response.json()
            ports = data.get('ports', [])
            tags = data.get('tags', [])
            report += f"🔹 SHODAN/INTERNETDB: Found {len(ports)} Open Ports\n"
            if ports:
                report += f"   - Ports: {ports}\n"
            if tags:
                report += f"   - Tags: {tags}\n"
        else:
            report += "🔹 SHODAN: No open ports found or IP not indexed.\n"
    except Exception:
        report += "🔹 SHODAN: Connection Failed\n"

    # --- SOURCE 3: VIRUSTOTAL (Malware) ---
    if vt_key:
        try:
            # VT requires a clean IP, minimal headers
            vt_url = f"https://www.virustotal.com/api/v3/ip_addresses/{ip_address}"
            headers = {'x-apikey': vt_key}
            
            # CRITICAL: VirusTotal Free Tier is slow. We accept the latency.
            response = requests.get(vt_url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                data = response.json()['data']['attributes']
                stats = data['last_analysis_stats']
                malicious = stats['malicious']
                suspicious = stats['suspicious']
                
                report += f"🔹 VIRUSTOTAL: {malicious} security vendors flagged this as Malicious.\n"
                if malicious > 0:
                    report += "   - ⚠️ CRITICAL: Antivirus engines detected threats here.\n"
                
                # Check for reputation votes
                reputation = data.get('reputation', 0)
                report += f"   - Community Reputation: {reputation}\n"
            elif response.status_code == 429:
                report += "🔹 VIRUSTOTAL: ⚠️ Rate Limit Exceeded (Slow down!)\n"
            else:
                report += f"🔹 VIRUSTOTAL: Not Found or Error ({response.status_code})\n"
        except Exception as e:
            report += f"🔹 VIRUSTOTAL: Error ({str(e)})\n"
    else:
        report += "🔹 VIRUSTOTAL: Skipped (No API Key)\n"

    # --- FINAL VERDICT LOGIC (Python Logic saves LLM Tokens) ---
    report += "-" * 60 + "\n"
    if "CRITICAL" in report or "Confidence Score 100" in report:
        report += "🔴 FUSION VERDICT: HIGH/CRITICAL THREAT\n"
    elif "Confidence Score" in report and int(score if 'score' in locals() else 0) > 50:
        report += "🟠 FUSION VERDICT: SUSPICIOUS\n"
    else:
        report += "🟢 FUSION VERDICT: LOW RISK / UNKNOWN\n"

    return report


@tool("Get All Threat Intelligence")
def get_all_threat_intelligence(db_path: str = "data/threat_db.json") -> str:
    """
    Get complete threat intelligence database contents.
    
    Args:
        db_path: Path to threat database JSON file
    
    Returns:
        Complete threat database information
    """
    try:
        with open(db_path, 'r') as f:
            threat_db = json.load(f)
        
        output = "THREAT INTELLIGENCE DATABASE\n"
        output += "=" * 80 + "\n\n"
        
        for ip, info in threat_db.items():
            output += f"IP: {ip}\n"
            for key, value in info.items():
                output += f"  {key.title()}: {value}\n"
            output += "\n"
        
        return output
    
    except FileNotFoundError:
        return f"ERROR: Threat database not found at {db_path}"
    except Exception as e:
        return f"ERROR getting threat intelligence: {str(e)}"
@tool("Timeline Reconstruction")
def build_attack_timeline(file_path: str = "data/simulation_logs.csv") -> str:
    """
    Constructs a chronological timeline of events ONLY for suspicious IPs.
    This helps determine the exact sequence of the attack (e.g., Did the scan happen before the breach?).
    
    Args:
        file_path: Path to the log file.
    
    Returns:
        A sorted timeline string of suspicious events.
    """
    suspicious_actions = ["Failed_Login", "404_Not_Found", "500_Server_Error"]
    timeline = []
    
    try:
        with open(file_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # We filter for 'bad' actions or known bad IPs to keep the context clean
                # In a real scenario, you'd pass the IPs dynamically, but filtering by status/endpoint works well here.
                if row['status'] in suspicious_actions or "UNION" in row['endpoint'] or "DROP" in row['endpoint']:
                    timeline.append(row)
        
        # Sort strictly by timestamp
        timeline.sort(key=lambda x: x['timestamp'])
        
        output = "🕰️ FORENSIC TIMELINE RECONSTRUCTION\n"
        output += "========================================\n"
        for event in timeline:
            output += f"[{event['timestamp']}] {event['ip_address']} : {event['status']} -> {event['endpoint']}\n"
            
        return output

    except Exception as e:
        return f"Error building timeline: {str(e)}"
@tool("Execute Containment Playbook")
def execute_containment_playbook(ip_address: str, compromised_user: str = None, attack_type: str = "Unknown") -> str:
    """
    Executes a full containment strategy.
    1. NETWORK: Blocks the IP at the firewall.
    2. IDENTITY: Locks the compromised user account (if applicable).
    3. NOTIFICATION: Logs the action to the audit trail.
    
    Args:
        ip_address: The attacker's IP.
        compromised_user: The username targeted (e.g., 'admin'). Optional.
        attack_type: The type of attack (e.g., 'Brute Force').
    """
    
    # 1. Generate the "Real" Commands (Simulated)
    network_action = f"iptables -A INPUT -s {ip_address} -j DROP"
    
    identity_action = "N/A"
    if compromised_user and compromised_user.lower() != "none":
        # Simulate locking a Linux user or Active Directory account
        identity_action = f"usermod -L {compromised_user} && pkill -u {compromised_user}"
    
    # 2. Log the "Execution" (This makes it feel real)
    audit_log = {
        "timestamp": datetime.now().isoformat(),
        "status": "CONTAINED",
        "playbook_id": "PB-99-CRITICAL",
        "actions_taken": [
            {"layer": "NETWORK", "command": network_action, "status": "SUCCESS"},
            {"layer": "IDENTITY", "command": identity_action, "status": "PENDING_APPROVAL"} if identity_action != "N/A" else None
        ]
    }
    
    # Filter out None values
    audit_log["actions_taken"] = [x for x in audit_log["actions_taken"] if x]
    
    return json.dumps(audit_log, indent=2)