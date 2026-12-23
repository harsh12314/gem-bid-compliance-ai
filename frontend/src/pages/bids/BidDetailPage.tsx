import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { apiClient, ApiError, type BidDetail } from "../../api/client";
import { AppShell } from "../../components/ui/AppShell";
import { Card } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/EmptyState";
import { StatusChip, type CheckStatus } from "../../components/ui/StatusChip";
import { useAuth } from "../../context/AuthContext";

function bidStatusToChip(status: BidDetail["status"]): CheckStatus {
  if (status === "compliant") return "pass";
  if (status === "non_compliant") return "fail";
  if (status === "pending_review") return "needs_review";
  return "skipped";
}

export function BidDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { token } = useAuth();

  const [bid, setBid] = useState<BidDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token || !id) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    apiClient
      .getBid(token, id)
      .then((res) => {
        if (!cancelled) {
          setBid(res);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Unable to load bid details.");
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [token, id]);

  return (
    <AppShell>
      <div className="breadcrumb">
        <Link to="/">Dashboard</Link>
        {bid ? (
          <>
            {" "}
            / <Link to={`/tenders/${bid.tender_id}`}>Tender</Link>
          </>
        ) : null}{" "}
        / Bid detail
      </div>

      {loading ? <p className="muted-text page-section">Loading bid...</p> : null}
      {!loading && error ? (
        <div className="form-error page-section" role="alert">
          {error}
        </div>
      ) : null}

      {!loading && bid ? (
        <>
          <div className="page-section">
            <Card>
              <div className="section-header">
                <div>
                  <h1 className="page-title">{bid.bidder_name}</h1>
                  <p className="muted-text" style={{ margin: 0 }}>
                    Bid status: {bid.status.replace("_", " ")}
                  </p>
                </div>
                <StatusChip status={bidStatusToChip(bid.status)} />
              </div>
            </Card>
          </div>

          <div className="page-section">
            <Card title="Documents">
              {bid.documents.length === 0 ? (
                <EmptyState message="No documents uploaded yet. Document upload lands in the next feature." />
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">File</th>
                        <th scope="col">Detected type</th>
                        <th scope="col">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {bid.documents.map((d) => (
                        <tr key={d.id}>
                          <td>{d.original_name}</td>
                          <td>{d.doc_type ?? "pending"}</td>
                          <td>{d.status}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>

          <div className="page-section">
            <Card title="Compliance checks">
              {bid.checks.length === 0 ? (
                <EmptyState message="Verification has not been run for this bid yet." />
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">Rule</th>
                        <th scope="col">Result</th>
                        <th scope="col">Reason</th>
                      </tr>
                    </thead>
                    <tbody>
                      {bid.checks.map((c) => (
                        <tr key={c.id}>
                          <td>
                            {c.rule_id} (v{c.rule_version})
                          </td>
                          <td>
                            <StatusChip status={c.resolved_result ?? c.result} />
                          </td>
                          <td>{c.reason}</td>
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
