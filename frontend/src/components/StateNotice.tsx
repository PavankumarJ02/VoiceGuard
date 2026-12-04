"use client";

import { AlertCircle, Inbox, Loader2, Lock } from "lucide-react";

export function LoadingState({ label = "Loading VoiceGuard data..." }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col items-center justify-center gap-3 rounded-2xl border-2 border-slate-200 bg-white p-12 text-base font-bold text-slate-700 shadow-sm"
    >
      <Loader2 className="h-8 w-8 animate-spin text-blue-600" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({
  message,
  statusCode,
}: {
  message: string;
  statusCode?: number;
}) {
  const isAuth = statusCode === 401 || statusCode === 403;
  return (
    <div
      role="alert"
      className="flex items-start gap-4 rounded-2xl border-2 border-rose-400 bg-rose-50 p-5 text-rose-950 shadow-sm"
    >
      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-rose-600 text-white">
        {isAuth ? (
          <Lock className="h-5 w-5" aria-hidden="true" />
        ) : (
          <AlertCircle className="h-5 w-5" aria-hidden="true" />
        )}
      </div>
      <div>
        <p className="text-base font-extrabold">
          {isAuth ? "Authorization required" : "Unable to load data"}
        </p>
        <p className="mt-1 text-sm font-medium text-rose-900">{message}</p>
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-white p-12 text-center shadow-sm">
      <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-500">
        <Inbox className="h-8 w-8" aria-hidden="true" />
      </div>
      <h3 className="mt-4 text-lg font-extrabold text-slate-950">{title}</h3>
      <p className="mt-1.5 max-w-lg text-sm font-medium text-slate-600">{description}</p>
    </div>
  );
}
