export type UserRole = "officer" | "reviewer" | "admin";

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

const API_BASE = "/api/v1";

async function request<T>(path: string, options: RequestInit = {}, token?: string | null): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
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
};
