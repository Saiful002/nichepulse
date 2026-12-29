"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Brain,
  CheckCircle2,
  Clock,
  Compass,
  DollarSign,
  ExternalLink,
  Lightbulb,
  Loader2,
  Megaphone,
  MessageSquareWarning,
  PackagePlus,
  Play,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  Truck,
  X,
  XCircle,
} from "lucide-react";
import { apiFetch } from "../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../lib/permissions";
import { useWorkspace } from "../../../contexts/workspace-context";

const ALL_CATEGORIES = [
  { key: "market_trend", label: "Market Trends" },
  { key: "pricing", label: "Pricing Intelligence" },
  { key: "product_launch", label: "Product Launches" },
  { key: "customer_sentiment", label: "Sentiment & Complaints" },
  { key: "product_opportunity", label: "Product Opportunities" },
  { key: "advertising", label: "Advertising" },
  { key: "supplier", label: "Suppliers" },
  { key: "competitor_strategy", label: "Competitor Strategy" },
  { key: "strategic_recommendation", label: "Strategic Recommendations" },
];

const WORKFLOW_STATUSES = ["new", "saved", "in_review", "accepted", "dismissed", "completed"];

function badgeColor(priority) {
  switch (priority) {
    case "critical":
      return "bg-rose-100 text-rose-800 border-rose-200";
    case "high":
      return "bg-amber-100 text-amber-800 border-amber-200";
    case "medium":
      return "bg-sky-100 text-sky-800 border-sky-200";
    case "low":
      return "bg-slate-100 text-slate-700 border-slate-200";
    default:
      return "bg-slate-50 text-slate-600 border-slate-200";
  }
}

