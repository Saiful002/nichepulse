"use client";

import Link from "next/link";
import { AlertTriangle, Lock, Sparkles } from "lucide-react";

export function PlanBadge({ planName, status }) {
  const active = status === "active" || status === "trialing" || status === "development";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
        active
          ? "border-emerald-200 bg-emerald-50 text-emerald-800"
          : "border-amber-200 bg-amber-50 text-amber-800"
      }`}
    >
      {planName || "No Plan"} &middot; {(status || "inactive").replace(/_/g, " ")}
    </span>
  );
}

export function UsageProgress({ label, used = 0, limit = 0, percent = 0 }) {
  const barColor =
    percent >= 95 ? "bg-rose-600" : percent >= 80 ? "bg-amber-500" : "bg-brand-700";
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs">
        <span className="font-medium text-slate-700">{label}</span>
        <span className="font-mono text-slate-500">
          {used} / {limit}
        </span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
        <div
          className={`h-full rounded-full transition-all ${barColor}`}
          style={{ width: `${Math.min(100, Math.max(0, percent))}%` }}
        />
      </div>
    </div>
  );
}

export function UpgradePrompt({ title, message }) {
  return (
    <div className="rounded-xl border border-brand-200 bg-brand-50/50 p-5 text-sm">
      <div className="flex items-center gap-2 font-semibold text-brand-900">
        <Lock className="h-4 w-4 text-brand-700" />
        {title || "Upgrade Required"}
      </div>
      <p className="mt-1 text-xs text-slate-600">
        {message || "This capability is available on higher SignalIntel plans."}
      </p>
      <Link
        href="/dashboard/billing"
        className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800"
      >
        <Sparkles className="h-3.5 w-3.5" />
        View Plans &amp; Upgrade
      </Link>
    </div>
  );
}

export function FeatureGate({ entitlements, featureKey, children, fallback = null }) {
  const enabled = Boolean(entitlements?.features?.[featureKey]);
  if (enabled) return children;
  return (
    fallback || (
      <UpgradePrompt
        title={`${featureKey.replace(/_/g, " ")} is locked`}
        message="Upgrade your SignalIntel subscription to unlock this module."
      />
    )
  );
}

export function BillingWarning({ message }) {
  if (!message) return null;
  return (
    <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
      <span>{message}</span>
    </div>
  );
}
