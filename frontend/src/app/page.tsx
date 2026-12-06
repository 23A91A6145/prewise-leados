import { CheckCircle2, Clock, Database, Lock } from "lucide-react";

import { BackendStatusCard } from "@/components/BackendStatusCard";

const SCAFFOLD_MODULES = [
  {
    id: "leads",
    title: "Lead Intake & Inbox",
    status: "Pending Phase 3",
    description:
      "Website and simulated Instagram webhook normalization into CanonicalLead with DB-enforced cross-channel deduplication.",
    icon: CheckCircle2,
  },
  {
    id: "reviews",
    title: "Human Review & Guardrails",
    status: "Pending Phase 3/4",
    description:
      "Prompt-injection containment, sensitive handover, opt-out enforcement, and review_id-keyed approve/reject/assign actions.",
    icon: Lock,
  },
  {
    id: "database",
    title: "SQLite / PostgreSQL Schema",
    status: "Scaffolded",
    description:
      "SQLAlchemy 2 models, SQLite foreign_keys PRAGMA, lead_identities uniqueness, webhook_events idempotency, and Alembic migration.",
    icon: Database,
  },
  {
    id: "evaluation",
    title: "Evaluation Harness",
    status: "Pending Phase 5",
    description:
      "30+ synthetic test cases, Hot/Warm/Cold confusion matrix, Hot-lead recall protection, and prompt comparison.",
    icon: Clock,
  },
];

export default function HomePage() {
  return (
    <div className="space-y-8">
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
          Phase 2 Application Scaffold
        </span>
        <h1 className="mt-3 text-2xl font-bold tracking-tight text-slate-900">
          Prewise LeadOS Operations Starter
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
          Foundation scaffold for automated lead capture, schema-validated qualification,
          deterministic scoring, controlled follow-up, and human handover. Live workflow endpoints
          and dashboard views are intentionally gated until the next implementation phase.
        </p>
      </section>

      <BackendStatusCard />

      <section aria-label="Module readiness" className="grid gap-4 md:grid-cols-2">
        {SCAFFOLD_MODULES.map((mod) => {
          const Icon = mod.icon;
          return (
            <div
              id={mod.id}
              key={mod.id}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <Icon className="h-5 w-5 text-slate-700" />
                  <h3 className="text-sm font-semibold text-slate-900">{mod.title}</h3>
                </div>
                <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                  {mod.status}
                </span>
              </div>
              <p className="mt-2.5 text-sm text-slate-600">{mod.description}</p>
            </div>
          );
        })}
      </section>
    </div>
  );
}