function supportLabel(level) {
  switch (level) {
    case "high_evidence_support":
      return { text: "High Evidence", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" };
    case "moderate_evidence_support":
      return { text: "Moderate Evidence", cls: "bg-sky-50 text-sky-700 border-sky-200" };
    case "limited_evidence_support":
      return { text: "Limited Evidence", cls: "bg-amber-50 text-amber-700 border-amber-200" };
    default:
      return { text: "Insufficient Evidence", cls: "bg-slate-100 text-slate-600 border-slate-200" };
  }
}

function runStatusBadge(status) {
  switch (status) {
    case "completed":
      return "bg-emerald-50 text-emerald-700 border-emerald-200";
    case "completed_with_warnings":
      return "bg-amber-50 text-amber-700 border-amber-200";
    case "running":
    case "queued":
      return "bg-sky-50 text-sky-700 border-sky-200";
    case "failed":
      return "bg-rose-50 text-rose-700 border-rose-200";
    default:
      return "bg-slate-100 text-slate-600 border-slate-200";
  }
}

export default function IntelligenceDashboardPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canReview = hasPermission(activeWorkspace, PERMISSIONS.INTELLIGENCE_REVIEW);

  const [tab, setTab] = useState("insights");
  const [overview, setOverview] = useState(null);
  const [insights, setInsights] = useState([]);
  const [trends, setTrends] = useState([]);
  const [sentimentData, setSentimentData] = useState({ sentiment_analyses: [], insights: [] });
  const [opportunities, setOpportunities] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [runs, setRuns] = useState([]);
  const [markets, setMarkets] = useState([]);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  // Run Analysis modal
  const [showRunModal, setShowRunModal] = useState(false);
  const [runType, setRunType] = useState("full_analysis");
  const [selectedMarketId, setSelectedMarketId] = useState("");
  const [periodStart, setPeriodStart] = useState("");
  const [periodEnd, setPeriodEnd] = useState("");
  const [selectedCategories, setSelectedCategories] = useState(
    ALL_CATEGORIES.map((c) => c.key)
  );
  const [submitting, setSubmitting] = useState(false);

  const loadAll = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    setError(null);
    try {
      const catQs = categoryFilter ? `&category=${encodeURIComponent(categoryFilter)}` : "";
      const [ovRes, insRes, trRes, sentRes, oppRes, recRes, runRes, mktRes] = await Promise.all([
        apiFetch("/api/v1/intelligence/overview", { organizationId: orgId }),
        apiFetch(`/api/v1/intelligence/insights?page_size=50${catQs}`, {
          organizationId: orgId,
        }),
        apiFetch("/api/v1/intelligence/trends", { organizationId: orgId }),
        apiFetch("/api/v1/intelligence/sentiment", { organizationId: orgId }),
        apiFetch("/api/v1/intelligence/opportunities", { organizationId: orgId }),
        apiFetch("/api/v1/intelligence/recommendations", { organizationId: orgId }),
        apiFetch("/api/v1/intelligence/runs?page_size=20", { organizationId: orgId }),
        apiFetch("/api/v1/markets", { organizationId: orgId }),
      ]);
      setOverview(ovRes.overview || null);
      setInsights(insRes.insights || []);
      setTrends(trRes.trends || []);
      setSentimentData({
        sentiment_analyses: sentRes.sentiment_analyses || [],
        insights: sentRes.insights || [],
      });
      setOpportunities(oppRes.opportunities || []);
      setRecommendations(recRes.recommendations || []);
      setRuns(runRes.runs || []);
      const mList = mktRes.markets || [];
      setMarkets(mList);
      if (!selectedMarketId && mList.length > 0) {
        const primary = mList.find((m) => m.is_primary) || mList[0];
        setSelectedMarketId(primary.id);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgId, categoryFilter, selectedMarketId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  function toggleCategory(key) {
    setSelectedCategories((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  }

  async function handleStartRun(e) {
    e.preventDefault();
    if (selectedCategories.length === 0) {
      setError("Select at least one intelligence category.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const body = {
        run_type: runType,
        categories: selectedCategories,
      };
      if (selectedMarketId) body.market_id = selectedMarketId;
      if (periodStart && periodEnd) {
        body.analysis_period = { start: periodStart, end: periodEnd };
      }
      await apiFetch("/api/v1/intelligence/runs", {
        method: "POST",
        organizationId: orgId,
        body,
      });
      setShowRunModal(false);
      setNotice("Market intelligence analysis queued. Refresh shortly to inspect generated insights.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCancelRun(runId) {
    setError(null);
    try {
      await apiFetch(`/api/v1/intelligence/runs/${runId}/cancel`, {
        method: "POST",
        organizationId: orgId,
      });
      setNotice("Intelligence run cancelled.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleOpportunityStatus(oppId, nextStatus) {
    setError(null);
    try {
      await apiFetch(`/api/v1/intelligence/opportunities/${oppId}`, {
        method: "PATCH",
        organizationId: orgId,
        body: { status: nextStatus },
      });
      setOpportunities((prev) =>
        prev.map((o) => (o.id === oppId ? { ...o, status: nextStatus } : o))
      );
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRecommendationStatus(recId, nextStatus) {
    setError(null);
    try {
      await apiFetch(`/api/v1/intelligence/recommendations/${recId}`, {
        method: "PATCH",
        organizationId: orgId,
        body: { status: nextStatus },
      });
      setRecommendations((prev) =>
        prev.map((r) => (r.id === recId ? { ...r, status: nextStatus } : r))
      );
    } catch (err) {
      setError(err.message);
    }
  }

  const coverage = overview?.data_coverage || {};
  const pricingInsights = insights.filter((i) => i.insight_category === "pricing");
  const launchInsights = insights.filter((i) => i.insight_category === "product_launch");
  const adInsights = insights.filter((i) => i.insight_category === "advertising");
  const supplierInsights = insights.filter((i) => i.insight_category === "supplier");

  const tabs = [
    { key: "insights", label: `All Insights (${insights.length})`, icon: Brain },
    { key: "trends", label: `Trends (${trends.length})`, icon: TrendingUp },
    { key: "pricing", label: `Pricing (${pricingInsights.length})`, icon: DollarSign },
    { key: "launches", label: `Launches (${launchInsights.length})`, icon: PackagePlus },
    { key: "sentiment", label: "Sentiment & Complaints", icon: MessageSquareWarning },
    { key: "opportunities", label: `Opportunities (${opportunities.length})`, icon: Lightbulb },
    { key: "ads_suppliers", label: "Ads & Suppliers", icon: Megaphone },
    {
      key: "recommendations",
      label: `Recommendations (${recommendations.length})`,
      icon: Compass,
    },
    { key: "runs", label: `Run History (${runs.length})`, icon: Clock },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Market Intelligence &amp; Insights
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Evidence-backed competitive trends, pricing shifts, product opportunities, and
            Gemini-assisted strategic recommendations.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={loadAll}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          {canReview ? (
            <button
              type="button"
              onClick={() => setShowRunModal(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-brand-800"
            >
              <Play className="h-3.5 w-3.5" />
              Run Intelligence Analysis
            </button>
          ) : null}
        </div>
      </div>

      {error ? (
        <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {notice ? (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{notice}</span>
        </div>
      ) : null}

      {/* KPI Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Total Insights</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            {overview?.total_insights ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {overview?.high_priority_insights ?? 0} high / critical priority
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Product Opportunities</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            {overview?.total_opportunities ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Scored 0-100 across 6 deterministic criteria
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Evidence Coverage</div>
          <div className="mt-1 text-2xl font-bold text-slate-900">
            {coverage.valid_observations ?? 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {coverage.monitored_competitors ?? 0} competitors &middot;{" "}
            {coverage.approved_sources ?? 0} approved sources
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Latest Run</div>
          <div className="mt-1 flex items-center gap-2">
            {overview?.latest_run ? (
              <span
                className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${runStatusBadge(
                  overview.latest_run.status
                )}`}
              >
                {overview.latest_run.status.replace(/_/g, " ")}
              </span>
            ) : (
              <span className="text-sm font-medium text-slate-400">No runs yet</span>
            )}
          </div>
          <div className="mt-1.5 text-xs text-slate-500">
            {overview?.latest_run
              ? `${overview.latest_run.insight_count} insights, ${overview.latest_run.recommendation_count} recs`
              : "Trigger your first analysis above"}
          </div>
        </div>
      </div>

      {/* Data Coverage & Scope Banner */}
      {coverage.scope_disclaimer ? (
        <div className="rounded-xl border border-slate-200 bg-slate-50/80 px-4 py-3 text-xs text-slate-600">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 font-medium text-slate-800">
              <ShieldCheck className="h-4 w-4 text-brand-700" />
              Evidence Scope &amp; Coverage Notice
            </span>
            <span>
              Products with price history: <strong>{coverage.products_with_price_history ?? 0}</strong>{" "}
              &middot; Missing sources:{" "}
              <strong>
                {(coverage.missing_evidence_categories || []).join(", ") || "None"}
              </strong>
            </span>
          </div>
          <p className="mt-1 text-slate-500">{coverage.scope_disclaimer}</p>
        </div>
      ) : null}

      {/* Tabs */}
      <div className="flex gap-1.5 overflow-x-auto border-b border-slate-200 pb-2">
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = tab === t.key;
          return (
            <button
              key={t.key}
              type="button"
              onClick={() => setTab(t.key)}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? "bg-brand-700 text-white"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
        </div>
      ) : null}

      {/* Tab: All Insights */}
      {!loading && tab === "insights" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs text-slate-500">
              Filter by category to focus on specific intelligence dimensions.
            </div>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-700"
            >
              <option value="">All Categories</option>
              {ALL_CATEGORIES.map((c) => (
                <option key={c.key} value={c.key}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>
          {insights.length === 0 ? (
            <EmptyCard message="No intelligence insights generated yet. Run an Intelligence Analysis after collecting competitor data." />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {insights.map((ins) => (
                <InsightCard key={ins.id} insight={ins} />
              ))}
            </div>
          )}
        </div>
      ) : null}

      {/* Tab: Market Trends */}
      {!loading && tab === "trends" ? (
        trends.length === 0 ? (
          <EmptyCard message="No market trends detected yet. Run Market Trend analysis with collected competitor observations." />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {trends.map((t) => {
              const sup = supportLabel(t.evidence_support_level);
              return (
                <div
                  key={t.id}
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900">{t.trend_title}</h3>
                    <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${sup.cls}`}>
                      {sup.text}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-600">{t.trend_summary}</p>
                  <div className="mt-3 flex flex-wrap gap-2 text-[11px] text-slate-500">
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-medium capitalize">
                      {t.trend_classification}
                    </span>
                    <span className="rounded bg-slate-100 px-2 py-0.5">
                      Category: {t.category}
                    </span>
                    <span className="rounded bg-slate-100 px-2 py-0.5">
                      Relevance: {t.relevance_score}/100
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )
      ) : null}

      {/* Tab: Pricing */}
      {!loading && tab === "pricing" ? (
        pricingInsights.length === 0 ? (
          <EmptyCard message="No pricing intelligence insights yet. Collect product price snapshots first." />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {pricingInsights.map((ins) => (
              <InsightCard key={ins.id} insight={ins} />
            ))}
          </div>
        )
      ) : null}

      {/* Tab: Launches */}
      {!loading && tab === "launches" ? (
        launchInsights.length === 0 ? (
          <EmptyCard message="No product launch insights detected in the current analysis window." />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {launchInsights.map((ins) => (
              <InsightCard key={ins.id} insight={ins} />
            ))}
          </div>
        )
      ) : null}

      {/* Tab: Sentiment & Complaints */}
      {!loading && tab === "sentiment" ? (
        <div className="space-y-4">
          {sentimentData.sentiment_analyses.length === 0 ? (
            <EmptyCard message="No sentiment analysis records yet. Connect an authorized public review source and run analysis." />
          ) : (
            sentimentData.sentiment_analyses.map((s) => (
              <div key={s.id} className="rounded-xl border border-slate-200 bg-white p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Customer Review Sentiment Summary
                  </h3>
                  <span className="text-xs text-slate-500">
                    Sample size: <strong>{s.review_count}</strong> reviews
                  </span>
                </div>
                <div className="mt-3 grid grid-cols-3 gap-3 text-center">
                  <div className="rounded-lg bg-emerald-50 p-2.5">
                    <div className="text-lg font-bold text-emerald-700">{s.positive_count}</div>
                    <div className="text-[11px] text-emerald-600">Positive</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2.5">
                    <div className="text-lg font-bold text-slate-700">{s.neutral_count}</div>
                    <div className="text-[11px] text-slate-500">Neutral</div>
                  </div>
                  <div className="rounded-lg bg-rose-50 p-2.5">
                    <div className="text-lg font-bold text-rose-700">{s.negative_count}</div>
                    <div className="text-[11px] text-rose-600">Negative</div>
                  </div>
                </div>
                {s.limitations?.length > 0 ? (
                  <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                    <strong>Limitations:</strong> {s.limitations.join(" ")}
                  </div>
                ) : null}
              </div>
            ))
          )}
          {sentimentData.insights.length > 0 ? (
            <div className="grid gap-4 md:grid-cols-2">
              {sentimentData.insights.map((ins) => (
                <InsightCard key={ins.id} insight={ins} />
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Tab: Product Opportunities */}
      {!loading && tab === "opportunities" ? (
        opportunities.length === 0 ? (
          <EmptyCard message="No product opportunities identified yet." />
        ) : (
          <div className="space-y-4">
            {opportunities.map((opp) => (
              <div key={opp.id} className="rounded-xl border border-slate-200 bg-white p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold text-slate-900">
                        {opp.opportunity_title}
                      </h3>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize ${badgeColor(
                          opp.priority
                        )}`}
                      >
                        {opp.priority}
                      </span>
                      <span className="rounded-full bg-brand-50 px-2.5 py-0.5 text-[11px] font-semibold text-brand-800">
                        Score: {opp.opportunity_score}/100 ({opp.opportunity_classification})
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs text-slate-600">{opp.opportunity_description}</p>
                  </div>
                  {canReview ? (
                    <select
                      aria-label="Opportunity workflow status"
                      value={opp.status}
                      onChange={(e) => handleOpportunityStatus(opp.id, e.target.value)}
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium capitalize text-slate-700"
                    >
                      {WORKFLOW_STATUSES.map((st) => (
                        <option key={st} value={st}>
                          {st.replace(/_/g, " ")}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs capitalize text-slate-600">
                      {opp.status}
                    </span>
                  )}
                </div>
                <div className="mt-3 grid gap-3 text-xs md:grid-cols-3">
                  <div className="rounded-lg bg-slate-50 p-3">
                    <div className="font-semibold text-slate-700">Customer Problem</div>
                    <div className="mt-1 text-slate-600">{opp.customer_problem || "N/A"}</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3">
                    <div className="font-semibold text-slate-700">Competitor Gap</div>
                    <div className="mt-1 text-slate-600">{opp.competitor_gap || "N/A"}</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-3">
                    <div className="font-semibold text-slate-700">Suggested Direction</div>
                    <div className="mt-1 text-slate-600">{opp.suggested_solution || "N/A"}</div>
                  </div>
                </div>
                {opp.limitations?.length > 0 ? (
                  <div className="mt-3 text-[11px] text-amber-700">
                    <strong>Limitations:</strong> {opp.limitations.join(" ")}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        )
      ) : null}

      {/* Tab: Ads & Suppliers */}
      {!loading && tab === "ads_suppliers" ? (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-3">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
              <Megaphone className="h-4 w-4 text-brand-700" />
              Public Advertising Intelligence
            </h3>
            {adInsights.length === 0 ? (
              <EmptyCard message="No authorized public advertising observations collected." />
            ) : (
              adInsights.map((ins) => <InsightCard key={ins.id} insight={ins} />)
            )}
          </div>
          <div className="space-y-3">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
              <Truck className="h-4 w-4 text-brand-700" />
              Supplier Intelligence
            </h3>
            {supplierInsights.length === 0 ? (
              <EmptyCard message="No authorized public supplier directory observations collected." />
            ) : (
              supplierInsights.map((ins) => <InsightCard key={ins.id} insight={ins} />)
            )}
          </div>
        </div>
      ) : null}

      {/* Tab: Strategic Recommendations */}
      {!loading && tab === "recommendations" ? (
        recommendations.length === 0 ? (
          <EmptyCard message="No strategic recommendations generated yet." />
        ) : (
          <div className="space-y-4">
            {recommendations.map((rec) => {
              const sup = supportLabel(rec.evidence_support_level);
              return (
                <div key={rec.id} className="rounded-xl border border-slate-200 bg-white p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Sparkles className="h-4 w-4 text-brand-700" />
                        <h3 className="text-base font-semibold text-slate-900">
                          {rec.recommendation_title}
                        </h3>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize ${badgeColor(
                            rec.priority
                          )}`}
                        >
                          {rec.priority}
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${sup.cls}`}
                        >
                          {sup.text}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                        {rec.recommendation_description}
                      </p>
                    </div>
                    {canReview ? (
                      <select
                        aria-label="Recommendation workflow status"
                        value={rec.status}
                        onChange={(e) => handleRecommendationStatus(rec.id, e.target.value)}
                        className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium capitalize text-slate-700"
                      >
                        {WORKFLOW_STATUSES.map((st) => (
                          <option key={st} value={st}>
                            {st.replace(/_/g, " ")}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs capitalize text-slate-600">
                        {rec.status}
                      </span>
                    )}
                  </div>

                  {rec.suggested_actions?.length > 0 ? (
                    <div className="mt-3">
                      <div className="text-xs font-semibold text-slate-700">Suggested Actions</div>
                      <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-slate-600">
                        {rec.suggested_actions.map((act, idx) => (
                          <li key={idx}>{act}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  {rec.potential_risks?.length > 0 ? (
                    <div className="mt-2.5 text-[11px] text-slate-500">
                      <strong>Risks:</strong> {rec.potential_risks.join(" | ")}
                    </div>
                  ) : null}

                  {rec.limitations?.length > 0 ? (
                    <div className="mt-1.5 text-[11px] text-amber-700">
                      <strong>Limitations:</strong> {rec.limitations.join(" ")}
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        )
      ) : null}

      {/* Tab: Run History */}
      {!loading && tab === "runs" ? (
        runs.length === 0 ? (
          <EmptyCard message="No intelligence analysis runs executed yet." />
        ) : (
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                <tr>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Progress</th>
                  <th className="px-4 py-3">Outputs</th>
                  <th className="px-4 py-3">Model</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex rounded-full border px-2 py-0.5 font-medium capitalize ${runStatusBadge(
                          r.status
                        )}`}
                      >
                        {r.status.replace(/_/g, " ")}
                      </span>
                    </td>
                    <td className="px-4 py-3 capitalize text-slate-700">
                      {r.run_type.replace(/_/g, " ")}
                    </td>
                    <td className="px-4 py-3 text-slate-600">
                      {r.progress_percentage}% ({r.current_stage.replace(/_/g, " ")})
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      {r.insight_count} insights &middot; {r.recommendation_count} recs
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-500">
                      {r.model_name || "deterministic"}
                    </td>
                    <td className="px-4 py-3 text-slate-500">
                      {new Date(r.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {canReview && (r.status === "queued" || r.status === "running") ? (
                        <button
                          type="button"
                          onClick={() => handleCancelRun(r.id)}
                          className="inline-flex items-center gap-1 rounded border border-rose-200 px-2 py-1 text-[11px] font-medium text-rose-700 hover:bg-rose-50"
                        >
                          <XCircle className="h-3 w-3" />
                          Cancel
                        </button>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : null}

      {/* Run Intelligence Modal */}
      {showRunModal ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-slate-900">Run Intelligence Analysis</h2>
              <button
                type="button"
                onClick={() => setShowRunModal(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleStartRun} className="mt-4 space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-700">Run Type</label>
                  <select
                    value={runType}
                    onChange={(e) => setRunType(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  >
                    <option value="full_analysis">Full Analysis</option>
                    <option value="category_analysis">Category Analysis</option>
                    <option value="competitor_analysis">Competitor Analysis</option>
                    <option value="market_analysis">Market Analysis</option>
                    <option value="manual_analysis">Manual Analysis</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Target Market</label>
                  <select
                    value={selectedMarketId}
                    onChange={(e) => setSelectedMarketId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  >
                    <option value="">Workspace Primary Market</option>
                    {markets.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.country_code} ({m.currency_code}) {m.is_primary ? "• Primary" : ""}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Period Start (optional)
                  </label>
                  <input
                    type="date"
                    value={periodStart}
                    onChange={(e) => setPeriodStart(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">
                    Period End (optional)
                  </label>
                  <input
                    type="date"
                    value={periodEnd}
                    onChange={(e) => setPeriodEnd(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Intelligence Categories
                </label>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  {ALL_CATEGORIES.map((c) => (
                    <label
                      key={c.key}
                      className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50"
                    >
                      <input
                        type="checkbox"
                        checked={selectedCategories.includes(c.key)}
                        onChange={() => toggleCategory(c.key)}
                        className="rounded border-slate-300 text-brand-700"
                      />
                      {c.label}
                    </label>
                  ))}
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowRunModal(false)}
                  className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800 disabled:opacity-50"
                >
                  {submitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                  Start Analysis
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function InsightCard({ insight }) {
  const sup = supportLabel(insight.evidence_support_level);
  return (
    <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-brand-300">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium capitalize text-slate-700">
            {insight.insight_category.replace(/_/g, " ")}
          </span>
          <div className="flex items-center gap-1.5">
            <span
              className={`rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize ${badgeColor(
                insight.priority
              )}`}
            >
              {insight.priority}
            </span>
            <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${sup.cls}`}>
              {sup.text}
            </span>
          </div>
        </div>
        <h3 className="mt-2.5 text-sm font-semibold text-slate-900">{insight.insight_title}</h3>
        <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{insight.insight_summary}</p>
      </div>

      <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-[11px] text-slate-500">
        <span>
          {insight.competitor_name ? `${insight.competitor_name} • ` : ""}
          {insight.evidence?.length || 0} evidence link(s)
        </span>
        <Link
          href={`/dashboard/intelligence/insights/${insight.id}`}
          className="inline-flex items-center gap-1 font-semibold text-brand-700 hover:underline"
        >
          Inspect Evidence
          <ExternalLink className="h-3 w-3" />
        </Link>
      </div>
    </div>
  );
}

function EmptyCard({ message }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-500">
      {message}
    </div>
  );
}
