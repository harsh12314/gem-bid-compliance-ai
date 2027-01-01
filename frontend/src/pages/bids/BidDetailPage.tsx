import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  apiClient,
  ApiError,
  type BidDetail,
  type BidDocumentSummary,
  type CheckExplanationResponse,
  type DocumentResponse,
  type ExtractionResponse,
} from "../../api/client";
import { AppShell } from "../../components/ui/AppShell";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/EmptyState";
import { StatusChip, type CheckStatus } from "../../components/ui/StatusChip";
import { useAuth } from "../../context/AuthContext";
import { DocumentExtractionViewer } from "../documents/DocumentExtractionViewer";
import { DocumentUploadPanel } from "../documents/DocumentUploadPanel";

function bidStatusToChip(status: BidDetail["status"]): CheckStatus {
  if (status === "compliant") return "pass";
  if (status === "non_compliant") return "fail";
  if (status === "pending_review") return "needs_review";
  return "skipped";
}

function docStatusLabel(status: string): string {
  return status.replace("_", " ").toUpperCase();
}

export function BidDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { token, user } = useAuth();

  const [bid, setBid] = useState<BidDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [openingDocId, setOpeningDocId] = useState<string | null>(null);
  const [extractingDocId, setExtractingDocId] = useState<string | null>(null);
  const [activeExtraction, setActiveExtraction] = useState<{
    doc: BidDocumentSummary;
    data: ExtractionResponse;
  } | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [runMessage, setRunMessage] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [activeExplanation, setActiveExplanation] = useState<CheckExplanationResponse | null>(
    null,
  );
  const [loadingCheckId, setLoadingCheckId] = useState<string | null>(null);

  const canUpload = user?.role === "officer" || user?.role === "admin";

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

  const handleDocumentUploaded = (doc: DocumentResponse) => {
    const summary: BidDocumentSummary = {
      id: doc.id,
      doc_type: doc.doc_type,
      doc_type_confidence: doc.doc_type_confidence,
      original_name: doc.original_name,
      status: doc.status,
      created_at: doc.created_at,
    };
    setBid((prev) => (prev ? { ...prev, documents: [...prev.documents, summary] } : prev));
  };

  const handleOpenDocument = async (doc: BidDocumentSummary) => {
    if (!token) return;
    setFileError(null);
    setOpeningDocId(doc.id);
    try {
      const blob = await apiClient.getDocumentBlob(token, doc.id);
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener,noreferrer");
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (err) {
      setFileError(err instanceof ApiError ? err.message : "Unable to open document file.");
    } finally {
      setOpeningDocId(null);
    }
  };

  const handleExtractDocument = async (doc: BidDocumentSummary) => {
    if (!token) return;
    setFileError(null);
    setExtractingDocId(doc.id);
    try {
      const extraction = await apiClient.extractDocument(token, doc.id);
      const updatedDoc: BidDocumentSummary = {
        ...doc,
        doc_type: extraction.doc_type,
        doc_type_confidence: extraction.doc_type_confidence,
        status: "extracted",
      };
      setBid((prev) =>
        prev
          ? {
              ...prev,
              documents: prev.documents.map((item) => (item.id === doc.id ? updatedDoc : item)),
            }
          : prev,
      );
      setActiveExtraction({ doc: updatedDoc, data: extraction });
    } catch (err) {
      setFileError(err instanceof ApiError ? err.message : "Unable to extract document fields.");
    } finally {
      setExtractingDocId(null);
    }
  };

  const handleViewExtraction = async (doc: BidDocumentSummary) => {
    if (!token) return;
    setFileError(null);
    try {
      const extraction = await apiClient.getDocumentExtraction(token, doc.id);
      setActiveExtraction({ doc, data: extraction });
    } catch (err) {
      setFileError(err instanceof ApiError ? err.message : "Unable to load extracted fields.");
    }
  };

  const handleRunVerification = async () => {
    if (!token || !bid) return;
    setRunError(null);
    setRunMessage(null);
    setVerifying(true);
    try {
      const queued = await apiClient.verifyBid(token, bid.id);
      setRunMessage(`Verification queued (run ${queued.run_id.slice(0, 8)}...).`);

      for (let attempt = 0; attempt < 30; attempt += 1) {
        const statusRes = await apiClient.getVerificationRun(token, bid.id, queued.run_id);
        if (statusRes.status === "done") {
          setRunMessage("Background verification run finished.");
          const refreshed = await apiClient.getBid(token, bid.id);
          setBid(refreshed);
          return;
        }
        if (statusRes.status === "failed") {
          setRunError("Verification run failed. Check worker logs and try again.");
          setRunMessage(null);
          return;
        }
        setRunMessage(`Verification ${statusRes.status}...`);
        await new Promise((resolve) => window.setTimeout(resolve, 2000));
      }
      setRunMessage("Verification is still running in the background. Refresh shortly.");
    } catch (err) {
      setRunError(err instanceof ApiError ? err.message : "Unable to start verification run.");
      setRunMessage(null);
    } finally {
      setVerifying(false);
    }
  };

  const handleViewEvidence = async (checkId: string) => {
    if (!token) return;
    setFileError(null);
    setLoadingCheckId(checkId);
    try {
      const explanation = await apiClient.getCheckExplanation(token, checkId);
      setActiveExplanation(explanation);
    } catch (err) {
      setFileError(err instanceof ApiError ? err.message : "Unable to load check evidence.");
    } finally {
      setLoadingCheckId(null);
    }
  };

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
                <div className="action-group" style={{ alignItems: "center" }}>
                  <StatusChip status={bidStatusToChip(bid.status)} />
                  {canUpload ? (
                    <Button
                      size="sm"
                      disabled={verifying || bid.documents.length === 0}
                      onClick={handleRunVerification}
                    >
                      {verifying ? "Verifying..." : "Run verification"}
                    </Button>
                  ) : null}
                </div>
              </div>
              {runError ? (
                <div className="form-error" role="alert" style={{ marginTop: "var(--space-3)" }}>
                  {runError}
                </div>
              ) : null}
              {runMessage ? (
                <div
                  className="form-success"
                  role="status"
                  style={{ marginTop: "var(--space-3)" }}
                >
                  {runMessage}
                </div>
              ) : null}
            </Card>
          </div>

          <div className="page-section">
            <Card title="Documents">
              {canUpload && token ? (
                <DocumentUploadPanel
                  bidId={bid.id}
                  token={token}
                  onUploaded={handleDocumentUploaded}
                />
              ) : null}

              {fileError ? (
                <div className="form-error" role="alert">
                  {fileError}
                </div>
              ) : null}

              {bid.documents.length === 0 ? (
                <EmptyState message="No documents uploaded for this bid yet." />
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">File</th>
                        <th scope="col">Type</th>
                        <th scope="col">Status</th>
                        <th scope="col">Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {bid.documents.map((d) => (
                        <tr key={d.id}>
                          <td>{d.original_name}</td>
                          <td>{d.doc_type ? d.doc_type.replace("_", " ") : "pending"}</td>
                          <td>
                            <span className="meta-pill">{docStatusLabel(d.status)}</span>
                          </td>
                          <td>
                            <div className="action-group">
                              {canUpload ? (
                                <Button
                                  variant="primary"
                                  size="sm"
                                  disabled={extractingDocId === d.id}
                                  onClick={() => handleExtractDocument(d)}
                                >
                                  {extractingDocId === d.id ? "Extracting..." : "Extract"}
                                </Button>
                              ) : null}
                              {d.status === "extracted" ? (
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  onClick={() => handleViewExtraction(d)}
                                >
                                  View fields
                                </Button>
                              ) : null}
                              <Button
                                variant="secondary"
                                size="sm"
                                disabled={openingDocId === d.id}
                                onClick={() => handleOpenDocument(d)}
                              >
                                {openingDocId === d.id ? "Opening..." : "View file"}
                              </Button>
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>

          {activeExtraction && token ? (
            <DocumentExtractionViewer
              token={token}
              documentId={activeExtraction.doc.id}
              originalName={activeExtraction.doc.original_name}
              extraction={activeExtraction.data}
              onClose={() => setActiveExtraction(null)}
            />
          ) : null}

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
                        <th scope="col">Severity</th>
                        <th scope="col">Result</th>
                        <th scope="col">Reason</th>
                        <th scope="col">Evidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {bid.checks.map((c) => {
                        const mentionsSimulated = c.reason.toLowerCase().includes("simulated");
                        return (
                          <tr key={c.id}>
                            <td>
                              {c.rule_id} (v{c.rule_version})
                            </td>
                            <td>
                              <span className="meta-pill">{c.severity}</span>
                            </td>
                            <td>
                              <StatusChip status={c.resolved_result ?? c.result} />
                            </td>
                            <td>
                              {c.reason}
                              {mentionsSimulated ? (
                                <>
                                  {" "}
                                  <span className="muted-text">(simulated registry)</span>
                                </>
                              ) : null}
                            </td>
                            <td>
                              <Button
                                variant="secondary"
                                size="sm"
                                disabled={loadingCheckId === c.id}
                                onClick={() => handleViewEvidence(c.id)}
                              >
                                {loadingCheckId === c.id ? "Loading..." : "View evidence"}
                              </Button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>

          {activeExplanation ? (
            <div className="page-section">
              <Card>
                <div className="section-header">
                  <div>
                    <h2 className="card-title">
                      Evidence: {activeExplanation.rule_id} (v{activeExplanation.rule_version})
                    </h2>
                    <p className="muted-text" style={{ margin: 0 }}>
                      {activeExplanation.reason}
                    </p>
                  </div>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setActiveExplanation(null)}
                  >
                    Close evidence
                  </Button>
                </div>

                {activeExplanation.clause_ref ? (
                  <p style={{ marginTop: 0 }}>
                    <strong>Clause {activeExplanation.clause_ref}:</strong>{" "}
                    {activeExplanation.clause_text ?? "Clause text not attached."}
                  </p>
                ) : null}

                {activeExplanation.evidence.length === 0 ? (
                  <p className="muted-text">No evidence items recorded for this check.</p>
                ) : (
                  <ul className="extraction-field-list">
                    {activeExplanation.evidence.map((item, idx) => (
                      <li key={`${item.source}-${idx}`} className="health-item">
                        <div>
                          <strong>
                            {item.source === "registry_simulated"
                              ? "Simulated registry response"
                              : item.source === "tender_clause"
                                ? `Tender clause ${item.clause_ref ?? ""}`.trim()
                                : `Document field: ${item.field ?? ""}`.trim()}
                          </strong>
                          <div className="muted-text">
                            {item.value ? `Value: ${item.value}` : ""}
                            {item.page ? ` · Page ${item.page}` : ""}
                            {item.confidence !== undefined && item.confidence !== null
                              ? ` · Confidence ${Math.round(item.confidence * 100)}%`
                              : ""}
                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          ) : null}
        </>
      ) : null}
    </AppShell>
  );
}
