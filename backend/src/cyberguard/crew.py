import os
from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task

# --- IMPORTS ---
from .tools import (
    read_security_logs,
    analyze_log_anomalies,
    check_threat_intelligence,
    get_all_threat_intelligence,
    build_attack_timeline,
    execute_containment_playbook
)

@CrewBase
class Cyberguard:
    """Cyberguard - PRODUCTION READY 2026"""

    agents_config = 'config/agents.yaml'
    tasks_config = 'config/tasks.yaml'
    
    # Use the flagship Llama 3.3 model
    MODEL_NAME = "groq/llama-3.3-70b-versatile"

    # --- AGENTS ---

    @agent
    def sentry_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['sentry_agent'],
            llm=self.MODEL_NAME,
            verbose=True,
            allow_delegation=False, # Sentry works alone
            tools=[analyze_log_anomalies],
            system_template="You are a Log Analyst. Use 'analyze_log_anomalies' to find threats."
        )

    @agent
    def hunter_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['hunter_agent'],
            llm=self.MODEL_NAME,
            verbose=True,
            allow_delegation=False, # Hunter works alone
            tools=[check_threat_intelligence],
            system_template="You are a Threat Analyst. Use 'check_threat_intelligence' to verify IPs."
        )

    @agent
    def detective_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['detective_agent'],
            llm=self.MODEL_NAME,
            verbose=True,
            # CRITICAL FIX: Disable delegation to save 2000+ tokens
            allow_delegation=False, 
            tools=[build_attack_timeline],
            system_template="You are a Forensic Detective. Use 'build_attack_timeline' on 'data/simulation_logs.csv'."
        )

    @agent
    def judge_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['judge_agent'],
            llm=self.MODEL_NAME,
            verbose=True,
            # CRITICAL FIX: Disable delegation
            allow_delegation=False,
            system_template="You are the Strategic Judge. Calculate the risk score based on findings."
        )

    @agent
    def medic_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['medic_agent'],
            llm=self.MODEL_NAME,
            verbose=True,
            allow_delegation=False,
            tools=[execute_containment_playbook], 
            system_template="You are the Incident Responder. Use 'execute_containment_playbook' to block threats."
        )

    @agent
    def scribe_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['scribe_agent'],
            llm=self.MODEL_NAME,
            verbose=True,
            allow_delegation=False,
            system_template="You are the Scribe. Write a markdown report."
        )

    # --- TASKS ---

    @task
    def sentry_task(self) -> Task:
        return Task(config=self.tasks_config['sentry_task'])

    @task
    def hunter_task(self) -> Task:
        return Task(config=self.tasks_config['hunter_task'])

    @task
    def detective_task(self) -> Task:
        return Task(config=self.tasks_config['detective_task'])

    @task
    def judge_task(self) -> Task:
        return Task(config=self.tasks_config['judge_task'])

    @task
    def medic_task(self) -> Task:
        return Task(config=self.tasks_config['medic_task'])

    @task
    def scribe_task(self) -> Task:
        return Task(
            config=self.tasks_config['scribe_task'],
            output_file='incident_report.md' # Maintained for server.py compatibility
        )

    # --- CREW ---

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
            # CRITICAL FIX: Super Slow Mode
            # 3 requests per minute = 20 seconds pause between actions.
            # This ensures the 6000 token bucket refills.
            max_rpm=3, 
            cache=False,
            memory=False,
            allow_delegation=False
        )