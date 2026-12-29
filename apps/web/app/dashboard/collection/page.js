"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ExternalLink,
  Loader2,
  Package,
  Pause,
  Play,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  TrendingDown,
  TrendingUp,
  X,
  XCircle,
} from "lucide-react";
import { apiFetch } from "../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../lib/permissions";
import { useWorkspace } from "../../../contexts/workspace-context";

export default function CollectionDashboardPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canConfigure = hasPermission(activeWorkspace, PERMISSIONS.SOURCES_CONFIGURE);

  const [tab, setTab] = useState("overview");
  const [analytics, setAnalytics] = useState(null);
  const [sources, setSources] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [products, setProducts] = useState([]);
  const [changes, setChanges] = useState([]);
  const [competitors, setCompetitors] = useState([]);
  const [eventFilter, setEventFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  // Register Source modal
  const [showAddSource, setShowAddSource] = useState(false);
  const [srcCompId, setSrcCompId] = useState("");
  const [srcName, setSrcName] = useState("");
  const [srcUrl, setSrcUrl] = useState("");
  const [srcType, setSrcType] = useState("ecommerce_catalog");
  const [srcFreq, setSrcFreq] = useState("daily");
  const [submitting, setSubmitting] = useState(false);

  const loadAll = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    setError(null);
    try {
      const chQs = eventFilter ? `?event_type=${encodeURIComponent(eventFilter)}` : "";
      const [anRes, srcRes, jobRes, prodRes, chRes, compRes] = await Promise.all([
        apiFetch("/api/v1/collection/analytics/overview", { organizationId: orgId }),
        apiFetch("/api/v1/collection/sources", { organizationId: orgId }),
        apiFetch("/api/v1/collection/jobs?page_size=25", { organizationId: orgId }),
        apiFetch("/api/v1/collection/products?page_size=25", { organizationId: orgId }),
        apiFetch(`/api/v1/collection/changes${chQs}`, { organizationId: orgId }),
        apiFetch("/api/v1/competitors?page_size=50", { organizationId: orgId }),
      ]);
      setAnalytics(anRes.analytics || null);
      setSources(srcRes.sources || []);
      setJobs(jobRes.jobs || []);
      setProducts(prodRes.products || []);
      setChanges(chRes.changes || []);
      const cList = compRes.competitors || [];
      setCompetitors(cList);
      if (!srcCompId && cList.length > 0) setSrcCompId(cList[0].id);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgId, eventFilter, srcCompId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleTriggerCollection(competitorId, sourceId) {
    setError(null);
    setNotice(null);
    try {
      await apiFetch("/api/v1/collection/jobs", {
        method: "POST",
        organizationId: orgId,
        body: { competitor_id: competitorId, source_id: sourceId, job_type: "manual" },
      });
      setNotice("Manual collection job queued for background processing.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleToggleSource(subId, isEnabled) {
    setError(null);
    try {
      await apiFetch(`/api/v1/collection/sources/${subId}`, {
        method: "PATCH",
        organizationId: orgId,
        body: { is_enabled: !isEnabled },
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRevokeSource(subId) {
    if (!window.confirm("Revoke this collection source subscription?")) return;
    setError(null);
    try {
      await apiFetch(`/api/v1/collection/sources/${subId}`, {
        method: "DELETE",
        organizationId: orgId,
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCancelJob(jobId) {
    setError(null);
    try {
      await apiFetch(`/api/v1/collection/jobs/${jobId}/cancel`, {
        method: "POST",
        organizationId: orgId,
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRegisterSource(e) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiFetch("/api/v1/collection/sources", {
        method: "POST",
        organizationId: orgId,
        body: {
          competitor_id: srcCompId,
          source_name: srcName,
          source_url: srcUrl,
          source_type: srcType,
          desired_frequency: srcFreq,
        },
      });
      setNotice(res.message || "Source registration processed.");
      setShowAddSource(false);
      setSrcName("");
      setSrcUrl("");
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">
            Data Collection &amp; Change Intelligence
          </h1>
          <p className="text-xs text-slate-500">
            Authorized competitor data acquisition, price snapshots, and deterministic change
            detection.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          {canConfigure ? (
            <button
              type="button"
              onClick={() => setShowAddSource(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-medium text-white shadow-sm hover:bg-brand-600"
            >
              <Plus className="h-4 w-4" />
              Register Source
            </button>
          ) : null}
        </div>
      </div>

      {/* Real Backend Analytics KPI Cards (M04.50) */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs text-slate-500">Active Sources</div>
          <div className="mt-1 text-2xl font-semibold text-slate-900">
            {analytics?.total_active_sources ?? 0}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs text-slate-500">Success Rate</div>
          <div className="mt-1 text-2xl font-semibold text-emerald-700">
            {analytics?.collection_success_rate !== null &&
            analytics?.collection_success_rate !== undefined
              ? `${analytics.collection_success_rate}%`
              : "—"}
          </div>
          <div className="text-[11px] text-slate-400">
            {analytics?.total_successful_collections ?? 0} ok · {analytics?.failed_collections ?? 0}{" "}
            failed
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs text-slate-500">Observed Products</div>
          <div className="mt-1 text-2xl font-semibold text-slate-900">
            {analytics?.products_discovered ?? 0}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs text-slate-500">Price Changes</div>
          <div className="mt-1 text-2xl font-semibold text-brand-700">
            {analytics?.price_changes ?? 0}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs text-slate-500">Total Changes</div>
          <div className="mt-1 text-2xl font-semibold text-slate-900">
            {analytics?.detected_changes ?? 0}
          </div>
        </div>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-700">
          {notice}
        </div>
      ) : null}

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {[
          ["overview", "Change Feed"],
          ["sources", `Sources (${sources.length})`],
          ["jobs", `Collection Jobs (${jobs.length})`],
          ["products", `Monitored Products (${products.length})`],
        ].map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setTab(k)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
              tab === k ? "bg-brand-700 text-white" : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="flex justify-center py-12">
          <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
        </div>
      ) : null}

      {/* CHANGE FEED TAB (M04.56) */}
      {!loading && tab === "overview" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-semibold text-slate-700">
              Chronological Change Intelligence Feed
            </div>
            <select
              value={eventFilter}
              onChange={(e) => setEventFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All event types</option>
              <option value="price_decreased">Price Decreased</option>
              <option value="price_increased">Price Increased</option>
              <option value="product_discovered">Product Discovered</option>
              <option value="discount_started">Discount Started</option>
              <option value="availability_changed">Availability Changed</option>
              <option value="product_removed_confirmed">Product Removed (Confirmed)</option>
            </select>
          </div>

          {changes.length === 0 ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-xs text-slate-500">
              No change events detected yet. Trigger a collection on an approved source to capture
              initial observations.
            </div>
          ) : (
            <div className="space-y-3">
              {changes.map((ch) => (
                <div
                  key={ch.id}
                  className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {ch.event_type === "price_decreased" ? (
                        <TrendingDown className="h-4 w-4 text-emerald-600" />
                      ) : ch.event_type === "price_increased" ? (
                        <TrendingUp className="h-4 w-4 text-rose-600" />
                      ) : (
                        <Activity className="h-4 w-4 text-brand-700" />
                      )}
                      <span className="rounded-full bg-brand-50 px-2.5 py-0.5 text-[11px] font-medium capitalize text-brand-700">
                        {ch.event_type.replaceAll("_", " ")}
                      </span>
                      <span className="text-xs font-semibold text-slate-900">
                        {ch.competitor_name}
                      </span>
                      {ch.product_name ? (
                        <span className="text-xs text-slate-500">· {ch.product_name}</span>
                      ) : null}
                    </div>
                    <div className="flex items-center gap-2 text-[11px] text-slate-400">
                      <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-slate-600">
                        <ShieldCheck className="h-3 w-3 text-emerald-600" />
                        {ch.verification_status}
                      </span>
                      <span>{new Date(ch.observed_at).toLocaleString()}</span>
                    </div>
                  </div>

                  <p className="mt-2 text-sm text-slate-800">{ch.change_summary}</p>

                  {ch.intelligence ? (
                    <div className="mt-3 rounded-xl border border-brand-100 bg-brand-50/50 p-3 text-xs">
                      <div className="flex items-center gap-1.5 font-semibold text-brand-800">
                        <Sparkles className="h-3.5 w-3.5" />
                        Gemini Intelligence Interpretation
                      </div>
                      <p className="mt-1 text-slate-700">
                        {ch.intelligence.business_interpretation}
                      </p>
                      <p className="mt-1 text-slate-600">
                        {ch.intelligence.potential_market_implication}
                      </p>
                    </div>
                  ) : null}

                  <div className="mt-2.5 flex flex-wrap items-center gap-3 text-[11px]">
                    <a
                      href={ch.resource_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-brand-700 hover:underline"
                    >
                      Source Evidence <ExternalLink className="h-3 w-3" />
                    </a>
                    {ch.product_id ? (
                      <Link
                        href={`/dashboard/collection/products/${ch.product_id}`}
                        className="font-medium text-slate-600 hover:text-slate-900 hover:underline"
                      >
                        View Price History
                      </Link>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {/* SOURCES TAB (M04.51) */}
      {!loading && tab === "sources" ? (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50/70 uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Competitor &amp; Source</th>
                <th className="px-4 py-3">Governance</th>
                <th className="px-4 py-3">Frequency</th>
                <th className="px-4 py-3">Last Collected</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sources.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                    No collection sources registered yet.
                  </td>
                </tr>
              ) : (
                sources.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{s.source_name}</div>
                      <div className="text-slate-500">
                        {s.competitor_name || "Workspace"} · {s.domain}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2 py-0.5 font-medium ${
                          s.eligible
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-amber-50 text-amber-700"
                        }`}
                      >
                        {s.eligible ? "Approved & Eligible" : s.policy_status}
                      </span>
                    </td>
                    <td className="px-4 py-3 capitalize text-slate-700">{s.desired_frequency}</td>
                    <td className="px-4 py-3 text-slate-600">
                      {s.last_collected_at
                        ? new Date(s.last_collected_at).toLocaleString()
                        : "Never"}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {canConfigure && s.eligible && s.is_enabled && s.competitor_id ? (
                          <button
                            type="button"
                            onClick={() => handleTriggerCollection(s.competitor_id, s.source_id)}
                            className="rounded-md bg-brand-700 px-2.5 py-1 font-medium text-white hover:bg-brand-600"
                          >
                            Collect Now
                          </button>
                        ) : null}
                        {canConfigure ? (
                          <button
                            type="button"
                            onClick={() => handleToggleSource(s.id, s.is_enabled)}
                            title={s.is_enabled ? "Pause" : "Resume"}
                            className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100"
                          >
                            {s.is_enabled ? (
                              <Pause className="h-3.5 w-3.5" />
                            ) : (
                              <Play className="h-3.5 w-3.5 text-emerald-600" />
                            )}
                          </button>
                        ) : null}
                        {canConfigure ? (
                          <button
                            type="button"
                            onClick={() => handleRevokeSource(s.id)}
                            title="Revoke"
                            className="rounded-md p-1.5 text-rose-600 hover:bg-rose-50"
                          >
                            <XCircle className="h-3.5 w-3.5" />
                          </button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : null}

      {/* JOBS TAB (M04.53) */}
      {!loading && tab === "jobs" ? (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50/70 uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Competitor &amp; Source</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Pages</th>
                <th className="px-4 py-3">Changes</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {jobs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    No collection jobs executed yet.
                  </td>
                </tr>
              ) : (
                jobs.map((j) => (
                  <tr key={j.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{j.competitor_name}</div>
                      <div className="text-slate-500">{j.source_name || j.source_domain}</div>
                    </td>
                    <td className="px-4 py-3 capitalize text-slate-600">{j.job_type}</td>
                    <td className="px-4 py-3">
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 font-medium capitalize text-slate-700">
                        {j.status.replaceAll("_", " ")}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-700">
                      {j.pages_processed} / {j.pages_discovered}
                    </td>
                    <td className="px-4 py-3 font-semibold text-brand-700">{j.changes_detected}</td>
                    <td className="px-4 py-3 text-slate-500">
                      {new Date(j.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <Link
                          href={`/dashboard/collection/jobs/${j.id}`}
                          className="font-medium text-brand-700 hover:underline"
                        >
                          Details
                        </Link>
                        {canConfigure && ["queued", "running"].includes(j.status) ? (
                          <button
                            type="button"
                            onClick={() => handleCancelJob(j.id)}
                            className="font-medium text-rose-600 hover:underline"
                          >
                            Cancel
                          </button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : null}

      {/* PRODUCTS TAB (M04.54) */}
      {!loading && tab === "products" ? (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50/70 uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Product / Service</th>
                <th className="px-4 py-3">Competitor</th>
                <th className="px-4 py-3">Observed Price</th>
                <th className="px-4 py-3">Availability</th>
                <th className="px-4 py-3">Quality</th>
                <th className="px-4 py-3">Last Observed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {products.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No normalized products or services observed yet.
                  </td>
                </tr>
              ) : (
                products.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3">
                      <Link
                        href={`/dashboard/collection/products/${p.id}`}
                        className="inline-flex items-center gap-1.5 font-semibold text-brand-700 hover:underline"
                      >
                        <Package className="h-3.5 w-3.5" />
                        {p.product_name}
                      </Link>
                      <div className="text-[11px] capitalize text-slate-400">{p.entity_type}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">{p.competitor_name}</td>
                    <td className="px-4 py-3">
                      {p.current_price !== null ? (
                        <div>
                          <span className="font-semibold text-slate-900">
                            {p.currency} {p.current_price}
                          </span>
                          {p.previous_price !== null && p.previous_price !== p.current_price ? (
                            <span className="ml-1.5 text-slate-400 line-through">
                              {p.previous_price}
                            </span>
                          ) : null}
                        </div>
                      ) : (
                        <span className="text-slate-400">Unavailable</span>
                      )}
                    </td>
                    <td className="px-4 py-3 capitalize text-slate-700">
                      {p.availability_status.replaceAll("_", " ")}
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 capitalize text-slate-700">
                        {p.is_stale ? "stale" : p.data_quality_status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-500">
                      {new Date(p.last_observed_at).toLocaleString()}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : null}

      {/* Register Source Modal */}
      {showAddSource ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-base font-semibold text-slate-900">
                Register Competitor Data Source
              </h2>
              <button type="button" onClick={() => setShowAddSource(false)}>
                <X className="h-4 w-4 text-slate-400" />
              </button>
            </div>
            <form onSubmit={handleRegisterSource} className="mt-4 space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700">Competitor</label>
                <select
                  required
                  value={srcCompId}
                  onChange={(e) => setSrcCompId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
                >
                  {competitors.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.brand_name} ({c.market_country_code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700">Source Name</label>
                <input
                  required
                  value={srcName}
                  onChange={(e) => setSrcName(e.target.value)}
                  placeholder="Official Product Catalog"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700">Source URL</label>
                <input
                  required
                  value={srcUrl}
                  onChange={(e) => setSrcUrl(e.target.value)}
                  placeholder="https://competitor.example/collections/serums"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                />
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="block font-medium text-slate-700">Source Type</label>
                  <select
                    value={srcType}
                    onChange={(e) => setSrcType(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
                  >
                    <option value="ecommerce_catalog">Ecommerce Catalog</option>
                    <option value="product_page">Product Page</option>
                    <option value="official_website">Official Website</option>
                    <option value="pricing_page">Pricing Page</option>
                    <option value="sitemap">Sitemap XML</option>
                  </select>
                </div>
                <div>
                  <label className="block font-medium text-slate-700">Collection Frequency</label>
                  <select
                    value={srcFreq}
                    onChange={(e) => setSrcFreq(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
                  >
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                    <option value="manual">Manual Only</option>
                  </select>
                </div>
              </div>
              <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-800">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>
                  Unapproved URLs are submitted to the SignalIntel governance review queue and will
                  not be collected until approved.
                </span>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddSource(false)}
                  className="rounded-lg border border-slate-200 px-3.5 py-2 font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting || !srcCompId}
                  className="rounded-lg bg-brand-700 px-4 py-2 font-medium text-white hover:bg-brand-600 disabled:opacity-50"
                >
                  {submitting ? "Submitting..." : "Submit Source"}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
