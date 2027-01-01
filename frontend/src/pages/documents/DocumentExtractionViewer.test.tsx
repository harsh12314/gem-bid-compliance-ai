import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DocumentExtractionViewer } from "./DocumentExtractionViewer";

describe("DocumentExtractionViewer", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.stubGlobal("URL", {
      ...URL,
      createObjectURL: vi.fn(() => "blob:mock-preview"),
      revokeObjectURL: vi.fn(),
    });
  });

  it("renders extracted fields and shows Low confidence chip below threshold", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(new Blob(["fake-png"], { type: "image/png" }), { status: 200 }),
    );

    render(
      <DocumentExtractionViewer
        token="fake-jwt"
        documentId="d1"
        originalName="gst.png"
        extraction={{
          document_id: "d1",
          doc_type: "gst_certificate",
          doc_type_confidence: 0.96,
          method: "paddleocr+template",
          model_version: "paddleocr-3.8.0/template-v1",
          fields: {
            gstin: {
              value: "36ABCDE1234F1Z5",
              confidence: 0.64,
              format_valid: true,
              page: 1,
              bbox: [60, 248, 380, 274],
            },
            legal_name: {
              value: "SAMPLE TRADERS PVT LTD",
              confidence: 0.93,
              format_valid: true,
              page: 1,
            },
          },
        }}
        onClose={() => {}}
      />,
    );

    expect(screen.getByText("36ABCDE1234F1Z5")).toBeInTheDocument();
    expect(screen.getByText("SAMPLE TRADERS PVT LTD")).toBeInTheDocument();
    expect(screen.getByText("Low confidence")).toBeInTheDocument();
    expect(screen.getByText("64%")).toBeInTheDocument();
    expect(screen.getByText("93%")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByAltText("Uploaded scan gst.png")).toBeInTheDocument();
    });
  });

  it("shows error message if preview file fails to load", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          error: { code: "not_found", message: "Stored file not found", details: {} },
        }),
        { status: 404, headers: { "Content-Type": "application/json" } },
      ),
    );

    render(
      <DocumentExtractionViewer
        token="fake-jwt"
        documentId="missing"
        originalName="missing.png"
        extraction={{
          document_id: "missing",
          doc_type: "other",
          doc_type_confidence: 0.0,
          method: "paddleocr+template",
          model_version: "paddleocr-3.8.0/template-v1",
          fields: {},
        }}
        onClose={() => {}}
      />,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("Stored file not found");
    expect(screen.getByText("No fields were extracted from this document.")).toBeInTheDocument();
  });
});
