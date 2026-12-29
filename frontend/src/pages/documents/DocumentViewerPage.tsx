import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  apiClient,
  ApiError,
  type DocumentSummary,
  type ExtractionResponse,
} from "../../api/client";
import { AppShell } from "../../components/ui/AppShell";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/EmptyState";
import { StatusChip } from "../../components/ui/StatusChip";
import { useAuth } from "../../context/AuthContext";

const CONF_THRESHOLD = 0.8;

function formatFieldLabel(name: string): string {
  return name.replace(/_/g, " ");
}

function isPdfName(name: string): boolean {
  return name.toLowerCase().endsWith(".pdf");
}

export function DocumentViewerPage() {
  const { id } = useParams<{ id: string }>();
  const { token, user } = useAuth();

  const [doc, setDoc] = useState<DocumentSummary | null>(null);
  const [extraction, setExtraction] = useState<ExtractionResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [naturalSize, setNaturalSize] = useState<{ w: number; h: number } | null>(null);
  const [activeField, setActiveField] = useState<string | null>(null);

  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState<string | null>(null);

  const canExtract = user?.role === "officer" || user?.role === "admin";

  useEffect(() => {
    if (!token || !id) return;
    let cancelled = false;
    let objectUrl: string | null = null;

    setLoading(true);
    setError(null);
    setExtraction(null);
    setPreviewUrl(null);
    setNaturalSize(null);

    async function load() {
      if (!token || !id) return;
      try {
        const meta = await apiClient.getDocument(token, id);
        if (cancelled) return;
        setDoc(meta);

        // Fetch extraction if present (404 simply means extraction hasn't run yet).
        try {
          const ext = await apiClient.getDocumentExtraction(token, id);
          if (!cancelled) {
            setExtraction(ext);
          }
        } catch (err) {
          if (!(err instanceof ApiError && err.status === 404) && !cancelled) {
            setExtractError(err instanceof ApiError ? err.message : "Unable to load extraction.");
          }
        }

        // Load authenticated image preview (skip inline SVG bbox overlay for PDFs).
        if (!isPdfName(meta.original_name)) {
          try {
            const blob = await apiClient.fetchDocumentFile(token, id);
            if (!cancelled) {
              objectUrl = URL.createObjectURL(blob);
              setPreviewUrl(objectUrl);
            }
          } catch {
            // Preview failure should not block reading extracted fields.
          }
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Unable to load document.");
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      cancelled = true;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [token, id]);

  async function handleRunExtraction() {
    if (!token || !id) return;
    setExtracting(true);
    setExtractError(null);
    try {
      const ext = await apiClient.extractDocument(token, id);
      setExtraction(ext);
      setDoc((prev) =>
        prev
          ? {
              ...prev,
              doc_type: ext.doc_type,
              doc_type_confidence: ext.doc_type_confidence,
              status: "extracted",
            }
          : prev,
      );
    } catch (err) {
      setExtractError(err instanceof ApiError ? err.message : "Extraction failed.");
    } finally {
      setExtracting(false);
    }
  }

  const fieldEntries = extraction ? Object.entries(extraction.fields) : [];

  return (
    <AppShell>
      <div className="breadcrumb">
        <Link to="/">Dashboard</Link>
        {doc ? (
          <>
            {" "}
            / <Link to={`/bids/${doc.bid_id}`}>Bid</Link>
          </>
        ) : null}{" "}
        / Document fields
      </div>

      {loading ? <p className="muted-text page-section">Loading document...</p> : null}
      {!loading && error ? (
        <div className="form-error page-section" role="alert">
          {error}
        </div>
      ) : null}

      {!loading && doc ? (
        <>
          <div className="page-section">
            <Card>
              <div className="section-header">
                <div>
                  <h1 className="page-title">{doc.original_name}</h1>
                  <p className="muted-text" style={{ margin: 0 }}>
                    Type: {doc.doc_type ? doc.doc_type.replace("_", " ") : "undetected"}
                    {doc.doc_type_confidence !== null
                      ? ` (${Math.round(doc.doc_type_confidence * 100)}% confidence)`
                      : ""}{" "}
                    &middot; Status: {doc.status}
                  </p>
                </div>
                {canExtract ? (
                  <Button disabled={extracting} onClick={handleRunExtraction}>
                    {extracting
                      ? "Running OCR..."
                      : extraction
                        ? "Re-run extraction"
                        : "Run extraction"}
                  </Button>
                ) : null}
              </div>

              {extractError ? (
                <div className="form-error" role="alert" aria-live="polite">
                  {extractError}
                </div>
              ) : null}
            </Card>
          </div>

          <div className="page-section viewer-grid">
            <Card title="Document preview">
              {previewUrl ? (
                <div className="viewer-image-stage">
                  <img
                    src={previewUrl}
                    alt={`Uploaded document ${doc.original_name}`}
                    onLoad={(e) => {
                      const img = e.currentTarget;
                      setNaturalSize({ w: img.naturalWidth, h: img.naturalHeight });
                    }}
                  />
                  {naturalSize && fieldEntries.length > 0 ? (
                    <svg
                      className="viewer-bbox-layer"
                      viewBox={`0 0 ${naturalSize.w} ${naturalSize.h}`}
                      preserveAspectRatio="none"
                      aria-hidden="true"
                    >
                      {fieldEntries.map(([name, field]) => {
                        if (!field.bbox) return null;
                        const [x0, y0, x1, y1] = field.bbox;
                        const width = Math.max(0, x1 - x0);
                        const height = Math.max(0, y1 - y0);
                        const isActive = activeField === name;
                        return (
                          <rect
                            key={name}
                            x={x0}
                            y={y0}
                            width={width}
                            height={height}
                            className={`viewer-bbox-rect${isActive ? " viewer-bbox-rect--active" : ""}`}
                          />
                        );
                      })}
                    </svg>
                  ) : null}
                </div>
              ) : (
                <EmptyState
                  message={
                    isPdfName(doc.original_name)
                      ? "Inline bounding-box preview is shown for PNG/JPG images. Download the PDF from the bid page to inspect it."
                      : "Document preview is unavailable."
                  }
                />
              )}
            </Card>

            <Card title="Extracted fields">
              {extracting ? (
                <div className="extract-progress" role="status" aria-live="polite">
                  <span className="extract-spinner" aria-hidden="true" />
                  <div>
                    <div style={{ fontWeight: 600 }}>Running OCR extraction...</div>
                    <div className="muted-text">
                      Reading text and fields on CPU (usually takes about 10 seconds). Results
                      will appear here automatically.
                    </div>
                  </div>
                </div>
              ) : !extraction ? (
                <EmptyState
                  message={
                    canExtract
                      ? "No extraction results yet. Click Run extraction to classify and read this document."
                      : "No extraction results are available for this document yet."
                  }
                />
              ) : fieldEntries.length === 0 ? (
                <EmptyState message="OCR finished, but no fields could be extracted from this document." />
              ) : (
                <>
                  <p className="muted-text" style={{ marginTop: 0 }}>
                    Method: {extraction.method} ({extraction.model_version})
                  </p>
                  <ul className="field-list">
                    {fieldEntries.map(([name, field]) => {
                      const pct = Math.round(field.confidence * 100);
                      const isLow = field.confidence < CONF_THRESHOLD;
                      const isActive = activeField === name;
                      return (
                        <li key={name}>
                          <button
                            type="button"
                            className={`field-card${isActive ? " field-card--active" : ""}`}
                            onClick={() => setActiveField(isActive ? null : name)}
                          >
                            <div className="field-card-top">
                              <span className="field-name">{formatFieldLabel(name)}</span>
                              {isLow ? (
                                <StatusChip status="needs_review" />
                              ) : (
                                <StatusChip status="pass" />
                              )}
                            </div>
                            <div className="field-value">
                              {field.value ?? "Not detected"}
                            </div>
                            <div className="confidence-track" aria-hidden="true">
                              <div
                                className={`confidence-fill${isLow ? " confidence-fill--low" : ""}`}
                                style={{ width: `${pct}%` }}
                              />
                            </div>
                            <div className="field-meta">
                              <span>
                                Confidence: {pct}%{isLow ? " (Low confidence)" : ""}
                              </span>
                              <span>Page {field.page}</span>
                            </div>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </>
              )}
            </Card>
          </div>
        </>
      ) : null}
    </AppShell>
  );
}
