import os
from crewai import Agent, Crew, Process, Task, LLM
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


def _build_llm():
    """Build LLM instance based on LLM_BACKEND env var (groq or ollama)."""
    backend = os.environ.get("LLM_BACKEND", "groq").strip().lower()
    if backend == "ollama":
        model = os.environ.get("OLLAMA_MODEL", "deepseek-r1:1.5b").strip()
        return LLM(
            model=f"ollama/{model}",
            base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
            request_timeout=120,
        )
    # Default: groq
    return "groq/llama-3.3-70b-versatile"


# Module-level so server.py can inspect it
ACTIVE_LLM_BACKEND = os.environ.get("LLM_BACKEND", "groq").strip().lower()
ACTIVE_LLM_MODEL = (
    f"ollama/{os.environ.get('OLLAMA_MODEL', 'deepseek-r1:1.5b').strip()}"
    if ACTIVE_LLM_BACKEND == "ollama"
    else "groq/llama-3.3-70b-versatile"
)


@CrewBase
class Cyberguard:
    """Cyberguard - PRODUCTION READY 2026"""

    agents_config = 'config/agents.yaml'
    tasks_config = 'config/tasks.yaml'
    
    # Use the flagship Llama 3.3 model
    MODEL_NAME = "groq/llama-3.3-70b-versatile"

    # Evaluate the LLM connection at class level instead of inside __init__
    # This prevents TypeError: super(type, obj): obj must be an instance or subtype of type 
    # since @CrewBase handles instantiation directly in newer versions.
    _llm = _build_llm()

    # --- AGENTS ---

    @agent
    def sentry_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['sentry_agent'],
            llm=self._llm,

            verbose=True,
            allow_delegation=False, # Sentry works alone
            tools=[analyze_log_anomalies],
            system_template="You are a Log Analyst. Use 'analyze_log_anomalies' to find threats."
        )

    @agent
    def hunter_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['hunter_agent'],
            llm=self._llm,
            verbose=True,
            allow_delegation=False, # Hunter works alone
            tools=[check_threat_intelligence],
            system_template="You are a Threat Analyst. Use 'check_threat_intelligence' to verify IPs."
        )

    @agent
    def detective_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['detective_agent'],
            llm=self._llm,
            verbose=True,
            # CRITICAL FIX: Disable delegation to save 2000+ tokens
            allow_delegation=False, 
            tools=[build_attack_timeline],
            system_template="You are a Forensic Detective. Use 'build_attack_timeline' on the simulation logs file."
        )

    @agent
    def judge_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['judge_agent'],
            llm=self._llm,
            verbose=True,
            # CRITICAL FIX: Disable delegation
            allow_delegation=False,
            system_template="You are the Strategic Judge. Calculate the risk score based on findings."
        )

    @agent
    def medic_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['medic_agent'],
            llm=self._llm,
            verbose=True,
            allow_delegation=False,
            tools=[execute_containment_playbook], 
            system_template="You are the Incident Responder. Use 'execute_containment_playbook' to block threats."
        )

    @agent
    def scribe_agent(self) -> Agent:
        return Agent(
            config=self.agents_config['scribe_agent'],
            llm=self._llm,
            verbose=True,
            allow_delegation=False,
            system_template="You are the Scribe. Write a markdown report."
        )

    # --- TASKS ---

    @task
    def sentry_task(self) -> Task:
        config = dict(self.tasks_config['sentry_task'])
        # Inject anomaly detection context if available
        anomaly_ctx = os.environ.get("ANOMALY_CONTEXT", "")
        if anomaly_ctx:
            config["description"] = anomaly_ctx + "\n\n" + config.get("description", "")
        return Task(config=config)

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
            output_file=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'incident_report.md') # Maintained for server.py compatibility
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