"use client";

import Link from "next/link";
import { Building2, Calendar, Lock, ShieldCheck, Users } from "lucide-react";
import { useAuth } from "../../contexts/auth-context";
import { useWorkspace } from "../../contexts/workspace-context";

export default function DashboardOverviewPage() {
  const { user } = useAuth();
  const { activeWorkspace } = useWorkspace();

  const createdDate = activeWorkspace?.created_at
    ? new Date(activeWorkspace.created_at).toLocaleDateString()
    : "—";

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">
          Welcome back, {user?.full_name}
        </h1>
        <p className="mt-1 text-sm text-slate-500">
          Your workspace is isolated with server-verified multi-tenancy and PostgreSQL Row-Level
          Security.
        </p>

        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-4">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
              <Building2 className="h-4 w-4 text-brand-700" />
              Workspace
            </div>
            <div className="mt-2 truncate text-base font-semibold text-slate-900">
              {activeWorkspace?.name || "—"}
            </div>
            <div className="text-xs text-slate-500">{activeWorkspace?.slug || ""}</div>
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-4">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
              <ShieldCheck className="h-4 w-4 text-brand-700" />
              Your Role
            </div>
            <div className="mt-2 text-base font-semibold capitalize text-slate-900">
              {activeWorkspace?.current_user_role || "—"}
            </div>
            <div className="text-xs text-slate-500">
              {activeWorkspace?.permissions?.length || 0} active permissions
            </div>
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-4">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
              <Users className="h-4 w-4 text-brand-700" />
              Active Members
            </div>
            <div className="mt-2 text-base font-semibold text-slate-900">
              {activeWorkspace?.member_count ?? "—"}
            </div>
            <Link
              href="/dashboard/settings/team"
              className="text-xs font-medium text-brand-700 hover:underline"
            >
              Manage team
            </Link>
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-4">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
              <Calendar className="h-4 w-4 text-brand-700" />
              Workspace Created
            </div>
            <div className="mt-2 text-base font-semibold text-slate-900">{createdDate}</div>
            <div className="text-xs text-slate-500">
              {activeWorkspace?.country_code} · {activeWorkspace?.default_currency}
            </div>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-dashed border-slate-300 bg-white/70 p-6">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <Lock className="h-4 w-4 text-slate-400" />
          Upcoming Intelligence Modules (Milestones 03–06)
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Competitor tracking, permitted source monitoring, Gemini evidence analysis, and weekly
          reports will activate in subsequent milestones.
        </p>
      </div>
    </div>
  );
}
