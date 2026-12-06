"use client";

import { useState, type ReactNode } from "react";

import { EmptyState } from "@/components/ui";

export function ChartCard({
  title,
  subtitle,
  action,
  isEmpty,
  emptyTitle = "No chart data yet",
  emptyDescription = "Data appears automatically as records are ingested and processed.",
  children,
}: {
  title: string;
  subtitle?: string;
  action?: ReactNode;
  isEmpty?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
  children: ReactNode;
}) {
  return (
    <section className="surface-card flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-5 py-3.5">
        <div>
          <h3 className="text-sm font-semibold text-[var(--text-primary)]">{title}</h3>
          {subtitle && (
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">{subtitle}</p>
          )}
        </div>
        {action}
      </div>
      <div className="flex-1 p-5">
        {isEmpty ? (
          <EmptyState title={emptyTitle} description={emptyDescription} />
        ) : (
          children
        )}
      </div>
    </section>
  );
}

export interface BarDatum {
  key: string;
  label: string;
  value: number;
  color: string;
  hint?: string;
}

export function HorizontalBarChart({
  data,
  unitLabel = "items",
}: {
  data: BarDatum[];
  unitLabel?: string;
}) {
  const [hovered, setHovered] = useState<string | null>(null);
  const total = data.reduce((acc, d) => acc + d.value, 0);
  const maxVal = Math.max(1, ...data.map((d) => d.value));

  return (
    <div className="space-y-3" role="img" aria-label={`Bar distribution of ${unitLabel}`}>
      {data.map((item) => {
        const pctOfMax = (item.value / maxVal) * 100;
        const sharePct = total > 0 ? ((item.value / total) * 100).toFixed(1) : "0.0";
        const isActive = hovered === item.key;

        return (
          <div
            key={item.key}
            onMouseEnter={() => setHovered(item.key)}
            onMouseLeave={() => setHovered(null)}
            className="space-y-1.5 rounded-lg p-1.5 transition-colors hover:bg-[var(--bg-elevated)]"
          >
            <div className="flex items-center justify-between gap-2 text-xs">
              <div className="flex min-w-0 items-center gap-2">
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-xs"
                  style={{ backgroundColor: item.color }}
                  aria-hidden="true"
                />
                <span className="truncate font-medium text-[var(--text-primary)]">
                  {item.label}
                </span>
                {item.hint && (
                  <span className="hidden text-[11px] text-[var(--text-muted)] sm:inline">
                    ({item.hint})
                  </span>
                )}
              </div>
              <span className="shrink-0 font-mono text-xs tabular-nums text-[var(--text-secondary)]">
                <strong className="text-[var(--text-primary)]">{item.value}</strong>{" "}
                <span className="text-[var(--text-muted)]">({sharePct}%)</span>
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--bg-elevated)]">
              <div
                className="h-full rounded-full transition-all duration-200"
                style={{
                  width: `${item.value > 0 ? Math.max(4, pctOfMax) : 0}%`,
                  backgroundColor: item.color,
                  opacity: hovered && !isActive ? 0.55 : 1,
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export interface TrendPoint {
  date: string;
  total: number;
  HOT: number;
  WARM: number;
  COLD: number;
  OTHER: number;
}

export function TrendLineChart({ points }: { points: TrendPoint[] }) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const width = 560;
  const height = 190;
  const padL = 36;
  const padR = 16;
  const padT = 16;
  const padB = 30;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const maxY = Math.max(2, ...points.map((p) => p.total));
  const yTicks = [0, Math.ceil(maxY / 2), maxY];

  const coords = points.map((pt, i) => {
    const x =
      points.length === 1
        ? padL + plotW / 2
        : padL + (i / (points.length - 1)) * plotW;
    const y = padT + plotH - (pt.total / maxY) * plotH;
    const yHot = padT + plotH - (pt.HOT / maxY) * plotH;
    return { x, y, yHot, pt };
  });

  const linePath = coords
    .map((c, idx) => `${idx === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.y.toFixed(1)}`)
    .join(" ");
  const hotPath = coords
    .map((c, idx) => `${idx === 0 ? "M" : "L"}${c.x.toFixed(1)},${c.yHot.toFixed(1)}`)
    .join(" ");
  const areaPath =
    coords.length > 0
      ? `${linePath} L${coords[coords.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} L${coords[0].x.toFixed(1)},${(padT + plotH).toFixed(1)} Z`
      : "";

  const activePoint = hoverIdx !== null ? coords[hoverIdx] : coords[coords.length - 1];

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-4 text-[var(--text-muted)]">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[var(--chart-line)]" /> Total Intake
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-[var(--chart-hot)]" /> HOT Leads
          </span>
        </div>
        {activePoint && (
          <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 font-mono text-[11px] tabular-nums text-[var(--text-secondary)]">
            {activePoint.pt.date}: <strong className="text-[var(--text-primary)]">{activePoint.pt.total}</strong> total
            {" · "}
            <span className="text-emerald-500">{activePoint.pt.HOT}H</span>
            {" / "}
            <span className="text-amber-400">{activePoint.pt.WARM}W</span>
            {" / "}
            <span className="text-rose-400">{activePoint.pt.COLD}C</span>
          </div>
        )}
      </div>

      <div className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-48 w-full min-w-[320px]"
          role="img"
          aria-label="Lead intake trend chart over UTC dates"
        >
          {yTicks.map((tick) => {
            const ty = padT + plotH - (tick / maxY) * plotH;
            return (
              <g key={tick}>
                <line
                  x1={padL}
                  y1={ty}
                  x2={width - padR}
                  y2={ty}
                  stroke="var(--chart-grid)"
                  strokeDasharray="3 3"
                />
                <text
                  x={padL - 8}
                  y={ty + 4}
                  textAnchor="end"
                  fill="var(--chart-axis)"
                  fontSize="10"
                  fontFamily="var(--font-mono)"
                >
                  {tick}
                </text>
              </g>
            );
          })}

          {points.length > 1 && (
            <>
              <path d={areaPath} fill="var(--chart-line)" opacity="0.12" />
              <path
                d={linePath}
                fill="none"
                stroke="var(--chart-line)"
                strokeWidth="2"
                strokeLinejoin="round"
              />
              <path
                d={hotPath}
                fill="none"
                stroke="var(--chart-hot)"
                strokeWidth="1.75"
                strokeDasharray="4 3"
                strokeLinejoin="round"
              />
            </>
          )}

          {coords.map((c, idx) => {
            const isSel = hoverIdx === idx || (hoverIdx === null && idx === coords.length - 1);
            const showLabel =
              points.length <= 6 || idx === 0 || idx === points.length - 1 || idx % 2 === 0;
            return (
              <g
                key={c.pt.date}
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
                className="cursor-pointer"
              >
                <circle
                  cx={c.x}
                  cy={c.y}
                  r={isSel ? 5 : 3.5}
                  fill="var(--chart-line)"
                  stroke="var(--bg-surface)"
                  strokeWidth="1.5"
                />
                <circle
                  cx={c.x}
                  cy={c.yHot}
                  r={isSel ? 4 : 2.5}
                  fill="var(--chart-hot)"
                  stroke="var(--bg-surface)"
                  strokeWidth="1.5"
                />
                {showLabel && (
                  <text
                    x={c.x}
                    y={height - 8}
                    textAnchor="middle"
                    fill="var(--chart-axis)"
                    fontSize="10"
                    fontFamily="var(--font-mono)"
                  >
                    {c.pt.date.slice(5)}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

export function StackedSegmentedBar({
  segments,
  total,
}: {
  segments: BarDatum[];
  total: number;
}) {
  const safeTotal = Math.max(1, total);
  return (
    <div className="space-y-4">
      <div
        className="flex h-3 w-full overflow-hidden rounded-full bg-[var(--bg-elevated)]"
        role="img"
        aria-label="Lead classification segmented distribution"
      >
        {segments.map((seg) => (
          <div
            key={seg.key}
            title={`${seg.label}: ${seg.value}`}
            style={{
              width: `${(seg.value / safeTotal) * 100}%`,
              backgroundColor: seg.color,
            }}
            className="transition-all duration-200"
          />
        ))}
      </div>
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        {segments.map((seg) => {
          const pct = total > 0 ? ((seg.value / total) * 100).toFixed(1) : "0.0";
          return (
            <div key={seg.key} className="surface-elevated p-3">
              <div className="flex items-center gap-1.5 text-[11px] text-[var(--text-muted)]">
                <span
                  className="h-2 w-2 rounded-xs"
                  style={{ backgroundColor: seg.color }}
                />
                <span>{seg.label}</span>
              </div>
              <p className="mt-1 font-mono text-lg font-semibold tabular-nums text-[var(--text-primary)]">
                {seg.value}
                <span className="ml-1.5 text-xs font-normal text-[var(--text-muted)]">
                  {pct}%
                </span>
              </p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
