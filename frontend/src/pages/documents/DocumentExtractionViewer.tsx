import { useEffect, useState } from "react";
import { apiClient, ApiError, type ExtractionResponse } from "../../api/client";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";

const DEFAULT_CONF_THRESHOLD = 0.8;

interface DocumentExtractionViewerProps {
  token: string;
  documentId: string;
  originalName: string;
  extraction: ExtractionResponse;
  onClose: () => void;
  confidenceThreshold?: number;
}

function formatFieldLabel(key: string): string {
  return key.replace(/_/g, " ").replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function DocumentExtractionViewer({
  token,
  documentId,
  originalName,
  extraction,
  onClose,
  confidenceThreshold = DEFAULT_CONF_THRESHOLD,
}: DocumentExtractionViewerProps) {
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewType, setPreviewType] = useState<string>("");
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [naturalSize, setNaturalSize] = useState<{ w: number; h: number } | null>(null);
  const [selectedField, setSelectedField] = useState<string | null>(() => {
    const keys = Object.keys(extraction.fields);
    return keys.length > 0 ? keys[0] : null;
  });

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    setPreviewError(null);
    setNaturalSize(null);

    apiClient
      .getDocumentBlob(token, documentId)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setPreviewUrl(objectUrl);
        setPreviewType(blob.type);
      })
      .catch((err) => {
        if (!active) return;
        setPreviewError(
          err instanceof ApiError ? err.message : "Unable to load document preview.",
        );
      });

    return () => {
      active = false;
      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [token, documentId]);

  const fieldEntries = Object.entries(extraction.fields);
  const activeField = selectedField ? extraction.fields[selectedField] : null;
  const activeBox = activeField?.bbox ?? null;

  return (
    <Card className="page-section">
      <div className="section-header">
        <div>
          <h2 className="card-title">Extracted fields: {originalName}</h2>
          <p className="muted-text" style={{ margin: 0 }}>
            Detected type: <strong>{extraction.doc_type.replace("_", " ")}</strong> (
            {Math.round(extraction.doc_type_confidence * 100)}% confidence) · Method:{" "}
            {extraction.method}
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={onClose}>
          Close viewer
        </Button>
      </div>

      <div className="extraction-viewer">
        <div className="extraction-preview" aria-label={`Preview of ${originalName}`}>
          {previewError ? (
            <div className="form-error" role="alert">
              {previewError}
            </div>
          ) : null}
          {!previewUrl && !previewError ? (
            <p className="muted-text">Loading document preview...</p>
          ) : null}
          {previewUrl && previewType === "application/pdf" ? (
            <iframe title={`PDF preview of ${originalName}`} src={previewUrl} className="extraction-pdf" />
          ) : null}
          {previewUrl && previewType !== "application/pdf" ? (
            <div className="extraction-image-wrap">
              <img
                src={previewUrl}
                alt={`Uploaded scan ${originalName}`}
                className="extraction-image"
                onLoad={(e) => {
                  const img = e.currentTarget;
                  if (img.naturalWidth > 0 && img.naturalHeight > 0) {
                    setNaturalSize({ w: img.naturalWidth, h: img.naturalHeight });
                  }
                }}
              />
              {activeBox && naturalSize ? (
                <div
                  className="extraction-bbox"
                  aria-hidden="true"
                  style={{
                    left: `${(activeBox[0] / naturalSize.w) * 100}%`,
                    top: `${(activeBox[1] / naturalSize.h) * 100}%`,
                    width: `${((activeBox[2] - activeBox[0]) / naturalSize.w) * 100}%`,
                    height: `${((activeBox[3] - activeBox[1]) / naturalSize.h) * 100}%`,
                  }}
                />
              ) : null}
            </div>
          ) : null}
        </div>

        <div className="extraction-fields">
          {fieldEntries.length === 0 ? (
            <p className="muted-text">No fields were extracted from this document.</p>
          ) : (
            <ul className="extraction-field-list">
              {fieldEntries.map(([key, field]) => {
                const pct = Math.round(field.confidence * 100);
                const isLow = field.confidence < confidenceThreshold;
                const isSelected = selectedField === key;
                return (
                  <li key={key}>
                    <button
                      type="button"
                      className={`extraction-field-item ${isSelected ? "extraction-field-item--selected" : ""}`.trim()}
                      onClick={() => setSelectedField(key)}
                    >
                      <div className="extraction-field-top">
                        <span className="extraction-field-name">{formatFieldLabel(key)}</span>
                        <span className="muted-text">Page {field.page}</span>
                      </div>
                      <div className="extraction-field-value">
                        {field.value ?? <span className="muted-text">Not found</span>}
                      </div>
                      <div className="confidence-row">
                        <div
                          className="confidence-track"
                          role="progressbar"
                          aria-valuenow={pct}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-label={`${formatFieldLabel(key)} confidence`}
                        >
                          <div
                            className={`confidence-fill ${isLow ? "confidence-fill--low" : ""}`.trim()}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="muted-text">{pct}%</span>
                        {isLow ? (
                          <span className="status-chip status-chip--needs_review">
                            Low confidence
                          </span>
                        ) : null}
                        {field.format_valid === false ? (
                          <span className="status-chip status-chip--fail">Invalid format</span>
                        ) : null}
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </Card>
  );
}
