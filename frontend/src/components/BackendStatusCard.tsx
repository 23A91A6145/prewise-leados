"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, RefreshCw, ShieldCheck, WifiOff } from "lucide-react";

interface HealthState {
  status: string;
  app_name?: string;
  environment?: string;
  llm_provider?: string;
  followup_mode?: string;
  rubric_version?: string;
  database_status?: string;
  message?: string;
}

export function BackendStatusCard() {
  const [health, setHealth] = useState<HealthState | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const loadHealth = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch("/api/health", { cache: "no-store" });
      const data = (await res.json()) as HealthState;
      setHealth(data);
    } catch {
      setHealth({
        status: "unreachable",
        message: "Failed to query /api/health route handler.",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth]);

  const isHealthy = health?.status === "ok";

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          {isHealthy ? (
            <div className="rounded-lg bg-emerald-50 p-2.5 text-emerald-700">
              <ShieldCheck className="h-5 w-5" />
            </div>
          ) : (
            <div className="rounded-lg bg-amber-50 p-2.5 text-amber-700">
              {loading ? <Activity className="h-5 w-5" /> : <WifiOff className="h-5 w-5" />}
            </div>
          )}
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Backend API &amp; Database Status
            </h2>
            <p className="text-sm text-slate-500">
              Queried through explicit server-side handler{" "}
              <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">/api/health</code>
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => void loadHealth()}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {loading ? (
        <p className="mt-4 text-sm text-slate-500">Checking backend connectivity...</p>
      ) : isHealthy && health ? (
        <dl className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">API Status</dt>
            <dd className="mt-1 text-sm font-semibold text-emerald-700">{health.status}</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Database</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">
              {health.database_status}
            </dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Environment</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">{health.environment}</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">LLM Provider</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">{health.llm_provider}</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Follow-up Mode</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">{health.followup_mode}</dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-3">
            <dt className="text-xs font-medium text-slate-500">Rubric Version</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-900">{health.rubric_version}</dd>
          </div>
        </dl>
      ) : (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          {health?.message ?? "Backend offline. Start FastAPI on port 8000 to verify live health."}
        </div>
      )}
    </section>
  );
}
