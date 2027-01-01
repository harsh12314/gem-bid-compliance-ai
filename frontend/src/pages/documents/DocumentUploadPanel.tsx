import { useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import { apiClient, ApiError, type DocType, type DocumentResponse } from "../../api/client";
import { Button } from "../../components/ui/Button";

interface DocumentUploadPanelProps {
  bidId: string;
  token: string;
  onUploaded: (doc: DocumentResponse) => void;
}

const ACCEPTED_EXTENSIONS = ".pdf,.png,.jpg,.jpeg";
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

export function DocumentUploadPanel({ bidId, token, onUploaded }: DocumentUploadPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docType, setDocType] = useState<"" | DocType>("");
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const pickFile = (file: File | null) => {
    setError(null);
    setSuccess(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setError("File exceeds the 10 MB size limit.");
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    pickFile(event.target.files?.[0] ?? null);
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(true);
  };

  const handleDragLeave = () => {
    setDragging(false);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    pickFile(event.dataTransfer.files?.[0] ?? null);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedFile) {
      setError("Choose a PDF, PNG, or JPG file to upload.");
      return;
    }

    setUploading(true);
    setError(null);
    setSuccess(null);
    try {
      const created = await apiClient.uploadDocument(
        token,
        bidId,
        selectedFile,
        docType || undefined,
      );
      setSuccess(`Uploaded ${created.original_name}.`);
      setSelectedFile(null);
      setDocType("");
      if (inputRef.current) {
        inputRef.current.value = "";
      }
      onUploaded(created);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed. Please try again.");
    } finally {
      setUploading(false);
    }
  };

  return (
    <form className="upload-form" onSubmit={handleSubmit} noValidate>
      <div
        className={`upload-dropzone ${dragging ? "upload-dropzone--active" : ""}`.trim()}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        <input
          ref={inputRef}
          id="bid-document-file"
          type="file"
          accept={ACCEPTED_EXTENSIONS}
          onChange={handleFileChange}
          className="upload-input"
          aria-describedby="upload-hint"
        />
        <label htmlFor="bid-document-file" className="upload-label">
          <strong>{selectedFile ? selectedFile.name : "Select or drop a bidder document"}</strong>
          <span id="upload-hint" className="muted-text">
            Accepted formats: PDF, PNG, JPG (max 10 MB). Duplicate files are rejected automatically.
          </span>
        </label>
      </div>

      <div className="inline-form upload-controls">
        <div className="form-field">
          <label htmlFor="bid-document-type">Document type (optional)</label>
          <select
            id="bid-document-type"
            className="form-select"
            value={docType}
            onChange={(e) => setDocType(e.target.value as "" | DocType)}
          >
            <option value="">Auto-detect later</option>
            <option value="pan_card">PAN card</option>
            <option value="gst_certificate">GST certificate</option>
            <option value="msme_udyam">MSME / Udyam certificate</option>
            <option value="other">Other</option>
          </select>
        </div>
        <Button type="submit" disabled={uploading}>
          {uploading ? "Uploading..." : "Upload document"}
        </Button>
      </div>

      {error ? (
        <div className="form-error" role="alert" aria-live="assertive">
          {error}
        </div>
      ) : null}
      {success ? (
        <div className="form-success" role="status" aria-live="polite">
          {success}
        </div>
      ) : null}
    </form>
  );
}
