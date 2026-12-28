"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Loader2 } from "lucide-react";
import { apiFetch } from "../../../../lib/api-client";

export default function DataSourceDetailPage({ params }) {
  const { id } = use(params);
  const [source, setSource] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch(`/api/v1/data-sources/${id}`)
      .then((res) => setSource(res.data_source))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) {
    return (
      <div className="flex justify-center py-12">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  if (!source) return <div className="text-sm text-slate-500">Data source not found.</div>;

  const pol = source.current_policy;

  return (
    <div className="max-w-3xl space-y-5">
      <Link
        href="/dashboard/data-sources"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Data Sources
      </Link>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">{source.source_name}</h1>
        <p className="mt-1 text-xs text-slate-500">{source.canonical_url}</p>

        <div className="mt-5 grid gap-4 text-xs sm:grid-cols-2">
          <div>
            <div className="text-slate-400">Source Type</div>
            <div className="font-medium text-slate-900">{source.source_type}</div>
          </div>
          <div>
            <div className="text-slate-400">Collection Method</div>
            <div className="font-medium text-slate-900">{source.collection_method}</div>
          </div>
          <div>
            <div className="text-slate-400">Access Policy Status</div>
            <div className="font-medium capitalize text-slate-900">
              {pol?.access_policy_status || "unknown"}
            </div>
          </div>
          <div>
            <div className="text-slate-400">Reuse Scope</div>
            <div className="font-medium text-slate-900">{pol?.reuse_scope || "unknown"}</div>
          </div>
          <div>
            <div className="text-slate-400">Permitted Methods</div>
            <div className="font-medium text-slate-900">
              {(pol?.allowed_collection_methods || []).join(", ") || "None"}
            </div>
          </div>
          <div>
            <div className="text-slate-400">Permitted Categories</div>
            <div className="font-medium text-slate-900">
              {(pol?.permitted_data_categories || []).join(", ") || "None"}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
