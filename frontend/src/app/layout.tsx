import type { Metadata } from "next";
import Link from "next/link";
import { ShieldCheck } from "lucide-react";

import "./globals.css";

export const metadata: Metadata = {
  title: "Prewise LeadOS — Operations Dashboard",
  description:
    "Lead intake, deterministic qualification, human review, simulated outbox, and evaluation console.",
};

const NAV_ITEMS = [
  { href: "/", label: "Overview" },
  { href: "/leads", label: "Leads" },
  { href: "/reviews", label: "Human Reviews" },
  { href: "/outbox", label: "Outbox" },
  { href: "/evaluation", label: "Evaluation" },
];

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-50 text-slate-900 antialiased">
        <header className="border-b border-slate-200 bg-white">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-sm font-bold text-white">
                PL
              </div>
              <div>
                <p className="text-sm font-semibold text-slate-900">Prewise LeadOS</p>
                <p className="text-xs text-slate-500">Lead Qualification &amp; Handover Console</p>
              </div>
            </div>

            <nav aria-label="Primary" className="flex flex-wrap items-center gap-1.5">
              {NAV_ITEMS.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className="rounded-md px-3 py-1.5 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900"
                >
                  {item.label}
                </Link>
              ))}
            </nav>

            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
              Simulated Outbox · Privacy-Safe
            </span>
          </div>
        </header>

        <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
      </body>
    </html>
  );
}
