"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  Circle,
  Database,
  Lock,
  Sliders,
  Sparkles,
  Target,
  Users,
} from "lucide-react";
import { apiFetch } from "../../lib/api-client";
import { useAuth } from "../../contexts/auth-context";
import { useWorkspace } from "../../contexts/workspace-context";

export default function DashboardOverviewPage() {
  const { user } = useAuth();
  const { activeWorkspace } = useWorkspace();
  const [onboarding, setOnboarding] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!activeWorkspace?.id) return;
    setLoading(true);
    apiFetch("/api/v1/onboarding/status", { organizationId: activeWorkspace.id })
      .then((res) => setOnboarding(res.onboarding))
      .catch(() => setOnboarding(null))
      .finally(() => setLoading(false));
  }, [activeWorkspace?.id]);

  const readiness = onboarding?.readiness;
  const summary = readiness?.summary || {};
  const checks = readiness?.checks || {};

  const checklist = [
    {
      label: "Complete business profile & objectives",
      done: Boolean(checks.business_profile_valid),
      href: "/dashboard/business-profile",
    },
    {
      label: "Configure primary market & currency",
      done: Boolean(checks.primary_market_configured),
      href: "/dashboard/settings/markets",
    },
    {
      label: "Register your own brand identity",
      done: Boolean(checks.own_brand_configured),
      href: "/dashboard/brands",
    },
    {
      label: "Add at least one tracked competitor",
      done: Boolean(checks.competitors_configured),
      href: "/dashboard/competitors",
    },
    {
      label: "Review intelligence monitoring preferences",
      done: Boolean(checks.monitoring_preferences_enabled),
      href: "/dashboard/settings/monitoring",
    },
    {
      label: "Configure an approved eligible data source",
      done: Boolean(checks.eligible_source_available),
      href: "/dashboard/data-sources",
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">
            Welcome back, {user?.full_name}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Workspace: <strong>{activeWorkspace?.name}</strong> · Onboarding status:{" "}
            <span className="font-medium capitalize text-brand-700">
              {onboarding?.status?.replace("_", " ") || "loading"}
            </span>
          </p>
        </div>
        <Link
          href="/onboarding/business-setup"
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-brand-700 px-4 py-2.5 text-xs font-medium text-white shadow-sm hover:bg-brand-600"
        >
          <Sparkles className="h-4 w-4" />
          {onboarding?.status === "completed" ? "Review Setup Wizard" : "Continue Business Setup"}
        </Link>
      </div>

      {/* Real Configuration Metrics */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <Target className="h-4 w-4 text-brand-700" />
            Configured Competitors
          </div>
          <div className="mt-2 text-2xl font-semibold text-slate-900">
            {loading ? "—" : (summary.competitor_count ?? 0)}
          </div>
          <Link href="/dashboard/competitors" className="text-xs font-medium text-brand-700 hover:underline">
            Manage competitors
          </Link>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <Database className="h-4 w-4 text-brand-700" />
            Data Sources (Eligible)
          </div>
          <div className="mt-2 text-2xl font-semibold text-slate-900">
            {loading
              ? "—"
              : `${summary.configured_source_count ?? 0} (${summary.eligible_source_count ?? 0})`}
          </div>
          <div className="text-xs text-slate-500">
            {summary.pending_review_count ?? 0} pending review request(s)
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <Sliders className="h-4 w-4 text-brand-700" />
            Enabled Categories
          </div>
          <div className="mt-2 text-2xl font-semibold text-slate-900">
            {loading ? "—" : (summary.enabled_category_count ?? 0)}
          </div>
          <Link href="/dashboard/settings/monitoring" className="text-xs font-medium text-brand-700 hover:underline">
            Edit preferences
          </Link>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
            <Users className="h-4 w-4 text-brand-700" />
            Profile Completeness
          </div>
          <div className="mt-2 text-2xl font-semibold text-slate-900">
            {loading ? "—" : `${summary.profile_completeness_pct ?? 0}%`}
          </div>
          <div className="text-xs text-slate-500">
            {activeWorkspace?.member_count ?? 1} active team member(s)
          </div>
        </div>
      </div>

      {/* Setup Checklist */}
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Configuration Readiness Checklist
            </h2>
            <p className="text-xs text-slate-500">
              Collection Config Ready:{" "}
              <strong>{readiness?.collection_config_ready ? "Yes" : "Not yet"}</strong> · Live
              Automated Collection: <strong>Scheduled for Milestone 04</strong>
            </p>
          </div>
        </div>

        <div className="mt-4 divide-y divide-slate-100">
          {checklist.map((item) => (
            <Link
              key={item.label}
              href={item.href}
              className="flex items-center justify-between py-3 text-sm transition hover:bg-slate-50"
            >
              <div className="flex items-center gap-3">
                {item.done ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                ) : (
                  <Circle className="h-4 w-4 text-slate-300" />
                )}
                <span className={item.done ? "text-slate-600 line-through" : "font-medium text-slate-800"}>
                  {item.label}
                </span>
              </div>
              <ArrowRight className="h-4 w-4 text-slate-400" />
            </Link>
          ))}
        </div>
      </div>

      <div className="rounded-2xl border border-dashed border-slate-300 bg-white/70 p-5">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <Lock className="h-4 w-4 text-slate-400" />
          Live Collection &amp; Gemini Intelligence Reports (Milestones 04–06)
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Your saved business configuration, competitors, approved sources, and monitoring
          preferences will feed the collection workers and Gemini analysis engine once activated in
          Milestones 04–06.
        </p>
      </div>
    </div>
  );
}
