import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Flame,
  MinusCircle,
  ShieldAlert,
  Snowflake,
  XCircle,
} from "lucide-react";

const BASE_BADGE =
  "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-tight whitespace-nowrap";

export function ClassificationBadge({
  category,
}: {
  category: string | null | undefined;
}) {
  switch (category) {
    case "HOT":
      return (
        <span
          className={`${BASE_BADGE} border-emerald-500/25 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300`}
        >
          <Flame className="h-3 w-3 shrink-0" />
          HOT
        </span>
      );
    case "HOT_BORDERLINE":
      return (
        <span
          className={`${BASE_BADGE} border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300`}
        >
          <AlertTriangle className="h-3 w-3 shrink-0" />
          BORDERLINE
        </span>
      );
    case "WARM":
      return (
        <span
          className={`${BASE_BADGE} border-amber-500/25 bg-amber-500/10 text-amber-700 dark:text-amber-300`}
        >
          <Clock className="h-3 w-3 shrink-0" />
          WARM
        </span>
      );
    case "COLD":
      return (
        <span
          className={`${BASE_BADGE} border-rose-500/25 bg-rose-500/10 text-rose-700 dark:text-rose-300`}
        >
          <Snowflake className="h-3 w-3 shrink-0" />
          COLD
        </span>
      );
    default:
      return (
        <span
          className={`${BASE_BADGE} border-slate-300/60 bg-slate-500/10 text-slate-600 dark:border-slate-700 dark:text-slate-300`}
        >
          <MinusCircle className="h-3 w-3 shrink-0" />
          UNSCORED
        </span>
      );
  }
}

export function StatusBadge({ status }: { status: string }) {
  if (
    status === "FOLLOWUP_SENT" ||
    status === "SENT_SIMULATED" ||
    status === "APPROVED"
  ) {
    return (
      <span
        className={`${BASE_BADGE} border-emerald-500/25 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300`}
      >
        <CheckCircle2 className="h-3 w-3 shrink-0" />
        {status}
      </span>
    );
  }
  if (
    status === "NEEDS_CLARIFICATION" ||
    status === "FAILED_RETRYABLE" ||
    status === "ASSIGNED" ||
    status === "PENDING"
  ) {
    return (
      <span
        className={`${BASE_BADGE} border-amber-500/25 bg-amber-500/10 text-amber-700 dark:text-amber-300`}
      >
        <Clock className="h-3 w-3 shrink-0" />
        {status}
      </span>
    );
  }
  if (
    status === "HANDED_OVER" ||
    status === "OPTED_OUT" ||
    status === "DEAD_LETTER" ||
    status === "REJECTED"
  ) {
    return (
      <span
        className={`${BASE_BADGE} border-rose-500/25 bg-rose-500/10 text-rose-700 dark:text-rose-300`}
      >
        <XCircle className="h-3 w-3 shrink-0" />
        {status}
      </span>
    );
  }
  if (status === "FOLLOWUP_PENDING" || status === "QUALIFYING") {
    return (
      <span
        className={`${BASE_BADGE} border-indigo-500/25 bg-indigo-500/10 text-indigo-700 dark:text-indigo-300`}
      >
        <Clock className="h-3 w-3 shrink-0" />
        {status}
      </span>
    );
  }
  return (
    <span
      className={`${BASE_BADGE} border-slate-300/60 bg-slate-500/10 text-slate-600 dark:border-slate-700 dark:text-slate-300`}
    >
      {status}
    </span>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  if (priority === "HIGH") {
    return (
      <span
        className={`${BASE_BADGE} border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300`}
      >
        <ShieldAlert className="h-3 w-3 shrink-0" />
        HIGH PRIORITY
      </span>
    );
  }
  if (priority === "MEDIUM") {
    return (
      <span
        className={`${BASE_BADGE} border-amber-500/25 bg-amber-500/10 text-amber-700 dark:text-amber-300`}
      >
        <AlertTriangle className="h-3 w-3 shrink-0" />
        MEDIUM
      </span>
    );
  }
  return (
    <span
      className={`${BASE_BADGE} border-slate-300/60 bg-slate-500/10 text-slate-600 dark:border-slate-700 dark:text-slate-300`}
    >
      {priority}
    </span>
  );
}

export function SafetyHoldBadge() {
  return (
    <span
      className={`${BASE_BADGE} border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300`}
    >
      <ShieldAlert className="h-3 w-3 shrink-0" />
      Safety Hold
    </span>
  );
}
