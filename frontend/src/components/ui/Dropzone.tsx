import { useId, useRef, useState, type ChangeEvent, type DragEvent } from "react";

interface DropzoneProps {
  accept?: string;
  selectedFile: File | null;
  disabled?: boolean;
  onFileSelect: (file: File | null) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function Dropzone({
  accept = ".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg",
  selectedFile,
  disabled = false,
  onFileSelect,
}: DropzoneProps) {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = useState(false);

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    onFileSelect(file);
  }

  function handleDragOver(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    if (!disabled) {
      setDragActive(true);
    }
  }

  function handleDragLeave() {
    setDragActive(false);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(false);
    if (disabled) return;
    const file = event.dataTransfer.files?.[0] ?? null;
    onFileSelect(file);
  }

  return (
    <div
      className={`dropzone${dragActive ? " dropzone--active" : ""}${disabled ? " dropzone--disabled" : ""}`}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <input
        ref={inputRef}
        id={inputId}
        type="file"
        accept={accept}
        disabled={disabled}
        className="dropzone-input"
        onChange={handleChange}
      />
      <label htmlFor={inputId} className="dropzone-label">
        <span className="dropzone-title">
          {selectedFile ? selectedFile.name : "Choose a file or drag it here"}
        </span>
        <span className="dropzone-hint">
          {selectedFile
            ? `${formatBytes(selectedFile.size)} selected — click to replace`
            : "Accepted formats: PDF, PNG, JPG (max 10 MB)"}
        </span>
      </label>
    </div>
  );
}
