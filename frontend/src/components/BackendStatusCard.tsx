"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, RefreshCw, ShieldCheck, WifiOff } from "lucide-react";

import { Button } from "@/components/ui";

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
  const isReachable = Boolean(health && health.status !== "unreachable" && health.database_status);

  return (
    <section className="surface-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          {isHealthy ? (
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-2 text-emerald-600 dark:text-emerald-400">
              <ShieldCheck className="h-4 w-4" />
            </div>
          ) : (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2 text-rose-600 dark:text-rose-400">
              {loading ? <Activity className="h-4 w-4" /> : <WifiOff className="h-4 w-4" />}
            </div>
          )}
          <div>
            <h2 className="text-sm font-semibold text-[var(--text-primary)]">
              Runtime &amp; Database Health
            </h2>
            <p className="text-xs text-[var(--text-muted)]">
              Live status via{" "}
              <code className="surface-elevated px-1.5 py-0.5 font-mono text-[11px] text-[var(--text-secondary)]">
                /api/health
              </code>
            </p>
          </div>
        </div>

        <Button size="sm" variant="secondary" loading={loading} onClick={() => void loadHealth()}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Check Health
        </Button>
      </div>

      {loading ? (
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              className="h-14 animate-pulse rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)]"
            />
          ))}
        </div>
      ) : isReachable && health ? (
        <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <div className="surface-elevated p-3">
            <dt className="text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              Backend API
            </dt>
            <dd
              className={`mt-1 font-mono text-sm font-semibold ${
                isHealthy
                  ? "text-emerald-600 dark:text-emerald-400"
                  : "text-amber-600 dark:text-amber-300"
              }`}
            >
              {health.status}
            </dd>
          </div>
          <div className="surface-elevated p-3">
            <dt className="text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              Database
            </dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-[var(--text-primary)]">
              {health.database_status}
            </dd>
          </div>
          <div className="surface-elevated p-3">
            <dt className="text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              LLM Provider
            </dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-[var(--text-primary)]">
              {health.llm_provider}
            </dd>
          </div>
          <div className="surface-elevated p-3">
            <dt className="text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              Delivery Mode
            </dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-[var(--text-primary)]">
              {health.followup_mode}
            </dd>
          </div>
          <div className="surface-elevated p-3">
            <dt className="text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              Rubric Version
            </dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-[var(--text-primary)]">
              {health.rubric_version}
            </dd>
          </div>
          <div className="surface-elevated p-3">
            <dt className="text-[11px] font-medium uppercase tracking-wide text-[var(--text-muted)]">
              Environment
            </dt>
            <dd className="mt-1 font-mono text-sm font-semibold text-[var(--text-primary)]">
              {health.environment}
            </dd>
          </div>
        </dl>
      ) : (
        <div
          role="alert"
          className="mt-4 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-800 dark:text-rose-200"
        >
          {health?.message ??
            "Backend API is unreachable. Ensure FastAPI is running on port 8000 and /api/v1/health responds."}
        </div>
      )}
    </section>
  );
}
