import type { Metadata } from "next";
import { Suspense } from "react";
import { DM_Sans, IBM_Plex_Mono, Syne } from "next/font/google";
import { AppShell } from "@/components/app-shell";
import { ViewerChip } from "@/components/viewer-chip";
import "./globals.css";

const display = Syne({
  variable: "--font-display",
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
});

const body = DM_Sans({
  variable: "--font-body",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

const mono = IBM_Plex_Mono({
  variable: "--font-mono",
  subsets: ["latin"],
  weight: ["400", "500"],
});

export const metadata: Metadata = {
  title: "Playbook — M3 Framework",
  description:
    "Investment framework wireframe: load playbooks, review positions, approve exceptions, supervise paper jobs.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${display.variable} ${body.variable} ${mono.variable} dark h-full`}
    >
      <body className="min-h-full font-[family-name:var(--font-body)]">
        <Suspense fallback={<div className="min-h-screen bg-[var(--pb-void)]" />}>
          <AppShell
            viewer={
              <Suspense fallback={null}>
                <ViewerChip />
              </Suspense>
            }
          >
            {children}
          </AppShell>
        </Suspense>
      </body>
    </html>
  );
}
