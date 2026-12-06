import { NextResponse } from "next/server";
import { z } from "zod";

const DEFAULT_BACKEND_URL = "http://127.0.0.1:8000";

export const BackendHealthSchema = z.object({
  status: z.string(),
  app_name: z.string(),
  environment: z.string(),
  llm_provider: z.string(),
  followup_mode: z.string(),
  rubric_version: z.string(),
  database_status: z.string(),
});

export type BackendHealth = z.infer<typeof BackendHealthSchema>;

export const SAFE_ID_RE = /^[A-Za-z0-9_-]{1,128}$/;

export function getBackendBaseUrl(): string {
  const raw = process.env.BACKEND_API_URL?.trim() || DEFAULT_BACKEND_URL;
  return raw.replace(/\/+$/, "");
}

function getServerApiKey(): string {
  return (
    process.env.BACKEND_API_KEY?.trim() ||
    process.env.APP_API_KEY?.trim() ||
    ""
  );
}

export function hasBackendApiKey(): boolean {
  return Boolean(getServerApiKey());
}

export function getBackendHeaders(includeApiKey: boolean, jsonBody = false): HeadersInit {
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (jsonBody) {
    headers["Content-Type"] = "application/json";
  }
  if (includeApiKey) {
    const apiKey = getServerApiKey();
    if (apiKey) {
      headers["X-API-Key"] = apiKey;
    }
  }
  return headers;
}

export class BackendProxyError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "BackendProxyError";
    this.status = status;
  }
}

export async function fetchBackendHealth(): Promise<BackendHealth> {
  const response = await fetch(`${getBackendBaseUrl()}/api/v1/health`, {
    method: "GET",
    headers: getBackendHeaders(false),
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`Backend health check failed with status ${response.status}`);
  }

  const json: unknown = await response.json();
  return BackendHealthSchema.parse(json);
}

export async function proxyAllowlistedJson(
  backendPath: string,
  options: { method?: "GET" | "POST"; body?: unknown } = {},
): Promise<NextResponse> {
  if (!hasBackendApiKey()) {
    return NextResponse.json(
      {
        detail:
          "Server configuration missing BACKEND_API_KEY in frontend environment. Set BACKEND_API_KEY in frontend/.env.local.",
      },
      { status: 503 },
    );
  }

  const method = options.method ?? "GET";
  try {
    const response = await fetch(`${getBackendBaseUrl()}${backendPath}`, {
      method,
      headers: getBackendHeaders(true, options.body !== undefined),
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      cache: "no-store",
    });

    const data: unknown = await response.json().catch(() => ({
      detail: `Backend returned non-JSON response (${response.status}).`,
    }));

    return NextResponse.json(data, { status: response.status });
  } catch {
    return NextResponse.json(
      { detail: "FastAPI backend is unreachable from Next.js server." },
      { status: 503 },
    );
  }
}

export async function fetchBackendProtectedJson<T>(backendPath: string): Promise<T> {
  if (!hasBackendApiKey()) {
    throw new BackendProxyError(
      "Missing BACKEND_API_KEY in Next.js server environment.",
      503,
    );
  }
  let response: Response;
  try {
    response = await fetch(`${getBackendBaseUrl()}${backendPath}`, {
      method: "GET",
      headers: getBackendHeaders(true),
      cache: "no-store",
    });
  } catch {
    throw new BackendProxyError("FastAPI backend is unreachable from Next.js server.", 503);
  }
  const data: unknown = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail =
      typeof data === "object" && data !== null && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : `Backend error (${response.status})`;
    throw new BackendProxyError(detail, response.status);
  }
  return data as T;
}
