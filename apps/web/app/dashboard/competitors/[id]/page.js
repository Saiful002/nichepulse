"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, ExternalLink, Loader2, Lock, Sparkles } from "lucide-react";
import { apiFetch } from "../../../../lib/api-client";
import { useWorkspace } from "../../../../contexts/workspace-context";

const DIMENSION_LABELS = [
  ["product_similarity", "Product & Service Similarity", 30],
  ["market_overlap", "Target Market Overlap", 25],
  ["audience_similarity", "Target Audience Similarity", 15],
  ["price_similarity", "Price Positioning Similarity", 10],
  ["business_model_similarity", "Business Model Similarity", 10],
  ["niche_similarity", "Industry & Niche Relevance", 10],
];

export default function CompetitorDetailPage({ params }) {
  const { id } = use(params);
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;

  const [tab, setTab] = useState("overview");
  const [competitor, setCompetitor] = useState(null);
  const [discoveryDetails, setDiscoveryDetails] = useState(null);
  const [sources, setSources] = useState([]);
  const [monitoring, setMonitoring] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!orgId || !id) return;
    setLoading(true);
    Promise.all([
      apiFetch(`/api/v1/competitors/${id}`, { organizationId: orgId }),
      apiFetch(`/api/v1/competitors/${id}/discovery-details`, { organizationId: orgId }).catch(
        () => null
      ),
      apiFetch(`/api/v1/source-subscriptions?competitor_id=${id}`, { organizationId: orgId }),
      apiFetch(`/api/v1/competitors/${id}/monitoring`, { organizationId: orgId }),
    ])
      .then(([cRes, dRes, sRes, mRes]) => {
        setCompetitor(cRes.competitor);
        setDiscoveryDetails(dRes?.discovery_details || null);
        setSources(sRes.source_subscriptions || []);
        setMonitoring(mRes.monitoring || []);
      })
      .finally(() => setLoading(false));
  }, [orgId, id]);

  if (loading) {
    return (
      <div className="flex justify-center py-12">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  if (!competitor) {
    return <div className="text-sm text-slate-600">Competitor not found.</div>;
  }

  const isAIDiscovered = competitor.addition_method === "ai_discovery";

  return (
    <div className="space-y-6">
      <Link
        href="/dashboard/competitors"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Competitors
      </Link>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-semibold text-slate-900">{competitor.brand_name}</h1>
              {isAIDiscovered ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-medium text-brand-700">
                  <Sparkles className="h-3 w-3" />
                  AI-Discovered
                </span>
              ) : (
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
                  Manual
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              {competitor.website_url || "No website configured"} · Market:{" "}
              {competitor.market_country_code}
            </p>
          </div>
          <div className="flex items-center gap-2">
            {isAIDiscovered && competitor.relevance_score !== null ? (
              <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
                Relevance: {competitor.relevance_score}/100
              </span>
            ) : null}
            <span className="rounded-full bg-brand-50 px-3 py-1 text-xs font-medium capitalize text-brand-700">
              {competitor.tracking_status.replace("_", " ")}
            </span>
          </div>
        </div>

        <div className="mt-5 flex flex-wrap gap-2 border-b border-slate-100 pb-3">
          {["overview", ...(isAIDiscovered ? ["discovery"] : []), "sources", "monitoring"].map(
            (t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTab(t)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize ${
                  tab === t ? "bg-brand-700 text-white" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {t === "discovery" ? "Why Selected (AI)" : t}
              </button>
            )
          )}
          <span className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-3 py-1.5 text-xs text-slate-400">
            <Lock className="h-3 w-3" />
            Products &amp; Pricing (Milestone 04)
          </span>
        </div>

        {tab === "overview" ? (
          <div className="mt-4 grid gap-4 text-sm sm:grid-cols-2">
            <div>
              <div className="text-xs text-slate-400">Competitor Type</div>
              <div className="font-medium capitalize text-slate-900">
                {competitor.competitor_type}
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Priority</div>
              <div className="font-medium capitalize text-slate-900">{competitor.priority}</div>
            </div>
            <div className="sm:col-span-2">
              <div className="text-xs text-slate-400">Private Workspace Notes</div>
              <div className="mt-1 rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
                {competitor.private_notes || "No private notes recorded."}
              </div>
            </div>
          </div>
        ) : null}

        {tab === "discovery" && isAIDiscovered ? (
          <div className="mt-5 space-y-5">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Why SignalIntel Selected This Competitor
              </h2>
              <p className="mt-1 text-xs text-slate-600">
                {discoveryDetails?.discovery_reason ||
                  competitor.discovery_reason ||
                  "Selected based on weighted evidence-backed market relevance."}
              </p>
              <p className="mt-1 text-[11px] text-slate-400">
                Relevance scores represent a heuristic evaluation of available public evidence, not
                verified revenue, traffic, or market share.
                {discoveryDetails?.discovered_at
                  ? ` Researched on ${new Date(discoveryDetails.discovered_at).toLocaleString()}.`
                  : ""}
              </p>
            </div>

            {/* 6-Dimension Score Breakdown (M03E.48) */}
            <div className="grid gap-3 sm:grid-cols-2">
              {DIMENSION_LABELS.map(([key, label, maxPts]) => {
                const dim = discoveryDetails?.score_breakdown?.[key];
                const pts = dim?.points ?? 0;
                const pct = Math.min(100, Math.round((pts / maxPts) * 100));
                return (
                  <div key={key} className="rounded-xl border border-slate-200 p-3.5 text-xs">
                    <div className="flex items-center justify-between font-medium text-slate-800">
                      <span>{label}</span>
                      <span className="text-brand-700">
                        {pts} / {maxPts}
                      </span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-brand-600"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    {dim?.explanation ? (
                      <p className="mt-2 text-[11px] text-slate-600">{dim.explanation}</p>
                    ) : null}
                  </div>
                );
              })}
            </div>

            {/* Supporting Grounding Evidence */}
            <div>
              <h3 className="text-xs font-semibold text-slate-800">Supporting Source Evidence</h3>
              {discoveryDetails?.supporting_evidence?.length > 0 ? (
                <div className="mt-2 space-y-2">
                  {discoveryDetails.supporting_evidence.map((ev) => (
                    <div
                      key={ev.id}
                      className="rounded-lg border border-slate-200 bg-slate-50/60 p-3 text-xs"
                    >
                      <a
                        href={ev.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-medium text-brand-700 hover:underline"
                      >
                        {ev.source_title || ev.source_url}
                        <ExternalLink className="h-3 w-3" />
                      </a>
                      {ev.supported_claim ? (
                        <p className="mt-1 text-slate-600">{ev.supported_claim}</p>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-1 text-xs text-slate-500">
                  No external evidence links recorded for this competitor.
                </p>
              )}
            </div>
          </div>
        ) : null}

        {tab === "sources" ? (
          <div className="mt-4 space-y-2">
            {sources.length === 0 ? (
              <p className="text-xs text-slate-500">
                No data sources linked to this competitor yet.
              </p>
            ) : (
              sources.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between rounded-lg border border-slate-200 p-3 text-xs"
                >
                  <div>
                    <div className="font-semibold text-slate-900">{s.source_name}</div>
                    <div className="text-slate-500">
                      {s.domain} · {s.source_type} · Policy: {s.policy_status}
                    </div>
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 font-medium ${
                      s.eligible ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
                    }`}
                  >
                    {s.eligible ? "Eligible" : "Ineligible"}
                  </span>
                </div>
              ))
            )}
          </div>
        ) : null}

        {tab === "monitoring" ? (
          <div className="mt-4 divide-y divide-slate-100">
            {monitoring.map((m) => (
              <div
                key={m.intelligence_category_id}
                className="flex items-center justify-between py-2.5 text-xs"
              >
                <div>
                  <span className="font-medium text-slate-900">{m.category_name}</span>{" "}
                  <span className="text-slate-400">({m.source_of_truth.replace("_", " ")})</span>
                </div>
                <div className="text-slate-600">
                  {m.is_enabled ? `${m.desired_frequency} · ${m.importance}` : "Disabled"}
                </div>
              </div>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}
