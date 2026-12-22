import { useEffect, useState } from "react";
import { apiClient, type HealthResponse } from "../api/client";
import { AppShell } from "../components/ui/AppShell";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { StatStrip } from "../components/ui/StatStrip";
import { StatusChip } from "../components/ui/StatusChip";

export function DashboardPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loadingHealth, setLoadingHealth] = useState(true);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    apiClient
      .getHealth()
      .then((res) => {
        if (!cancelled) {
          setHealth(res);
          setHealthError(null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setHealthError("Unable to reach the backend health endpoint.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoadingHealth(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <AppShell>
      <StatStrip
        items={[
          { label: "Bids", value: 0 },
          { label: "Compliant", value: 0 },
          { label: "Non-compliant", value: 0 },
          { label: "Needs review", value: 0 },
        ]}
      />

      <div className="page-section">
        <Card title="Recent bids">
          <EmptyState message="No bids yet. Tender and bid management lands in the next milestone." />
        </Card>
      </div>

      <div className="page-section">
        <Card title="System status">
          {loadingHealth ? <p className="muted-text">Checking backend services...</p> : null}
          {!loadingHealth && healthError ? (
            <div className="form-error" role="alert">
              {healthError}
            </div>
          ) : null}
          {!loadingHealth && health ? (
            <div className="health-grid">
              <div className="health-item">
                <span>API</span>
                <StatusChip status={health.status === "ok" ? "pass" : "needs_review"} />
              </div>
              <div className="health-item">
                <span>PostgreSQL</span>
                <StatusChip status={health.db === "ok" ? "pass" : "fail"} />
              </div>
              <div className="health-item">
                <span>Redis</span>
                <StatusChip status={health.redis === "ok" ? "pass" : "fail"} />
              </div>
            </div>
          ) : null}
        </Card>
      </div>
    </AppShell>
  );
}
