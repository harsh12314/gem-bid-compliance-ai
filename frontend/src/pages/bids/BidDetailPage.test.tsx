import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../../context/AuthContext";
import { ThemeProvider } from "../../context/ThemeContext";
import { BidDetailPage } from "./BidDetailPage";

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

  it("uploads a document and adds it to the bid documents table", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "officer@example.com",
            role: "officer",
            created_at: "2026-12-25T00:00:00Z",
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
            doc_type_confidence: null,
            original_name: "pan_card.png",
            sha256: "a".repeat(64),
            status: "uploaded",
            created_at: "2026-12-25T00:00:00Z",
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(
        JSON.stringify({
          id: "b1",
          tender_id: "t1",
          bidder_name: "Synthetic Traders",
          status: "draft",
          created_at: "2026-12-25T00:00:00Z",
          updated_at: "2026-12-25T00:00:00Z",
          documents: [],
          latest_run_id: null,
          latest_run_status: null,
          checks: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    renderBidPage();
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Synthetic Traders" })).toBeInTheDocument();
    });

    const input = document.getElementById("bid-document-file") as HTMLInputElement;
    const file = new File(["\x89PNG\r\n\x1a\n"], "pan_card.png", { type: "image/png" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload document" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Uploaded pan_card.png.");
    expect(screen.getByText("pan_card.png")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "View file" })).toBeInTheDocument();
  });

  it("shows conflict message on duplicate document upload", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "officer@example.com",
            role: "officer",
            created_at: "2026-12-25T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/bids/b1/documents") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            error: {
              code: "conflict",
              message: "This document has already been uploaded for this bid",
              details: {},
            },
          }),
          { status: 409, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(
        JSON.stringify({
          id: "b1",
          tender_id: "t1",
          bidder_name: "Synthetic Traders",
          status: "draft",
          created_at: "2026-12-25T00:00:00Z",
          updated_at: "2026-12-25T00:00:00Z",
          documents: [],
          latest_run_id: null,
          latest_run_status: null,
          checks: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    renderBidPage();
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Synthetic Traders" })).toBeInTheDocument();
    });

    const input = document.getElementById("bid-document-file") as HTMLInputElement;
    const file = new File(["%PDF-1.4"], "dup.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Upload document" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This document has already been uploaded for this bid",
    );
  });

  it("hides upload form for reviewer role", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u2",
            email: "reviewer@example.com",
            role: "reviewer",
            created_at: "2026-12-25T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(
        JSON.stringify({
          id: "b1",
          tender_id: "t1",
          bidder_name: "Synthetic Traders",
          status: "draft",
          created_at: "2026-12-25T00:00:00Z",
          updated_at: "2026-12-25T00:00:00Z",
          documents: [],
          latest_run_id: null,
          latest_run_status: null,
          checks: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    renderBidPage();
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Synthetic Traders" })).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: "Upload document" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run verification" })).not.toBeInTheDocument();
  });

  it("queues background verification and polls until done", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "officer@example.com",
            role: "officer",
            created_at: "2026-12-30T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/bids/b1/verify") && init?.method === "POST") {
        return new Response(
          JSON.stringify({ run_id: "r1", status: "queued" }),
          { status: 202, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/bids/b1/runs/r1")) {
        return new Response(
          JSON.stringify({
            id: "r1",
            bid_id: "b1",
            rule_version: 1,
            status: "done",
            started_at: "2026-12-30T00:00:01Z",
            finished_at: "2026-12-30T00:00:02Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(
        JSON.stringify({
          id: "b1",
          tender_id: "t1",
          bidder_name: "Synthetic Traders",
          status: "draft",
          created_at: "2026-12-30T00:00:00Z",
          updated_at: "2026-12-30T00:00:00Z",
          documents: [
            {
              id: "d1",
              doc_type: "pan_card",
              doc_type_confidence: 0.98,
              original_name: "pan_card.png",
              status: "uploaded",
              created_at: "2026-12-30T00:00:00Z",
            },
          ],
          latest_run_id: null,
          latest_run_status: null,
          checks: [],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    renderBidPage();
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Run verification" })).toBeEnabled();
    });
    fireEvent.click(screen.getByRole("button", { name: "Run verification" }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Background verification run finished.",
    );
  });

  it("renders compliance checks with simulated label and opens evidence explanation", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "officer@example.com",
            role: "officer",
            created_at: "2026-12-30T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/checks/c1/explanation")) {
        return new Response(
          JSON.stringify({
            check_id: "c1",
            bid_id: "b1",
            rule_id: "R-GST-LOOKUP",
            rule_version: 1,
            severity: "mandatory",
            result: "pass",
            resolved_result: null,
            reason: "GSTIN is active in the simulated registry.",
            evidence: [{ source: "registry_simulated", field: "gstin", value: "active" }],
            clause_ref: "ITB 4.2(a)",
            clause_text: "Bidder must hold an active GST registration.",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(
        JSON.stringify({
          id: "b1",
          tender_id: "t1",
          bidder_name: "Synthetic Traders",
          status: "compliant",
          created_at: "2026-12-30T00:00:00Z",
          updated_at: "2026-12-30T00:00:00Z",
          documents: [],
          latest_run_id: "r1",
          latest_run_status: "done",
          checks: [
            {
              id: "c1",
              rule_id: "R-GST-LOOKUP",
              rule_version: 1,
              severity: "mandatory",
              result: "pass",
              resolved_result: null,
              reason: "GSTIN is active in the simulated registry.",
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    renderBidPage();
    expect(await screen.findByText("(simulated registry)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "View evidence" }));
    expect(
      await screen.findByText("Bidder must hold an active GST registration."),
    ).toBeInTheDocument();
    expect(screen.getByText("Simulated registry response")).toBeInTheDocument();
  });
});
