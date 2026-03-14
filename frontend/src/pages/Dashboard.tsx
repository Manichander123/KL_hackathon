import { useEffect, useState, useMemo } from "react";
import {
  AlertTriangle,
  Activity,
  Database,
  Bot,
  Clock,
  FileSearch,
  ListChecks,
  MessageSquare,
  Shield,
} from "lucide-react";
import { StatCard } from "@/components/dashboard/StatCard";
import { ControlPanel } from "@/components/dashboard/ControlPanel";
import { AgentFeed } from "@/components/dashboard/AgentFeed";
import { IncidentCard } from "@/components/dashboard/IncidentCard";
import { useNavigate } from "react-router-dom";
import { useBackend } from "@/hooks/useBackend";
import {
  fetchStructuredReport,
  getLlmStatus,
  getAnomalyReport,
  type StructuredReport,
  type LlmStatus,
  type AnomalyReport,
} from "@/lib/api";
import type { Incident } from "@/components/dashboard/IncidentCard";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";

function mapStructuredToIncident(s: StructuredReport | null): Incident | null {
  if (!s) return null;
  const hasData =
    s.risk_score != null ||
    s.attack_type ||
    s.source_ip ||
    s.incident_id ||
    (s.recommended_actions && s.recommended_actions.length > 0);
  if (!hasData) return null;
  const score = s.risk_score != null ? parseInt(s.risk_score, 10) : 0;
  const severity = (s.severity || "").toUpperCase();
  const confidence: "High" | "Medium" | "Low" =
    severity.includes("HIGH") || severity.includes("CRITICAL")
      ? "High"
      : severity.includes("MEDIUM")
        ? "Medium"
        : "Low";
  return {
    id: s.incident_id || "report",
    type: s.attack_type || "Security incident",
    sourceIP: s.source_ip || "N/A",
    location: "N/A",
    riskScore: Number.isNaN(score) ? 0 : score,
    confidence,
    timestamp: new Date(),
    status: "investigating",
  };
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { status, logs, start, reset, sseConnected } = useBackend();
  const [structured, setStructured] = useState<StructuredReport | null>(null);
  const [llmStatus, setLlmStatus] = useState<LlmStatus | null>(null);
  const [anomalyReport, setAnomalyReport] = useState<AnomalyReport | null>(null);

  useEffect(() => {
    if (status !== "idle") {
      if (status === "running") setStructured(null);
      return;
    }
    let mounted = true;
    fetchStructuredReport()
      .then((data) => {
        console.log('fetchStructuredReport response:', data)
        console.log('risk_score from report:', data.risk_score)
        console.log('severity from report:', data.severity)
        console.log('attack_type from report:', data.attack_type)
        if (mounted) setStructured(data && Object.keys(data).length > 0 ? data : null);
        console.log('=== structured report state updated ===')
        console.log('risk_score:', data?.risk_score, typeof data?.risk_score)
        console.log('severity:', data?.severity)
        console.log('will show incident card:', !!data?.risk_score)
      })
      .catch((e) => {
        console.error("fetchStructuredReport error:", e);
      });

    const id = setInterval(() => {
      if (status !== "idle") return;
      fetchStructuredReport()
        .then((data) => {
          console.log('fetchStructuredReport response in interval:', data)
          if (mounted) setStructured(data && Object.keys(data).length > 0 ? data : null);
          console.log('=== structured report state updated (interval) ===')
          console.log('risk_score:', data?.risk_score, typeof data?.risk_score)
          console.log('will show incident card:', !!data?.risk_score)
        })
        .catch((e) => {
          console.error("fetchStructuredReport interval error:", e);
        });
    }, 5000);
    return () => {
      mounted = false;
      clearInterval(id);
    };
  }, [status]);

  // Fetch LLM status on mount
  useEffect(() => {
    getLlmStatus().then(setLlmStatus).catch(() => {});
  }, []);

  // Fetch anomaly report on mount and after each simulation
  useEffect(() => {
    getAnomalyReport().then(setAnomalyReport).catch(() => {});
  }, [status]);

  const incident = useMemo(() => mapStructuredToIncident(structured), [structured]);
  const isInvestigating = status === "running";

  const activeIncidents = incident ? 1 : 0;
  const riskLevel = incident?.riskScore ?? (structured?.risk_score != null ? parseInt(String(structured.risk_score), 10) : 0);

  return (
    <div className="p-6 space-y-6">
      {/* Header badges: LLM Backend + Live Log Indicator */}
      <div className="flex items-center gap-3 flex-wrap">
        {llmStatus && (
          <Badge
            variant="secondary"
            className={
              llmStatus.backend === "ollama"
                ? "bg-green-500/20 text-green-400 border-green-500/30"
                : "bg-blue-500/20 text-blue-400 border-blue-500/30"
            }
          >
            LLM: {llmStatus.backend} ({llmStatus.model})
          </Badge>
        )}
        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <span
            className={`inline-block h-2 w-2 rounded-full ${
              sseConnected
                ? "bg-green-500 animate-pulse"
                : "bg-gray-400"
            }`}
          />
          {sseConnected ? "Live Feed" : "Polling"}
        </div>
      </div>

      {/* System Overview Cards */}
      <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Active Incidents"
          value={activeIncidents}
          icon={AlertTriangle}
          severity={activeIncidents > 0 ? "critical" : "safe"}
          subtitle={activeIncidents > 0 ? "Requires attention" : "All clear"}
        />
        <StatCard
          title="Risk Level"
          value={`${riskLevel}%`}
          icon={Activity}
          severity={
            riskLevel >= 80
              ? "critical"
              : riskLevel >= 60
                ? "high"
                : riskLevel >= 40
                  ? "medium"
                  : "safe"
          }
          subtitle={
            riskLevel >= 80
              ? "Critical threat"
              : riskLevel >= 60
              ? "High risk"
              : riskLevel >= 40
              ? "Moderate"
              : "Low risk"
          }
        />
        <StatCard
          title="Logs Analyzed"
          value={logs.length.toLocaleString()}
          icon={Database}
          severity="default"
          subtitle="This session"
        />
        <StatCard
          title="Backend Status"
          value={status === "running" ? "Running" : "Idle"}
          icon={Bot}
          severity={status === "running" ? "medium" : "safe"}
          subtitle={status === "running" ? "Processing" : "Ready"}
        />
      </section>

      {/* Anomaly Detection Panel */}
      {anomalyReport && (
        <Card className="border-border">
          <CardHeader className="pb-2">
            <CardTitle className="text-base flex items-center gap-2">
              <Shield className="w-4 h-4" />
              Anomaly Detection
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-4 flex-wrap">
              <span className="text-sm text-muted-foreground">
                Anomalous IPs: <span className="font-bold text-foreground">{anomalyReport.anomalous_count}</span>
              </span>
              {anomalyReport.anomalous_ips.map((ip) => (
                <Badge
                  key={ip}
                  variant="secondary"
                  className="bg-red-500/20 text-red-400 border-red-500/30"
                >
                  {ip}
                </Badge>
              ))}
              {anomalyReport.anomalous_count === 0 && (
                <Badge variant="secondary" className="bg-safe/20 text-safe border-safe/30">
                  All Clear
                </Badge>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Main Content */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Control Panel */}
        <div className="lg:col-span-3">
          <ControlPanel
            onSimulate={(_attackType: string) => {
              start();
            }}
            onStartInvestigation={() => start()}
            onReset={() => {
              reset();
              setStructured(null);
              setAnomalyReport(null);
            }}
            isInvestigating={isInvestigating}
          />
        </div>


        {/* Live Agent Feed */}
        <div className="lg:col-span-5 h-[580px]">
          <AgentFeed logs={logs} />
        </div>


        {/* Incident Summary + Incident Dashboard */}
        <div className="lg:col-span-4 space-y-4">
          <IncidentCard
            incident={incident}
            onViewReport={() => navigate("/report")}
            onDownload={() => {}}
            onViewReasoning={() => navigate("/investigation")}
          />

          {/* Incident Dashboard: Timeline, Evidence, Risk, Actions, Agent Notes */}
          {(structured &&
            (structured.timeline?.length ||
              structured.evidence ||
              structured.risk_score != null ||
              (structured.recommended_actions && structured.recommended_actions.length > 0) ||
              (structured.agent_notes && structured.agent_notes.length > 0))) && (
            <Card className="border-border">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">Incident Details</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                {/* Risk score & severity badge */}
                {(structured.risk_score != null || structured.severity) && (
                  <div className="flex flex-wrap items-center gap-2">
                    {structured.risk_score != null && (
                      <span className="text-2xl font-bold text-foreground">
                        Risk: {structured.risk_score}/100
                      </span>
                    )}
                    {structured.severity && (
                      <Badge
                        variant="secondary"
                        className={
                          String(structured.severity).toUpperCase().includes("HIGH") ||
                          String(structured.severity).toUpperCase().includes("CRITICAL")
                            ? "bg-high/20 text-high border-high/30"
                            : String(structured.severity).toUpperCase().includes("MEDIUM")
                              ? "bg-medium/20 text-medium border-medium/30"
                              : "bg-safe/20 text-safe border-safe/30"
                        }
                      >
                        {structured.severity}
                      </Badge>
                    )}
                  </div>
                )}

                {/* Timeline */}
                {structured.timeline && structured.timeline.length > 0 && (
                  <div className="space-y-2">
                    <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                      <Clock className="w-4 h-4" />
                      Timeline
                    </div>
                    <ScrollArea className="h-32 rounded-md border border-border p-2">
                      <ul className="space-y-1.5 text-sm">
                        {structured.timeline.map((e, i) => (
                          <li key={i} className="flex gap-2">
                            <span className="font-mono text-muted-foreground shrink-0">
                              {e.time}
                            </span>
                            <span className="text-foreground">{e.event}</span>
                          </li>
                        ))}
                      </ul>
                    </ScrollArea>
                  </div>
                )}

                {/* Evidence */}
                {structured.evidence && (
                  <div className="space-y-2">
                    <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                      <FileSearch className="w-4 h-4" />
                      Evidence
                    </div>
                    <div className="rounded-md border border-border p-3 bg-muted/20 text-sm whitespace-pre-wrap">
                      {structured.evidence}
                    </div>
                  </div>
                )}

                {/* Recommended actions */}
                {structured.recommended_actions && structured.recommended_actions.length > 0 && (
                  <div className="space-y-2">
                    <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                      <ListChecks className="w-4 h-4" />
                      Recommended Actions
                    </div>
                    <ul className="list-disc pl-5 space-y-1 text-sm text-muted-foreground">
                      {structured.recommended_actions.map((a, i) => (
                        <li key={i}>{a}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* AI Agent notes */}
                {structured.agent_notes && structured.agent_notes.length > 0 && (
                  <div className="space-y-2">
                    <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                      <MessageSquare className="w-4 h-4" />
                      AI Agent Notes
                    </div>
                    <div className="space-y-2">
                      {structured.agent_notes.map((n, i) => (
                        <div
                          key={i}
                          className="rounded-md border border-border p-2 bg-primary/5"
                        >
                          <span className="text-xs font-semibold text-primary">
                            [{n.agent}]
                          </span>
                          <p className="text-sm text-muted-foreground mt-0.5">
                            {n.note}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </section>
    </div>
  );
}
