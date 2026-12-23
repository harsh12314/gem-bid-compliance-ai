import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  apiClient,
  ApiError,
  type BidSummary,
  type HealthResponse,
  type TenderSummary,
} from "../api/client";
import { AppShell } from "../components/ui/AppShell";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { StatStrip } from "../components/ui/StatStrip";
import { StatusChip } from "../components/ui/StatusChip";
import { useAuth } from "../context/AuthContext";

export function DashboardPage() {
  const { token, user } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loadingHealth, setLoadingHealth] = useState(true);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [tenders, setTenders] = useState<TenderSummary[]>([]);
  const [bids, setBids] = useState<BidSummary[]>([]);
  const [loadingData, setLoadingData] = useState(true);
  const [dataError, setDataError] = useState<string | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [title, setTitle] = useState("");
  const [deadline, setDeadline] = useState("2027-06-30");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!token) return;
    setLoadingData(true);
    setDataError(null);
    try {
      const tenderList = await apiClient.listTenders(token);
      setTenders(tenderList);
      const bidGroups = await Promise.all(
        tenderList.map((t) => apiClient.listTenderBids(token, t.id)),
      );
      setBids(bidGroups.flat());
    } catch (err) {
      setDataError(err instanceof ApiError ? err.message : "Unable to load tenders.");
    } finally {
      setLoadingData(false);
    }
  }, [token]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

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

  const handleCreateTender = async (e: FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setCreateError(null);
    if (!title.trim() || !deadline) {
      setCreateError("Please enter a tender title and deadline.");
      return;
    }
    setCreating(true);
    try {
      await apiClient.createTender(token, {
        title: title.trim(),
        deadline,
        required_documents: ["pan_card", "gst_certificate", "msme_udyam"],
        rules: [
          {
            id: "R-PAN-REQ",
            type: "presence",
            doc_type: "pan_card",
            field: "pan",
            params: {},
            severity: "mandatory",
            clause_ref: "ITB 4.1(a)",
          },
        ],
      });
      setTitle("");
      setShowCreate(false);
      await loadData();
    } catch (err) {
      setCreateError(err instanceof ApiError ? err.message : "Could not create tender.");
    } finally {
      setCreating(false);
    }
  };

  const compliantCount = bids.filter((b) => b.status === "compliant").length;
  const nonCompliantCount = bids.filter((b) => b.status === "non_compliant").length;
  const reviewCount = bids.filter((b) => b.status === "pending_review").length;

  return (
    <AppShell>
      <StatStrip
        items={[
          { label: "Bids", value: bids.length },
          { label: "Compliant", value: compliantCount },
          { label: "Non-compliant", value: nonCompliantCount },
          { label: "Needs review", value: reviewCount },
        ]}
      />

      <div className="page-section">
        <Card>
          <div className="section-header">
            <h2 className="card-title">Tenders</h2>
            {user?.role === "admin" ? (
              <Button size="sm" onClick={() => setShowCreate((prev) => !prev)}>
                {showCreate ? "Cancel" : "New tender"}
              </Button>
            ) : null}
          </div>

          {showCreate ? (
            <form className="inline-form" onSubmit={handleCreateTender} noValidate>
              <div className="form-field">
                <label htmlFor="tender-title">Tender title</label>
                <input
                  id="tender-title"
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Sample GeM Procurement"
                  required
                />
              </div>
              <div className="form-field" style={{ maxWidth: 200 }}>
                <label htmlFor="tender-deadline">Bid deadline</label>
                <input
                  id="tender-deadline"
                  type="date"
                  value={deadline}
                  onChange={(e) => setDeadline(e.target.value)}
                  required
                />
              </div>
              <Button type="submit" size="sm" disabled={creating}>
                {creating ? "Creating..." : "Create tender"}
              </Button>
            </form>
          ) : null}

          {createError ? (
            <div className="form-error" role="alert" aria-live="polite">
              {createError}
            </div>
          ) : null}

          {loadingData ? <p className="muted-text">Loading tenders...</p> : null}
          {!loadingData && dataError ? (
            <div className="form-error" role="alert">
              {dataError}
            </div>
          ) : null}
          {!loadingData && !dataError && tenders.length === 0 ? (
            <EmptyState message="No tenders yet. An admin can create the first tender." />
          ) : null}
          {!loadingData && !dataError && tenders.length > 0 ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Title</th>
                    <th scope="col">Deadline</th>
                    <th scope="col">Rule version</th>
                    <th scope="col">Required documents</th>
                  </tr>
                </thead>
                <tbody>
                  {tenders.map((t) => (
                    <tr key={t.id}>
                      <td>
                        <Link to={`/tenders/${t.id}`}>{t.title}</Link>
                      </td>
                      <td>{t.deadline}</td>
                      <td>v{t.current_rule_version}</td>
                      <td>{t.required_documents.join(", ") || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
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
