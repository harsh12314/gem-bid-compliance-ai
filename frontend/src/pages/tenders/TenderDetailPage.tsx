import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  apiClient,
  ApiError,
  type BidSummary,
  type TenderClause,
  type TenderDetail,
} from "../../api/client";
import { AppShell } from "../../components/ui/AppShell";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/EmptyState";
import { StatusChip, type CheckStatus } from "../../components/ui/StatusChip";
import { useAuth } from "../../context/AuthContext";

function bidStatusToChip(status: BidSummary["status"]): CheckStatus {
  if (status === "compliant") return "pass";
  if (status === "non_compliant") return "fail";
  if (status === "pending_review") return "needs_review";
  return "skipped";
}

export function TenderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { token, user } = useAuth();

  const [tender, setTender] = useState<TenderDetail | null>(null);
  const [clauses, setClauses] = useState<TenderClause[]>([]);
  const [bids, setBids] = useState<BidSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [bidderName, setBidderName] = useState("");
  const [creatingBid, setCreatingBid] = useState(false);
  const [bidError, setBidError] = useState<string | null>(null);

  const canCreateBid = user?.role === "officer" || user?.role === "admin";

  const loadTender = useCallback(async () => {
    if (!token || !id) return;
    setLoading(true);
    setError(null);
    try {
      const [detail, clauseList, bidList] = await Promise.all([
        apiClient.getTender(token, id),
        apiClient.getTenderClauses(token, id),
        apiClient.listTenderBids(token, id),
      ]);
      setTender(detail);
      setClauses(clauseList);
      setBids(bidList);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to load tender details.");
    } finally {
      setLoading(false);
    }
  }, [token, id]);

  useEffect(() => {
    void loadTender();
  }, [loadTender]);

  const handleCreateBid = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !id) return;
    setBidError(null);
    if (!bidderName.trim()) {
      setBidError("Please enter a bidder name.");
      return;
    }
    setCreatingBid(true);
    try {
      await apiClient.createBid(token, id, bidderName.trim());
      setBidderName("");
      const updated = await apiClient.listTenderBids(token, id);
      setBids(updated);
    } catch (err) {
      setBidError(err instanceof ApiError ? err.message : "Could not create bid.");
    } finally {
      setCreatingBid(false);
    }
  };

  return (
    <AppShell>
      <div className="breadcrumb">
        <Link to="/">Dashboard</Link> / Tender detail
      </div>

      {loading ? <p className="muted-text page-section">Loading tender...</p> : null}
      {!loading && error ? (
        <div className="form-error page-section" role="alert">
          {error}
        </div>
      ) : null}

      {!loading && tender ? (
        <>
          <div className="page-section">
            <Card>
              <h1 className="page-title">{tender.title}</h1>
              <p className="muted-text" style={{ marginTop: 0 }}>
                Deadline: {tender.deadline} &middot; Rule version: v{tender.current_rule_version}
              </p>
              <ul className="pill-list" aria-label="Required documents">
                {tender.required_documents.map((doc) => (
                  <li key={doc} className="meta-pill">
                    {doc.replace("_", " ")}
                  </li>
                ))}
              </ul>
            </Card>
          </div>

          <div className="page-section">
            <Card title={`Rules (version ${tender.current_rule_version})`}>
              {tender.rules.length === 0 ? (
                <EmptyState message="No eligibility rules configured for this tender version." />
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">Rule ID</th>
                        <th scope="col">Type</th>
                        <th scope="col">Document</th>
                        <th scope="col">Field</th>
                        <th scope="col">Severity</th>
                        <th scope="col">Clause</th>
                      </tr>
                    </thead>
                    <tbody>
                      {tender.rules.map((r) => (
                        <tr key={r.id}>
                          <td>{r.id}</td>
                          <td>{r.type}</td>
                          <td>{r.doc_type}</td>
                          <td>{r.field}</td>
                          <td>{r.severity}</td>
                          <td>{r.clause_ref}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>

          <div className="page-section">
            <Card title="Tender clauses">
              {clauses.length === 0 ? (
                <EmptyState message="No clauses attached to this tender yet." />
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">Reference</th>
                        <th scope="col">Text</th>
                      </tr>
                    </thead>
                    <tbody>
                      {clauses.map((c) => (
                        <tr key={c.id}>
                          <td>{c.clause_ref}</td>
                          <td>{c.text}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>

          <div className="page-section">
            <Card title="Bids">
              {canCreateBid ? (
                <form className="inline-form" onSubmit={handleCreateBid} noValidate>
                  <div className="form-field">
                    <label htmlFor="bidder-name">New bid — bidder name</label>
                    <input
                      id="bidder-name"
                      type="text"
                      value={bidderName}
                      onChange={(e) => setBidderName(e.target.value)}
                      placeholder="Sample Traders Pvt Ltd"
                      required
                    />
                  </div>
                  <Button type="submit" size="sm" disabled={creatingBid}>
                    {creatingBid ? "Creating..." : "Create bid"}
                  </Button>
                </form>
              ) : null}

              {bidError ? (
                <div className="form-error" role="alert" aria-live="polite">
                  {bidError}
                </div>
              ) : null}

              {bids.length === 0 ? (
                <EmptyState message="No bids submitted for this tender yet." />
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">Bidder</th>
                        <th scope="col">Status</th>
                        <th scope="col">Created</th>
                      </tr>
                    </thead>
                    <tbody>
                      {bids.map((b) => (
                        <tr key={b.id}>
                          <td>
                            <Link to={`/bids/${b.id}`}>{b.bidder_name}</Link>
                          </td>
                          <td>
                            <StatusChip status={bidStatusToChip(b.status)} />{" "}
                            <span className="muted-text">{b.status.replace("_", " ")}</span>
                          </td>
                          <td>{b.created_at.slice(0, 10)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>
        </>
      ) : null}
    </AppShell>
  );
}
