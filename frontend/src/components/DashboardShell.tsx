"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  LayoutDashboard,
  PhoneCall,
  Shield,
  ShieldCheck,
  UserCheck,
} from "lucide-react";

import { fetchSession } from "@/lib/api";
import type { DashboardSession } from "@/lib/types";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/calls", label: "Call Explorer", icon: PhoneCall },
  { href: "/policies", label: "Policies", icon: Shield },
  { href: "/system-health", label: "System Health", icon: Activity },
  { href: "/benchmarks", label: "Benchmarks", icon: BarChart3 },
];

const ROLE_LABELS: Record<string, string> = {
  compliance_reviewer: "Compliance Reviewer",
  compliance_admin: "Compliance Admin",
  system_admin: "System Admin",
};

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [session, setSession] = useState<DashboardSession | null>(null);

  useEffect(() => {
    let active = true;
    fetchSession()
      .then((s) => {
        if (active) setSession(s);
      })
      .catch(() => {
        if (active) setSession(null);
      });
    return () => {
      active = false;
    };
  }, []);

  const roleLabel = session?.role ? ROLE_LABELS[session.role] || session.role : "Connecting...";

  return (
    <div className="min-h-screen bg-[#f1f3f7] text-slate-950">
      <div className="border-b border-blue-500/40 bg-blue-700 px-4 py-2 text-center text-white">
        <p className="mx-auto max-w-7xl text-xs font-black uppercase tracking-widest sm:text-sm">
          Company Assignment — AI Voice Agent Safety &amp; Compliance Verification
        </p>
      </div>
      <header className="sticky top-0 z-30 border-b-4 border-blue-600 bg-slate-950 text-white shadow-lg">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6">
          <Link href="/" className="flex items-center gap-3 group focus:outline-none">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 text-white shadow-md ring-2 ring-blue-400/40 transition-transform group-hover:scale-105">
              <ShieldCheck className="h-6 w-6 stroke-[2.4]" aria-hidden="true" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xl font-black tracking-tight text-white">
                  VOICEGUARD
                </span>
                <span className="rounded-md bg-emerald-500/20 px-2 py-0.5 text-[11px] font-extrabold uppercase tracking-wider text-emerald-300 ring-1 ring-emerald-400/40">
                  Live Desk
                </span>
              </div>
              <p className="text-xs font-medium text-slate-400">
                Enterprise Voice Safety &amp; Compliance Operations
              </p>
            </div>
          </Link>

          <nav aria-label="Main navigation" className="flex flex-wrap items-center gap-1.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-bold tracking-tight transition-all focus:outline-none focus:ring-2 focus:ring-blue-400 ${
                    isActive
                      ? "bg-blue-600 text-white shadow-md ring-1 ring-blue-400"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4 stroke-[2.3]" aria-hidden="true" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="flex items-center gap-2.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2">
            <UserCheck className="h-4 w-4 text-blue-400" aria-hidden="true" />
            <div className="text-left leading-tight">
              <p className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Signed In As
              </p>
              <p className="text-xs font-extrabold text-white">{roleLabel}</p>
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">{children}</main>
    </div>
  );
}
