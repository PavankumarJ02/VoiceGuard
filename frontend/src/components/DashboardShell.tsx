"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  FileCheck2,
  LayoutDashboard,
  PhoneCall,
  Shield,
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

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <FileCheck2 className="h-6 w-6 text-indigo-700" aria-hidden="true" />
            <div>
              <span className="text-base font-bold tracking-tight text-slate-900">
                VoiceGuard
              </span>
              <span className="ml-2 rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                Compliance Monitor
              </span>
            </div>
          </div>

          <nav aria-label="Main navigation" className="flex flex-wrap items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-500 ${
                    isActive
                      ? "bg-indigo-50 text-indigo-800"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="text-xs text-slate-600">
            Role:{" "}
            <span className="font-semibold text-slate-900">
              {session?.role || "resolving..."}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">{children}</main>
    </div>
  );
}
