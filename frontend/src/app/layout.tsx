import type { Metadata } from "next";
import "./globals.css";

import { DashboardShell } from "@/components/DashboardShell";

export const metadata: Metadata = {
  title: "VoiceGuard Compliance Dashboard",
  description: "AI Voice Agent Safety & Compliance Monitoring Platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <DashboardShell>{children}</DashboardShell>
      </body>
    </html>
  );
}
