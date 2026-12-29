import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../../context/AuthContext";
import { ThemeProvider } from "../../context/ThemeContext";
import { DocumentViewerPage } from "./DocumentViewerPage";

describe("DocumentViewerPage", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  function renderViewer(docId = "d1") {
    return render(
      <MemoryRouter initialEntries={[`/documents/${docId}`]}>
        <ThemeProvider>
          <AuthProvider>
            <Routes>
              <Route path="/documents/:id" element={<DocumentViewerPage />} />
            </Routes>
          </AuthProvider>
        </ThemeProvider>
      </MemoryRouter>,
    );
  }

  it("renders extracted fields and flags low-confidence values", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "officer@example.com",
            role: "officer",
            created_at: "2026-12-29T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/documents/d1/extraction")) {
        return new Response(
          JSON.stringify({
            document_id: "d1",
            doc_type: "gst_certificate",
            doc_type_confidence: 0.96,
            method: "paddleocr+template",
            model_version: "paddleocr-3.8/template-v1",
            fields: {
              gstin: {
                value: "36ABCCD1234E1Z5",
                confidence: 0.62,
                format_valid: true,
                page: 1,
                bbox: [60, 200, 320, 230],
              },
              legal_name: {
                value: "SAMPLE TRADERS PVT LTD",
                confidence: 0.94,
                format_valid: true,
                page: 1,
                bbox: [60, 120, 420, 150],
              },
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/documents/d1/file")) {
        return new Response(new Blob(["png"], { type: "image/png" }), { status: 200 });
      }
      return new Response(
        JSON.stringify({
          id: "d1",
          bid_id: "b1",
          doc_type: "gst_certificate",
          doc_type_confidence: 0.96,
          original_name: "gst.pdf",
          sha256: "a".repeat(64),
          status: "extracted",
          created_at: "2026-12-29T00:00:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    renderViewer("d1");

    await waitFor(() => {
      expect(screen.getByText("36ABCCD1234E1Z5")).toBeInTheDocument();
    });
    expect(screen.getByText("SAMPLE TRADERS PVT LTD")).toBeInTheDocument();
    expect(screen.getByText(/62% \(Low confidence\)/)).toBeInTheDocument();
    expect(screen.getByText("Needs review")).toBeInTheDocument();
  });

  it("shows empty state with Run extraction when extraction does not exist yet", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "officer@example.com",
            role: "officer",
            created_at: "2026-12-29T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/documents/d2/extraction")) {
        return new Response(
          JSON.stringify({
            error: { code: "not_found", message: "No extraction yet", details: {} },
          }),
          { status: 404, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(
        JSON.stringify({
          id: "d2",
          bid_id: "b1",
          doc_type: null,
          doc_type_confidence: null,
          original_name: "pan.pdf",
          sha256: "b".repeat(64),
          status: "uploaded",
          created_at: "2026-12-29T00:00:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    renderViewer("d2");

    expect(await screen.findByRole("button", { name: "Run extraction" })).toBeInTheDocument();
    expect(screen.getByText(/no extraction results yet/i)).toBeInTheDocument();
  });

  it("shows progress state while extracting and displays results in place", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    let resolveExtract!: (resp: Response) => void;
    const extractPromise = new Promise<Response>((resolve) => {
      resolveExtract = resolve;
    });

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "u1",
              email: "officer@example.com",
              role: "officer",
              created_at: "2026-12-29T00:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.endsWith("/documents/d3/extract") && init?.method === "POST") {
        return extractPromise;
      }
      if (url.endsWith("/documents/d3/extraction")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              error: { code: "not_found", message: "No extraction yet", details: {} },
            }),
            { status: 404, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            id: "d3",
            bid_id: "b1",
            doc_type: null,
            doc_type_confidence: null,
            original_name: "pan.pdf",
            sha256: "c".repeat(64),
            status: "uploaded",
            created_at: "2026-12-29T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    renderViewer("d3");

    const runBtn = await screen.findByRole("button", { name: "Run extraction" });
    fireEvent.click(runBtn);

    expect(await screen.findByText(/running ocr extraction/i)).toBeInTheDocument();

    resolveExtract(
      new Response(
        JSON.stringify({
          document_id: "d3",
          doc_type: "pan_card",
          doc_type_confidence: 0.9,
          method: "paddleocr+template",
          model_version: "paddleocr-3.8/pp-ocrv4-template-v1",
          fields: {
            pan: { value: "RAGCF7680L", confidence: 0.99, format_valid: true, page: 1 },
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    expect(await screen.findByText("RAGCF7680L")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Re-run extraction" })).toBeInTheDocument();
  });
});
