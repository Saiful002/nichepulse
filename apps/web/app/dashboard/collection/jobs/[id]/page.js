"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Loader2 } from "lucide-react";
import { apiFetch } from "../../../../../lib/api-client";
import { useWorkspace } from "../../../../../contexts/workspace-context";

export default function CollectionJobDetailPage({ params }) {
  const { id } = use(params);
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;

  const [job, setJob] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!orgId || !id) return;
    setLoading(true);
    apiFetch(`/api/v1/collection/jobs/${id}`, { organizationId: orgId })
      .then((res) => setJob(res.job))
      .finally(() => setLoading(false));
  }, [orgId, id]);

  if (loading) {
    return (
      <div className="flex justify-center py-12">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  if (!job) {
    return <div className="text-sm text-slate-600">Collection job not found.</div>;
  }

  return (
    <div className="space-y-6">
      <Link
        href="/dashboard/collection"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Data Collection
      </Link>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-lg font-semibold text-slate-900">
              Collection Job · {job.competitor_name}
            </h1>
            <p className="text-xs text-slate-500">
              Source: {job.source_name || job.source_domain} · Type: {job.job_type}
            </p>
          </div>
          <span className="rounded-full bg-brand-50 px-3 py-1 text-xs font-medium capitalize text-brand-700">
            {job.status.replaceAll("_", " ")} ({job.progress_percentage}%)
          </span>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-4 text-xs">
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
            <div className="text-slate-400">Pages Processed</div>
            <div className="mt-0.5 text-base font-semibold text-slate-900">
              {job.pages_processed} / {job.pages_discovered}
            </div>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
            <div className="text-slate-400">Observations</div>
            <div className="mt-0.5 text-base font-semibold text-slate-900">
              {job.observations_created}
            </div>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
            <div className="text-slate-400">Changes Detected</div>
            <div className="mt-0.5 text-base font-semibold text-brand-700">
              {job.changes_detected}
            </div>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
            <div className="text-slate-400">Failed Resources</div>
            <div className="mt-0.5 text-base font-semibold text-rose-700">
              {job.failed_resources}
            </div>
          </div>
        </div>

        {job.error_message ? (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
            <strong>Error ({job.error_code}):</strong> {job.error_message}
          </div>
        ) : null}
      </div>
    </div>
  );
}
