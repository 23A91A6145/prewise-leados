"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  BarChart3,
  Inbox,
  LayoutDashboard,
  Lock,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  Send,
  ShieldAlert,
  Sun,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/leads", label: "CRM Leads", icon: Inbox },
  { href: "/reviews", label: "Human Reviews", icon: ShieldAlert },
  { href: "/outbox", label: "Outbox", icon: Send },
  { href: "/evaluation", label: "Evaluation", icon: BarChart3 },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [dark, setDark] = useState(true);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("prewise-theme");
    const isDark = savedTheme !== "light";
    setDark(isDark);
    document.documentElement.classList.toggle("dark", isDark);

    const savedRail = window.localStorage.getItem("prewise-sidebar-collapsed");
    if (savedRail === "true") {
      setCollapsed(true);
    }
  }, []);

  function toggleTheme() {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    window.localStorage.setItem("prewise-theme", next ? "dark" : "light");
  }

  function toggleSidebar() {
    const next = !collapsed;
    setCollapsed(next);
    window.localStorage.setItem("prewise-sidebar-collapsed", String(next));
  }

  const activeLabel =
    NAV_ITEMS.find((item) =>
      item.href === "/" ? pathname === "/" : pathname.startsWith(item.href),
    )?.label ?? "Workspace";

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {/* Desktop Left Navigation Rail */}
      <aside
        aria-label="Sidebar Navigation"
        className={`fixed inset-y-0 left-0 z-30 hidden flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] transition-[width] duration-150 lg:flex ${
          collapsed ? "w-16" : "w-56"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-[var(--border-subtle)] px-3.5">
          <Link href="/" className="flex min-w-0 items-center gap-2.5 focus:outline-none">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[var(--accent-primary)] font-mono text-xs font-bold text-white">
              PL
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold tracking-tight text-[var(--text-primary)]">
                  Prewise LeadOS
                </p>
                <p className="truncate text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                  Lead Operations
                </p>
              </div>
            )}
          </Link>
          {!collapsed && (
            <button
              type="button"
              onClick={toggleSidebar}
              aria-label="Collapse sidebar"
              title="Collapse sidebar"
              className="rounded-md p-1 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] focus:outline-none focus:ring-1 focus:ring-[var(--accent-primary)]"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          )}
        </div>

        <nav aria-label="Primary" className="flex-1 space-y-1 px-2.5 py-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive =
              item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={isActive ? "page" : undefined}
                title={collapsed ? item.label : undefined}
                className={`flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs sm:text-sm font-medium transition-colors duration-150 focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)] ${
                  collapsed ? "justify-center" : ""
                } ${
                  isActive
                    ? "bg-[var(--accent-soft)] text-[var(--accent-primary)]"
                    : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[var(--border-subtle)] p-2.5">
          {collapsed ? (
            <button
              type="button"
              onClick={toggleSidebar}
              aria-label="Expand sidebar"
              title="Expand sidebar"
              className="flex w-full justify-center rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
            >
              <PanelLeftOpen className="h-4 w-4" />
            </button>
          ) : (
            <div className="surface-elevated p-3 text-xs">
              <div className="flex items-center gap-1.5 font-medium text-[var(--text-primary)]">
                <Lock className="h-3.5 w-3.5 text-emerald-500" />
                Server-Auth &amp; Masked PII
              </div>
              <p className="mt-1 text-[11px] leading-relaxed text-[var(--text-muted)]">
                Simulated delivery mode. Keys remain server-only.
              </p>
            </div>
          )}
        </div>
      </aside>

      {/* Main Column */}
      <div
        className={`flex min-h-screen flex-col transition-[padding] duration-150 ${
          collapsed ? "lg:pl-16" : "lg:pl-56"
        }`}
      >
        <header className="sticky top-0 z-20 h-14 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]/95 backdrop-blur">
          <div className="mx-auto flex h-full max-w-7xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
            <div className="flex items-center gap-2.5">
              <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[var(--accent-primary)] font-mono text-xs font-bold text-white lg:hidden">
                PL
              </div>
              <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                <span className="font-semibold text-[var(--text-primary)] lg:hidden">
                  Prewise LeadOS
                </span>
                <span className="hidden font-medium text-[var(--text-secondary)] lg:inline">
                  {activeLabel}
                </span>
                <span className="hidden text-[var(--border-strong)] sm:inline">/</span>
                <span className="hidden items-center gap-1.5 text-[11px] text-[var(--text-muted)] sm:inline-flex">
                  Deterministic Guardrails · Allowlisted API Proxy
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <span className="hidden items-center gap-1.5 rounded-md border border-amber-500/25 bg-amber-500/10 px-2.5 py-1 text-[11px] font-medium text-amber-700 sm:inline-flex dark:text-amber-300">
                Simulated Delivery
              </span>

              <button
                type="button"
                onClick={toggleTheme}
                aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:border-[var(--border-strong)] hover:text-[var(--text-primary)] focus:outline-none focus:ring-2 focus:ring-[var(--accent-primary)]"
              >
                {dark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
                <span className="hidden sm:inline">{dark ? "Light" : "Dark"}</span>
              </button>

              <button
                type="button"
                onClick={() => setMobileOpen((prev) => !prev)}
                aria-label="Toggle navigation menu"
                aria-expanded={mobileOpen}
                className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-1.5 text-[var(--text-secondary)] lg:hidden"
              >
                {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
              </button>
            </div>
          </div>

          {mobileOpen && (
            <nav
              aria-label="Mobile Navigation"
              className="border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-3 lg:hidden"
            >
              <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
                {NAV_ITEMS.map((item) => {
                  const Icon = item.icon;
                  const isActive =
                    item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      aria-current={isActive ? "page" : undefined}
                      onClick={() => setMobileOpen(false)}
                      className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium ${
                        isActive
                          ? "bg-[var(--accent-soft)] text-[var(--accent-primary)]"
                          : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]"
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </div>
            </nav>
          )}
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
