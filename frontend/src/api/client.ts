export type UserRole = "officer" | "reviewer" | "admin";
export type DocType = "pan_card" | "gst_certificate" | "msme_udyam" | "other";
export type RuleType = "presence" | "format" | "cross_field" | "cross_document" | "date" | "lookup";
export type RuleSeverity = "mandatory" | "optional";
export type BidStatus = "draft" | "processing" | "pending_review" | "compliant" | "non_compliant";

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details: Record<string, unknown>;
  };
}

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export interface HealthResponse {
  status: "ok" | "degraded";
  db: "ok" | "error";
  redis: "ok" | "error";
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  role: UserRole;
}

export interface UserResponse {
  id: string;
  email: string;
  role: UserRole;
  created_at: string;
}

export interface RuleSpec {
  id: string;
  type: RuleType;
  doc_type: DocType;
  field: string;
  params: Record<string, unknown>;
  severity: RuleSeverity;
  clause_ref: string;
}

export interface TenderSummary {
  id: string;
  title: string;
  deadline: string;
  required_documents: string[];
  current_rule_version: number;
  created_at: string;
}

export interface TenderDetail extends TenderSummary {
  rules: RuleSpec[];
}

export interface TenderClause {
  id: string;
  tender_id: string;
  clause_ref: string;
  text: string;
}

export interface TenderCreateInput {
  title: string;
  deadline: string;
  required_documents: DocType[];
  rules: RuleSpec[];
}

export interface BidSummary {
  id: string;
  tender_id: string;
  bidder_name: string;
  status: BidStatus;
  created_at: string;
  updated_at: string;
}

export interface BidDocumentSummary {
  id: string;
  doc_type: string | null;
  doc_type_confidence: number | null;
  original_name: string;
  status: string;
  created_at: string;
}

export interface BidCheckSummary {
  id: string;
  rule_id: string;
  rule_version: number;
  severity: string;
  result: "pass" | "fail" | "needs_review" | "skipped";
  resolved_result: "pass" | "fail" | null;
  reason: string;
}

export interface BidDetail extends BidSummary {
  documents: BidDocumentSummary[];
  latest_run_id: string | null;
  latest_run_status: string | null;
  checks: BidCheckSummary[];
}

export type DocumentStatus = "uploaded" | "extracting" | "extracted" | "failed";

export interface DocumentSummary {
  id: string;
  bid_id: string;
  doc_type: DocType | null;
  doc_type_confidence: number | null;
  original_name: string;
  sha256: string;
  status: DocumentStatus;
  created_at: string;
}

export interface ExtractionField {
  value: string | null;
  confidence: number;
  format_valid?: boolean;
  page: number;
  bbox?: [number, number, number, number];
}

export interface ExtractionResponse {
  document_id: string;
  doc_type: DocType;
  doc_type_confidence: number;
  method: string;
  model_version: string;
  fields: Record<string, ExtractionField>;
}

export type EvidenceSource = "document" | "registry_simulated" | "tender_clause";

export interface EvidenceItem {
  source: EvidenceSource;
  document_id?: string;
  field?: string;
  page?: number;
  value?: string;
  confidence?: number;
  clause_ref?: string;
}

export interface CheckResultResponse {
  check_id: string;
  run_id: string;
  bid_id: string;
  rule_id: string;
  rule_version: number;
  severity: RuleSeverity;
  result: "pass" | "fail" | "needs_review" | "skipped";
  resolved_result: "pass" | "fail" | null;
  reason: string;
  evidence: EvidenceItem[];
}

export interface CheckExplanationResponse {
  check_id: string;
  rule_id: string;
  rule_version: number;
  severity: RuleSeverity;
  result: "pass" | "fail" | "needs_review" | "skipped";
  resolved_result: "pass" | "fail" | null;
  reason: string;
  evidence: EvidenceItem[];
  clause_ref: string | null;
  clause_text: string | null;
  simulated_registry_used: boolean;
}

export interface VerificationRunResponse {
  id: string;
  bid_id: string;
  rule_version: number;
  status: "queued" | "running" | "done" | "failed";
  started_at: string | null;
  finished_at: string | null;
}

const API_BASE = "/api/v1";

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  const isFormData = typeof FormData !== "undefined" && options.body instanceof FormData;
  if (options.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const text = await res.text();
  const data = text ? (JSON.parse(text) as unknown) : null;

  if (!res.ok) {
    const errBody = data as Partial<ApiErrorBody> | null;
    throw new ApiError(
      res.status,
      errBody?.error?.code ?? "internal_error",
      errBody?.error?.message ?? "Request failed",
      errBody?.error?.details ?? {},
    );
  }
  return data as T;
}

