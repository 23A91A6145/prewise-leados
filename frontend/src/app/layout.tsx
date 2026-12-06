import type { Metadata } from "next";

import { AppShell } from "@/components/AppShell";

import "./globals.css";

export const metadata: Metadata = {
  title: "Prewise LeadOS — AI Lead Qualification & Operations",
  description:
    "Deterministic B2B lead qualification, safety guardrails, human-handover review queue, simulated outbox monitor, and evaluation console.",
};

const THEME_INIT_SCRIPT = `(function(){try{var s=localStorage.getItem('prewise-theme');var d=s!=='light';document.documentElement.classList.toggle('dark',d);}catch(e){}})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="antialiased">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
