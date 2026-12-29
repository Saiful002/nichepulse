"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  ExternalLink,
  FileText,
  Loader2,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { apiFetch } from "../../../../../lib/api-client";
import { useWorkspace } from "../../../../../contexts/workspace-context";

export default function InsightDetailPage() {
  const params = useParams();
  const insightId = params?.id;
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;

  const [insight, setInsight] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!orgId || !insightId) return;
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await apiFetch(`/api/v1/intelligence/insights/${insightId}`, {
          organizationId: orgId,
        });
        if (active) setInsight(res.insight || null);
      } catch (err) {
        if (active) setError(err.message);
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [orgId, insightId]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  if (error || !insight) {
    return (
      <div className="space-y-4">
        <Link
          href="/dashboard/intelligence"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-brand-700 hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Market Intelligence
        </Link>
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {error || "Insight not found."}
        </div>
      </div>
    );
  }

  const details = insight.insight_details || {};
  const observedFacts = details.observed_facts || [];
  const calculatedMetrics = details.calculated_metrics || {};
  const limitations = details.limitations || [];

  return (
    <div className="space-y-6">
      <Link
        href="/dashboard/intelligence"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-brand-700 hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Market Intelligence
      </Link>

      <div className="rounded-2xl border border-slate-200 bg-white p-6">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded bg-slate-100 px-2.5 py-0.5 font-medium capitalize text-slate-700">
            {insight.insight_category.replace(/_/g, " ")}
          </span>
          <span className="rounded bg-brand-50 px-2.5 py-0.5 font-medium capitalize text-brand-800">
            Priority: {insight.priority}
          </span>
          <span className="rounded bg-emerald-50 px-2.5 py-0.5 font-medium text-emerald-700">
            {insight.evidence_support_level.replace(/_/g, " ")}
          </span>
          <span className="rounded bg-slate-100 px-2.5 py-0.5 text-slate-600">
            Relevance: {insight.relevance_score}/100
          </span>
          <span className="rounded bg-slate-100 px-2.5 py-0.5 text-slate-600">
            v{insight.version}
          </span>
        </div>

        <h1 className="mt-3 text-xl font-bold text-slate-900">{insight.insight_title}</h1>
        <p className="mt-2 text-sm leading-relaxed text-slate-600">{insight.insight_summary}</p>

        <div className="mt-4 flex flex-wrap gap-4 border-t border-slate-100 pt-3 text-xs text-slate-500">
          {insight.competitor_name ? (
            <span>
              Competitor: <strong className="text-slate-800">{insight.competitor_name}</strong>
            </span>
          ) : null}
          {insight.product_name ? (
            <span>
              Product: <strong className="text-slate-800">{insight.product_name}</strong>
            </span>
          ) : null}
          <span>
            Analysis Window:{" "}
            <strong>
              {new Date(insight.analysis_period_start).toLocaleDateString()} –{" "}
              {new Date(insight.analysis_period_end).toLocaleDateString()}
            </strong>
          </span>
        </div>
      </div>

      {/* Observed Facts & Calculated Metrics */}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
            Observed Facts (Deterministic)
          </h2>
          {observedFacts.length === 0 ? (
            <p className="mt-2 text-xs text-slate-500">No discrete fact list recorded.</p>
          ) : (
            <ul className="mt-2 list-disc space-y-1.5 pl-4 text-xs text-slate-700">
              {observedFacts.map((fact, idx) => (
                <li key={idx}>{fact}</li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
            <FileText className="h-4 w-4 text-brand-700" />
            Calculated Metrics
          </h2>
          {Object.keys(calculatedMetrics).length === 0 ? (
            <p className="mt-2 text-xs text-slate-500">No numeric metrics attached.</p>
          ) : (
            <dl className="mt-2 space-y-1.5 text-xs">
              {Object.entries(calculatedMetrics).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-2 border-b border-slate-100 pb-1">
                  <dt className="capitalize text-slate-500">{k.replace(/_/g, " ")}</dt>
                  <dd className="font-mono font-medium text-slate-800">
                    {typeof v === "object" ? JSON.stringify(v) : String(v)}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </div>

      {/* AI Interpretation */}
      {details.ai_interpretation || details.potential_implication ? (
        <div className="rounded-xl border border-brand-200 bg-brand-50/40 p-5">
          <h2 className="flex items-center gap-1.5 text-sm font-semibold text-brand-900">
            <Sparkles className="h-4 w-4 text-brand-700" />
            AI Semantic Interpretation (Gemini)
          </h2>
          {details.ai_interpretation ? (
            <p className="mt-2 text-xs leading-relaxed text-slate-700">
              {details.ai_interpretation}
            </p>
          ) : null}
          {details.potential_implication ? (
            <p className="mt-2 text-xs leading-relaxed text-slate-600">
              <strong>Potential Implication:</strong> {details.potential_implication}
            </p>
          ) : null}
        </div>
      ) : null}

      {/* Limitations */}
      {limitations.length > 0 ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-800">
          <div className="flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="h-4 w-4" />
            Data Limitations &amp; Caveats
          </div>
          <ul className="mt-1.5 list-disc space-y-1 pl-4">
            {limitations.map((lim, idx) => (
              <li key={idx}>{lim}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {/* Traceable Evidence Links */}
      <div className="rounded-xl border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">
          Traceable Supporting Evidence ({insight.evidence?.length || 0})
        </h2>
        {!insight.evidence || insight.evidence.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">
            No external source URLs linked (this may be a data-limitation notice).
          </p>
        ) : (
          <div className="mt-3 divide-y divide-slate-100">
            {insight.evidence.map((ev) => (
              <div key={ev.id} className="py-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-slate-800">{ev.supported_claim}</span>
                  <span className="text-[11px] text-slate-400">
                    Observed {new Date(ev.observed_at).toLocaleString()}
                  </span>
                </div>
                <p className="mt-1 text-slate-600">{ev.evidence_summary}</p>
                {ev.source_url ? (
                  <a
                    href={ev.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-1 inline-flex items-center gap-1 text-[11px] font-medium text-brand-700 hover:underline"
                  >
                    {ev.source_url}
                    <ExternalLink className="h-3 w-3" />
                  </a>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
