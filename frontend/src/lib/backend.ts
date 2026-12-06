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

function getBackendBaseUrl(): string {
  const raw = process.env.BACKEND_API_URL?.trim() || DEFAULT_BACKEND_URL;
  return raw.replace(/\/+$/, "");
}

function getBackendHeaders(includeApiKey: boolean): HeadersInit {
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (includeApiKey) {
    const apiKey = process.env.BACKEND_API_KEY?.trim();
    if (apiKey) {
      headers["X-API-Key"] = apiKey;
    }
  }
  return headers;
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
