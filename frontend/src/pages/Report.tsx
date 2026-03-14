import { useEffect, useState } from "react";
import { FileText } from "lucide-react";
import { fetchReportRaw, fetchStructuredReport, type StructuredReport } from "@/lib/api";

export default function Report() {
  const [markdown, setMarkdown] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [structured, setStructured] = useState<StructuredReport | null>(null);

  useEffect(() => {
    let mounted = true;
    Promise.all([
      fetchReportRaw().catch((e) => {
        setError(e instanceof Error ? e.message : String(e));
        return "";
      }),
      fetchStructuredReport().catch(() => null),
    ]).then(([raw, s]) => {
      if (!mounted) return;
      setMarkdown(raw || "");
      if (s) setStructured(s);
    });
    return () => {
      mounted = false;
    };
  }, []);

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <FileText className="w-6 h-6 text-primary" />
            <h1 className="text-2xl font-bold text-foreground">Incident Report</h1>
          </div>
        </div>
      </div>

      {structured && (
        <div className="bg-card border border-border rounded-lg p-6 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs text-muted-foreground">Incident ID</div>
              <div className="text-sm font-mono">{structured.incident_id || "N/A"}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Risk Score</div>
              <div className="text-lg font-bold">{structured.risk_score || "-"}</div>
            </div>
            <div>
              <div className="text-xs text-muted-foreground">Severity</div>
              <div className="text-sm">{structured.severity || "-"}</div>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-3 rounded-lg bg-muted/30">
              <div className="text-xs text-muted-foreground">Attack Type</div>
              <div className="text-sm">{structured.attack_type || "-"}</div>
            </div>
            <div className="p-3 rounded-lg bg-muted/30">
              <div className="text-xs text-muted-foreground">Source IP</div>
              <div className="text-sm font-mono">{structured.source_ip || "-"}</div>
            </div>
            <div className="p-3 rounded-lg bg-muted/30">
              <div className="text-xs text-muted-foreground">Service</div>
              <div className="text-sm">{structured.targeted_service || "-"}</div>
            </div>
            <div className="p-3 rounded-lg bg-muted/30">
              <div className="text-xs text-muted-foreground">Created</div>
              <div className="text-sm">{structured.timestamps?.created || "-"}</div>
            </div>
          </div>
          {structured.recommended_actions?.length ? (
            <div>
              <div className="text-xs text-muted-foreground mb-2">Recommended Actions</div>
              <ul className="list-disc pl-5 space-y-1 text-sm">
                {structured.recommended_actions.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {structured.agent_notes?.length ? (
            <div>
              <div className="text-xs text-muted-foreground mb-2">Agent Notes</div>
              <div className="space-y-2">
                {structured.agent_notes.map((n, i) => (
                  <div key={i} className="p-2 rounded bg-muted/30 border border-border">
                    <div className="text-xs text-primary font-semibold">[{n.agent}]</div>
                    <div className="text-sm text-muted-foreground">{n.note}</div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* Report content */}
      <div className="bg-card border border-border rounded-lg p-6">
        {error ? (
          <div className="text-sm text-red-500">{error}</div>
        ) : markdown ? (
          <pre className="whitespace-pre-wrap text-sm leading-6 text-foreground">{markdown}</pre>
        ) : (
          <div className="text-sm text-muted-foreground">Loading report...</div>
        )}
      </div>
    </div>
  );
}
