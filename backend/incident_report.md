# Executive Summary
On March 14, 2026, our system experienced a coordinated cyber attack involving Web Scanning, Brute Force, and SQL Injection. The attack sequence began with a Web Scanner (203.0.113.8) scanning our system from 10:44:21 to 10:44:35, followed by a Brute Force attack (192.168.1.55) from 10:49:21 to 10:49:50, and culminating in SQL Injection attacks (45.33.22.11) from 11:04:21 to 11:06:36. The SQL Injection attacks demonstrated malicious intent to damage or extract sensitive data, resulting in a high-risk situation.

# Cyber Kill Chain Analysis
## Phase 1: Reconnaissance
The Web Scanner (203.0.113.8) began scanning our system at 10:44:21, as indicated by 404_Not_Found errors for various sensitive files and directories. This scan continued until 10:44:35.

## Phase 2: Weaponization & Delivery
The Brute Force attack (192.168.1.55) started at 10:49:21, with repeated Failed_Login attempts until 10:49:50.

## Phase 3: Exploitation & Actions on Objectives
The SQL Injection attack (45.33.22.11) occurred at 11:04:21, with a 500_Server_Error for the query "/products?id=1 OR 1=1". This was followed by additional SQL Injection attempts at 11:05:06 and 11:05:51, with queries "/login?user=admin' --" and "/api/v1/users?id=1; DROP TABLE logs", respectively. Another attempt was made at 11:06:36 with the query "/search?q=' UNION SELECT username, password FROM users --".

# Indicators of Compromise (IOCs)
- 192.168.1.55 (Brute Force)
- 45.33.22.11 (SQL Injection)
- 203.0.113.8 (Web Scanning)

# Risk Quantification
Risk Score: 100
Severity: CRITICAL
The Risk Score is calculated based on the CRITICAL SCORING RULES, considering the presence of SQL Injection, Brute Force, and Web Scanning, as well as the coordinated nature of the attack.

# Containment & Remediation
To contain and remediate the attack, the following iptables commands should be executed:
iptables -A INPUT -s 192.168.1.55 -j DROP
iptables -A INPUT -s 45.33.22.11 -j DROP
iptables -A INPUT -s 203.0.113.8 -j DROP

Attack Type: SQL Injection, Brute Force, Web Scanning
Source IP: 45.33.22.11 

Note: The Source IP listed is the IP associated with the SQL Injection attack, which is considered the most critical component of this incident.