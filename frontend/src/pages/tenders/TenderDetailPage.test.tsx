import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../../context/AuthContext";
import { ThemeProvider } from "../../context/ThemeContext";
import { TenderDetailPage } from "./TenderDetailPage";

describe("TenderDetailPage", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders tender rules, clauses, and bids list", async () => {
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
      if (url.endsWith("/tenders/t1/clauses")) {
        return new Response(
          JSON.stringify([
            {
              id: "c1",
              tender_id: "t1",
              clause_ref: "ITB 4.1(a)",
              text: "Bidder must submit a valid PAN card.",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      if (url.endsWith("/tenders/t1/bids")) {
        return new Response(
          JSON.stringify([
            {
              id: "b1",
              tender_id: "t1",
              bidder_name: "Sample Traders Pvt Ltd",
              status: "draft",
              created_at: "2026-12-23T00:00:00Z",
              updated_at: "2026-12-23T00:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }
      return new Response(
        JSON.stringify({
          id: "t1",
          title: "Sample IT Hardware Tender",
          deadline: "2027-03-31",
          required_documents: ["pan_card", "gst_certificate"],
          current_rule_version: 2,
          created_at: "2026-12-23T00:00:00Z",
          rules: [
            {
              id: "R-PAN-REQ",
              type: "presence",
              doc_type: "pan_card",
              field: "pan",
              params: {},
              severity: "mandatory",
              clause_ref: "ITB 4.1(a)",
            },
          ],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    render(
      <MemoryRouter initialEntries={["/tenders/t1"]}>
        <ThemeProvider>
          <AuthProvider>
            <Routes>
              <Route path="/tenders/:id" element={<TenderDetailPage />} />
            </Routes>
          </AuthProvider>
        </ThemeProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Sample IT Hardware Tender" })).toBeInTheDocument();
    });
    expect(screen.getByText("R-PAN-REQ")).toBeInTheDocument();
    expect(screen.getByText("Bidder must submit a valid PAN card.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sample Traders Pvt Ltd" })).toBeInTheDocument();
  });

  it("shows error message when tender cannot be loaded", async () => {
    window.localStorage.setItem("bidcheck-token", "fake-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input).endsWith("/auth/me")) {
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
      return new Response(
        JSON.stringify({ error: { code: "not_found", message: "Tender not found", details: {} } }),
        { status: 404, headers: { "Content-Type": "application/json" } },
      );
    });

    render(
      <MemoryRouter initialEntries={["/tenders/missing"]}>
        <ThemeProvider>
          <AuthProvider>
            <Routes>
              <Route path="/tenders/:id" element={<TenderDetailPage />} />
            </Routes>
          </AuthProvider>
        </ThemeProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByRole("alert")).toHaveTextContent("Tender not found");
  });
});