export const apiClient = {
  getHealth(): Promise<HealthResponse> {
    return request<HealthResponse>("/health");
  },
  login(email: string, password: string): Promise<LoginResponse> {
    return request<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  },
  getMe(token: string): Promise<UserResponse> {
    return request<UserResponse>("/auth/me", {}, token);
  },
  listTenders(token: string): Promise<TenderSummary[]> {
    return request<TenderSummary[]>("/tenders", {}, token);
  },
  createTender(token: string, payload: TenderCreateInput): Promise<TenderDetail> {
    return request<TenderDetail>(
      "/tenders",
      { method: "POST", body: JSON.stringify(payload) },
      token,
    );
  },
  getTender(token: string, tenderId: string): Promise<TenderDetail> {
    return request<TenderDetail>(`/tenders/${tenderId}`, {}, token);
  },
  getTenderClauses(token: string, tenderId: string): Promise<TenderClause[]> {
    return request<TenderClause[]>(`/tenders/${tenderId}/clauses`, {}, token);
  },
  listTenderBids(token: string, tenderId: string): Promise<BidSummary[]> {
    return request<BidSummary[]>(`/tenders/${tenderId}/bids`, {}, token);
  },
  createBid(token: string, tenderId: string, bidderName: string): Promise<BidSummary> {
    return request<BidSummary>(
      `/tenders/${tenderId}/bids`,
      { method: "POST", body: JSON.stringify({ bidder_name: bidderName }) },
      token,
    );
  },
  getBid(token: string, bidId: string): Promise<BidDetail> {
    return request<BidDetail>(`/bids/${bidId}`, {}, token);
  },
  listBidDocuments(token: string, bidId: string): Promise<DocumentSummary[]> {
    return request<DocumentSummary[]>(`/bids/${bidId}/documents`, {}, token);
  },
  uploadDocument(
    token: string,
    bidId: string,
    file: File,
    docType?: DocType | "",
  ): Promise<DocumentSummary> {
    const form = new FormData();
    form.append("file", file);
    if (docType) {
      form.append("doc_type", docType);
    }
    return request<DocumentSummary>(
      `/bids/${bidId}/documents`,
      { method: "POST", body: form },
      token,
    );
  },
  getDocument(token: string, documentId: string): Promise<DocumentSummary> {
    return request<DocumentSummary>(`/documents/${documentId}`, {}, token);
  },
  getDocumentExtraction(token: string, documentId: string): Promise<ExtractionResponse> {
    return request<ExtractionResponse>(`/documents/${documentId}/extraction`, {}, token);
  },
  extractDocument(token: string, documentId: string): Promise<ExtractionResponse> {
    return request<ExtractionResponse>(
      `/documents/${documentId}/extract`,
      { method: "POST" },
      token,
    );
  },
  verifyBid(token: string, bidId: string): Promise<{ run_id: string }> {
    return request<{ run_id: string }>(`/bids/${bidId}/verify`, { method: "POST" }, token);
  },
  getVerificationRun(
    token: string,
    bidId: string,
    runId: string,
  ): Promise<VerificationRunResponse> {
    return request<VerificationRunResponse>(`/bids/${bidId}/runs/${runId}`, {}, token);
  },
  listBidChecks(token: string, bidId: string, runId?: string): Promise<CheckResultResponse[]> {
    const query = runId ? `?run_id=${encodeURIComponent(runId)}` : "";
    return request<CheckResultResponse[]>(`/bids/${bidId}/checks${query}`, {}, token);
  },
  getCheckExplanation(token: string, checkId: string): Promise<CheckExplanationResponse> {
    return request<CheckExplanationResponse>(`/checks/${checkId}/explanation`, {}, token);
  },
  async fetchDocumentFile(token: string, documentId: string): Promise<Blob> {
    const res = await fetch(`${API_BASE}/documents/${documentId}/file`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      const text = await res.text();
      const errBody = text ? (JSON.parse(text) as Partial<ApiErrorBody>) : null;
      throw new ApiError(
        res.status,
        errBody?.error?.code ?? "internal_error",
        errBody?.error?.message ?? "Unable to load document file",
        errBody?.error?.details ?? {},
      );
    }
    return res.blob();
  },
};
