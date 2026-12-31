import { Fragment, useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  apiClient,
  ApiError,
  type BidDetail,
  type BidDocumentSummary,
  type CheckExplanationResponse,
  type CheckResultResponse,
  type DocType,
} from "../../api/client";
import { AppShell } from "../../components/ui/AppShell";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { Dropzone } from "../../components/ui/Dropzone";
import { EmptyState } from "../../components/ui/EmptyState";
import { StatusChip, type CheckStatus } from "../../components/ui/StatusChip";
import { useAuth } from "../../context/AuthContext";

const DOC_TYPE_OPTIONS: { value: DocType | ""; label: string }[] = [
  { value: "", label: "Auto-detect later" },
  { value: "pan_card", label: "PAN card" },
  { value: "gst_certificate", label: "GST certificate" },
  { value: "msme_udyam", label: "MSME / Udyam" },
  { value: "other", label: "Other" },
];

const POLL_INTERVAL_MS = 1500;
const MAX_POLL_ATTEMPTS = 40;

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
  const mountedRef = useRef(true);

  const [bid, setBid] = useState<BidDetail | null>(null);
  const [checks, setChecks] = useState<CheckResultResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docType, setDocType] = useState<DocType | "">("");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadMessage, setUploadMessage] = useState<string | null>(null);
  const [openingDocId, setOpeningDocId] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);

  const [verifying, setVerifying] = useState(false);
  const [verifyMessage, setVerifyMessage] = useState<string | null>(null);
  const [verifyError, setVerifyError] = useState<string | null>(null);

  const [openCheckId, setOpenCheckId] = useState<string | null>(null);
  const [explanations, setExplanations] = useState<Record<string, CheckExplanationResponse>>({});
  const [loadingExplanationId, setLoadingExplanationId] = useState<string | null>(null);
  const [explanationError, setExplanationError] = useState<string | null>(null);

  const canAct = user?.role === "officer" || user?.role === "admin";

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!token || !id) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    apiClient
      .getBid(token, id)
      .then(async (res) => {
        if (cancelled) return;
        setBid(res);
        try {
          const checkList = await apiClient.listBidChecks(token, id);
          if (!cancelled) {
            setChecks(Array.isArray(checkList) ? checkList : []);
          }
        } catch {
          // Fall back to empty checks list if endpoint returns no checks yet.
          if (!cancelled) {
            setChecks([]);
          }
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

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !id) return;
    if (!selectedFile) {
      setUploadError("Please select a PDF, PNG, or JPG file to upload.");
      return;
    }

    setUploading(true);
    setUploadError(null);
    setUploadMessage(null);
    try {
      const created = await apiClient.uploadDocument(token, id, selectedFile, docType);
      const summary: BidDocumentSummary = {
        id: created.id,
        doc_type: created.doc_type,
        doc_type_confidence: created.doc_type_confidence,
        original_name: created.original_name,
        status: created.status,
        created_at: created.created_at,
      };
      setBid((prev) => (prev ? { ...prev, documents: [...prev.documents, summary] } : prev));
      setSelectedFile(null);
      setDocType("");
      setUploadMessage(`Uploaded ${created.original_name}.`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setUploadError("Duplicate file: this document has already been uploaded for this bid.");
      } else {
        setUploadError(err instanceof ApiError ? err.message : "Unable to upload document.");
      }
    } finally {
      setUploading(false);
    }
  }

  async function handleViewFile(doc: BidDocumentSummary) {
    if (!token) return;
    setOpeningDocId(doc.id);
    setFileError(null);
    try {
      const blob = await apiClient.fetchDocumentFile(token, doc.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = doc.original_name;
      link.rel = "noopener noreferrer";
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      setFileError(err instanceof ApiError ? err.message : "Unable to download document.");
    } finally {
      setOpeningDocId(null);
    }
  }

  async function handleRunVerification() {
    if (!token || !id) return;
    setVerifying(true);
    setVerifyError(null);
    setVerifyMessage("Queueing verification run...");

    try {
      const { run_id } = await apiClient.verifyBid(token, id);
      if (!mountedRef.current) return;
      setVerifyMessage("Verification run queued. Processing documents and rules...");

      let finished = false;
      for (let attempt = 0; attempt < MAX_POLL_ATTEMPTS; attempt += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, POLL_INTERVAL_MS));
        if (!mountedRef.current) return;
        const run = await apiClient.getVerificationRun(token, id, run_id);
        if (run.status === "done") {
          finished = true;
          break;
        }
        if (run.status === "failed") {
          throw new Error("Verification run failed. Check worker logs and try again.");
        }
        setVerifyMessage(`Verification status: ${run.status}...`);
      }

      if (!finished) {
        setVerifyMessage(
          "Verification is still running in the background. Refresh shortly for results.",
        );
        return;
      }

      const [updatedBid, updatedChecks] = await Promise.all([
        apiClient.getBid(token, id),
        apiClient.listBidChecks(token, id, run_id),
      ]);
      if (!mountedRef.current) return;
      setBid(updatedBid);
      setChecks(updatedChecks);
      setExplanations({});
      setOpenCheckId(null);
      setVerifyMessage("Verification completed.");
    } catch (err) {
      if (!mountedRef.current) return;
      setVerifyMessage(null);
      setVerifyError(
        err instanceof ApiError || err instanceof Error
          ? err.message
          : "Unable to run verification.",
      );
    } finally {
      if (mountedRef.current) {
        setVerifying(false);
      }
    }
  }

  async function handleToggleExplanation(checkId: string) {
    if (openCheckId === checkId) {
      setOpenCheckId(null);
      return;
    }
    setOpenCheckId(checkId);
    setExplanationError(null);
    if (!token || explanations[checkId]) return;

    setLoadingExplanationId(checkId);
    try {
      const detail = await apiClient.getCheckExplanation(token, checkId);
      setExplanations((prev) => ({ ...prev, [checkId]: detail }));
    } catch (err) {
      setExplanationError(err instanceof ApiError ? err.message : "Unable to load evidence.");
    } finally {
      setLoadingExplanationId(null);
    }
  }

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
                    Verdict: {bid.status.replace("_", " ")}
                  </p>
                </div>
                <div className="doc-actions">
                  <StatusChip status={bidStatusToChip(bid.status)} />
                  {canAct ? (
                    <Button disabled={verifying} onClick={handleRunVerification}>
                      {verifying ? "Verifying..." : "Run verification"}
                    </Button>
                  ) : null}
                </div>
              </div>
              {verifyError ? (
                <div className="form-error" role="alert" aria-live="assertive">
                  {verifyError}
                </div>
              ) : null}
              {verifyMessage ? (
                <div className="form-success" role="status" aria-live="polite">
                  {verifyMessage}
                </div>
              ) : null}
            </Card>
          </div>

          <div className="page-section">
            <Card title="Documents">
              {canAct ? (
                <form className="upload-panel" onSubmit={handleUpload} noValidate>
                  {uploadError ? (
                    <div className="form-error" role="alert" aria-live="assertive">
                      {uploadError}
                    </div>
                  ) : null}
                  {uploadMessage ? (
                    <div className="form-success" role="status" aria-live="polite">
                      {uploadMessage}
                    </div>
                  ) : null}
                  <Dropzone
                    selectedFile={selectedFile}
                    disabled={uploading}
                    onFileSelect={(file) => {
                      setSelectedFile(file);
                      setUploadError(null);
                      setUploadMessage(null);
                    }}
                  />
                  <div className="upload-controls">
                    <div className="form-field">
                      <label htmlFor="doc-type-select">Document type (optional)</label>
                      <select
                        id="doc-type-select"
                        value={docType}
                        disabled={uploading}
                        onChange={(e) => setDocType(e.target.value as DocType | "")}
                      >
                        {DOC_TYPE_OPTIONS.map((opt) => (
                          <option key={opt.label} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <Button type="submit" disabled={uploading || !selectedFile}>
                      {uploading ? "Uploading..." : "Upload document"}
                    </Button>
                  </div>
                </form>
              ) : null}

              {fileError ? (
                <div className="form-error" role="alert">
                  {fileError}
                </div>
              ) : null}

              {bid.documents.length === 0 ? (
                <EmptyState
                  message={
                    canAct
                      ? "No documents uploaded yet. Upload a PDF, PNG, or JPG above."
                      : "No documents uploaded for this bid yet."
                  }
                />
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">File</th>
                        <th scope="col">Type</th>
                        <th scope="col">Status</th>
                        <th scope="col">Actions</th>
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
                            <div className="doc-actions">
                              <Link className="btn btn-secondary btn-sm" to={`/documents/${d.id}`}>
                                View fields
                              </Link>
                              <Button
                                variant="secondary"
                                size="sm"
                                disabled={openingDocId === d.id}
                                onClick={() => handleViewFile(d)}
                              >
                                {openingDocId === d.id ? "Loading..." : "Download"}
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

          <div className="page-section">
            <Card title="Compliance checks">
              {verifying ? (
                <div className="extract-progress" role="status" aria-live="polite">
                  <span className="extract-spinner" aria-hidden="true" />
                  <div>
                    <div style={{ fontWeight: 600 }}>Evaluating compliance rules...</div>
                    <div className="muted-text">
                      Extracting any unextracted documents and running deterministic rule checks.
                    </div>
                  </div>
                </div>
              ) : checks.length === 0 ? (
                <EmptyState message="Verification has not been run for this bid yet." />
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th scope="col">Rule</th>
                        <th scope="col">Result</th>
                        <th scope="col">Reason</th>
                        <th scope="col">Evidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {checks.map((c) => {
                        const usesSimulated = c.evidence.some(
                          (item) => item.source === "registry_simulated",
                        );
                        const isOpen = openCheckId === c.check_id;
                        const detail = explanations[c.check_id];
                        return (
                          <Fragment key={c.check_id}>
                            <tr>
                              <td>
                                <div style={{ fontWeight: 600 }}>{c.rule_id}</div>
                                <div className="muted-text">
                                  v{c.rule_version} &middot; {c.severity}
                                </div>
                              </td>
                              <td>
                                <StatusChip status={c.resolved_result ?? c.result} />
                              </td>
                              <td>
                                <span>{c.reason}</span>
                                {usesSimulated ? (
                                  <span className="simulated-badge">Simulated registry</span>
                                ) : null}
                              </td>
                              <td>
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  onClick={() => handleToggleExplanation(c.check_id)}
                                >
                                  {isOpen ? "Hide" : "View"}
                                </Button>
                              </td>
                            </tr>
                            {isOpen ? (
                              <tr key={`${c.check_id}-detail`}>
                                <td colSpan={4}>
                                  <div className="evidence-panel">
                                    {loadingExplanationId === c.check_id ? (
                                      <p className="muted-text" style={{ margin: 0 }}>
                                        Loading evidence trail...
                                      </p>
                                    ) : null}
                                    {explanationError ? (
                                      <div className="form-error" role="alert">
                                        {explanationError}
                                      </div>
                                    ) : null}
                                    {detail ? (
                                      <>
                                        {detail.clause_ref ? (
                                          <p style={{ margin: "0 0 var(--space-2)" }}>
                                            <strong>Clause {detail.clause_ref}:</strong>{" "}
                                            {detail.clause_text ?? "Clause text not recorded."}
                                          </p>
                                        ) : null}
                                        {detail.simulated_registry_used ? (
                                          <p className="muted-text" style={{ margin: "0 0 var(--space-2)" }}>
                                            Includes simulated registry response (not official
                                            government verification).
                                          </p>
                                        ) : null}
                                        <strong>Evidence trail</strong>
                                        <ul className="evidence-list">
                                          {detail.evidence.map((item, idx) => (
                                            <li key={idx}>
                                              {item.source === "document" ? (
                                                <>
                                                  Document field <strong>{item.field}</strong> (page{" "}
                                                  {item.page ?? 1})
                                                  {item.value ? `: ${item.value}` : ""}
                                                  {item.confidence !== undefined
                                                    ? ` — ${Math.round(item.confidence * 100)}% confidence`
                                                    : ""}{" "}
                                                  {item.document_id ? (
                                                    <Link to={`/documents/${item.document_id}`}>
                                                      View document
                                                    </Link>
                                                  ) : null}
                                                </>
                                              ) : item.source === "registry_simulated" ? (
                                                <>
                                                  Simulated registry ({item.field ?? "lookup"}):{" "}
                                                  <strong>{item.value ?? "checked"}</strong>
                                                </>
                                              ) : (
                                                <>
                                                  Tender clause{" "}
                                                  <strong>{item.clause_ref ?? "—"}</strong>
                                                </>
                                              )}
                                            </li>
                                          ))}
                                        </ul>
                                      </>
                                    ) : null}
                                  </div>
                                </td>
                              </tr>
                            ) : null}
                          </Fragment>
                        );
                      })}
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
