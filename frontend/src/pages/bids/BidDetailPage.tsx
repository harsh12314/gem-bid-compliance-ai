import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  apiClient,
  ApiError,
  type BidDetail,
  type BidDocumentSummary,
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

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docType, setDocType] = useState<DocType | "">("");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadMessage, setUploadMessage] = useState<string | null>(null);
  const [openingDocId, setOpeningDocId] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);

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
              {canUpload ? (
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
                    canUpload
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
