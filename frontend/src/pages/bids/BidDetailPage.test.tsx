import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../../context/AuthContext";
import { ThemeProvider } from "../../context/ThemeContext";
import { BidDetailPage } from "./BidDetailPage";

function mockBidResponse(documents: unknown[] = []) {
  return new Response(
    JSON.stringify({
      id: "b1",
      tender_id: "t1",
      bidder_name: "Sample Traders Pvt Ltd",
      status: "draft",
      created_at: "2026-12-23T00:00:00Z",
      updated_at: "2026-12-23T00:00:00Z",
      documents,
      latest_run_id: null,
      latest_run_status: null,
      checks: [],
    }),
    { status: 200, headers: { "Content-Type": "application/json" } },
  );
}

function renderBidPage() {
  return render(
    <MemoryRouter initialEntries={["/bids/b1"]}>
      <ThemeProvider>
        <AuthProvider>
          <Routes>
            <Route path="/bids/:id" element={<BidDetailPage />} />
          </Routes>
        </AuthProvider>
      </ThemeProvider>
    </MemoryRouter>,
  );
}

describe("BidDetailPage document upload", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it("allows officer to upload a document and appends it to the list", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "officer@example.com",
            role: "officer",
            created_at: "2026-12-23T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/bids/b1/documents") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            id: "d1",
            bid_id: "b1",
            doc_type: "pan_card",
            doc_type_confidence: 1.0,
            original_name: "pan_sample.pdf",
            sha256: "abc123",
            status: "uploaded",
            created_at: "2026-12-29T00:00:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        );
      }
      return mockBidResponse();
    });

    renderBidPage();

    const fileInput = await screen.findByLabelText(/choose a file/i);
    const file = new File(["%PDF-1.4"], "pan_sample.pdf", { type: "application/pdf" });
    fireEvent.change(fileInput, { target: { files: [file] } });
    fireEvent.change(screen.getByLabelText(/document type/i), { target: { value: "pan_card" } });
    fireEvent.click(screen.getByRole("button", { name: "Upload document" }));

    await waitFor(() => {
      expect(screen.getByRole("status")).toHaveTextContent("Uploaded pan_sample.pdf.");
    });
    expect(screen.getByText("pan_sample.pdf")).toBeInTheDocument();
  });

  it("shows duplicate error message when backend returns 409", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "officer@example.com",
            role: "officer",
            created_at: "2026-12-23T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/bids/b1/documents") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            error: {
              code: "conflict",
              message: "This file has already been uploaded for this bid",
              details: {},
            },
          }),
          { status: 409, headers: { "Content-Type": "application/json" } },
        );
      }
      return mockBidResponse();
    });

    renderBidPage();

    const fileInput = await screen.findByLabelText(/choose a file/i);
    const file = new File(["%PDF-1.4"], "dup.pdf", { type: "application/pdf" });
    fireEvent.change(fileInput, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload document" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/Duplicate file/i);
  });

  it("hides upload form for reviewer while displaying documents", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u2",
            email: "reviewer@example.com",
            role: "reviewer",
            created_at: "2026-12-23T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return mockBidResponse([
        {
          id: "d1",
          doc_type: "gst_certificate",
          doc_type_confidence: 0.95,
          original_name: "gst.png",
          status: "extracted",
          created_at: "2026-12-29T00:00:00Z",
        },
      ]);
    });

    renderBidPage();

    expect(await screen.findByText("gst.png")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Upload document" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run verification" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Download" })).toBeInTheDocument();
  });

  it("displays compliance checks, simulated label, and expands evidence trail", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "officer@example.com",
            role: "officer",
            created_at: "2026-12-23T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/bids/b1/checks")) {
        return new Response(
          JSON.stringify([
            {
              check_id: "c1",
              run_id: "r1",
              bid_id: "b1",
              rule_id: "R-GST-LOOKUP",
              rule_version: 1,
              severity: "mandatory",
              result: "pass",
              resolved_result: null,
              reason: "GSTIN status is active. Simulated registry response.",
              evidence: [
                {
                  source: "document",
                  document_id: "d1",
                  field: "gstin",
                  page: 1,
                  value: "36ABCDE1234F1Z5",
                  confidence: 0.96,
                },
                { source: "registry_simulated", field: "status", value: "active" },
                { source: "tender_clause", clause_ref: "ITB 4.2(a)" },
              ],
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/checks/c1/explanation")) {
        return new Response(
          JSON.stringify({
            check_id: "c1",
            rule_id: "R-GST-LOOKUP",
            rule_version: 1,
            severity: "mandatory",
            result: "pass",
            resolved_result: null,
            reason: "GSTIN status is active. Simulated registry response.",
            evidence: [
              {
                source: "document",
                document_id: "d1",
                field: "gstin",
                page: 1,
                value: "36ABCDE1234F1Z5",
                confidence: 0.96,
              },
              { source: "registry_simulated", field: "status", value: "active" },
              { source: "tender_clause", clause_ref: "ITB 4.2(a)" },
            ],
            clause_ref: "ITB 4.2(a)",
            clause_text: "Bidder must provide an active GST registration certificate.",
            simulated_registry_used: true,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return mockBidResponse();
    });

    renderBidPage();

    expect(await screen.findByText("R-GST-LOOKUP")).toBeInTheDocument();
    expect(screen.getByText("Simulated registry")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "View" }));

    expect(
      await screen.findByText(/Bidder must provide an active GST registration certificate\./),
    ).toBeInTheDocument();
    expect(screen.getByText(/not official government verification/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View document" })).toHaveAttribute(
      "href",
      "/documents/d1",
    );
  });
});
