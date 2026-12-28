"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Archive,
  Clock,
  History,
  Loader2,
  Pause,
  Play,
  Plus,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { apiFetch } from "../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../lib/permissions";
import { useWorkspace } from "../../../contexts/workspace-context";
import AIDiscoveryModal from "../../../components/competitors/ai-discovery-modal";

export default function CompetitorsPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canCreate = hasPermission(activeWorkspace, PERMISSIONS.COMPETITORS_CREATE);
  const canUpdate = hasPermission(activeWorkspace, PERMISSIONS.COMPETITORS_UPDATE);
  const canArchive = hasPermission(activeWorkspace, PERMISSIONS.COMPETITORS_ARCHIVE);

  const [activeTab, setActiveTab] = useState("list");
  const [competitors, setCompetitors] = useState([]);
  const [availability, setAvailability] = useState(null);
  const [businessProfile, setBusinessProfile] = useState(null);
  const [discoveryHistory, setDiscoveryHistory] = useState([]);
  const [markets, setMarkets] = useState([]);
  const [approvedBrands, setApprovedBrands] = useState([]);

  const [search, setSearch] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [methodFilter, setMethodFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Manual modal state
  const [showManualModal, setShowManualModal] = useState(false);
  const [mode, setMode] = useState("directory");
  const [brandId, setBrandId] = useState("");
  const [customName, setCustomName] = useState("");
  const [customUrl, setCustomUrl] = useState("");
  const [marketId, setMarketId] = useState("");
  const [compType, setCompType] = useState("direct");
  const [priority, setPriority] = useState("medium");
  const [privateNotes, setPrivateNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  // AI discovery modal state
  const [showAIModal, setShowAIModal] = useState(false);
  const [inspectJobId, setInspectJobId] = useState(null);

  const loadData = useCallback(async () => {
    if (!orgId) return;
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (search) qs.set("search", search);
      if (priorityFilter) qs.set("priority", priorityFilter);
      if (statusFilter) qs.set("tracking_status", statusFilter);
      if (methodFilter) qs.set("addition_method", methodFilter);

      const [cRes, aRes, mRes, bRes, bpRes, hRes] = await Promise.all([
        apiFetch(`/api/v1/competitors?${qs.toString()}`, { organizationId: orgId }),
        apiFetch("/api/v1/competitors/discovery/availability", { organizationId: orgId }),
        apiFetch("/api/v1/markets", { organizationId: orgId }),
        apiFetch("/api/v1/brands?page_size=50"),
        apiFetch("/api/v1/business-profile", { organizationId: orgId }).catch(() => null),
        apiFetch("/api/v1/competitors/discovery/jobs?page_size=15", {
          organizationId: orgId,
        }).catch(() => ({ jobs: [] })),
      ]);

      setCompetitors(cRes.competitors || []);
      setAvailability(aRes);
      setBusinessProfile(bpRes?.business_profile || null);
      setDiscoveryHistory(hRes?.jobs || []);

      const mList = mRes.markets || [];
      setMarkets(mList);
      if (!marketId && mList.length > 0) {
        const primary = mList.find((m) => m.is_primary) || mList[0];
        setMarketId(primary.id);
      }
      setApprovedBrands(bRes.brands || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [orgId, search, priorityFilter, statusFilter, methodFilter, marketId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function handleCreate(e) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await apiFetch("/api/v1/competitors", {
        method: "POST",
        organizationId: orgId,
        body:
          mode === "directory"
            ? {
                brand_id: brandId,
                organization_market_id: marketId,
                competitor_type: compType,
                priority,
                private_notes: privateNotes,
              }
            : {
                custom_brand_name: customName,
                custom_website_url: customUrl || null,
                organization_market_id: marketId,
                competitor_type: compType,
                priority,
                private_notes: privateNotes,
              },
      });
      setShowManualModal(false);
      setBrandId("");
      setCustomName("");
      setCustomUrl("");
      setPrivateNotes("");
      await loadData();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleAction(id, action) {
    if (action === "archive" && !window.confirm("Archive this competitor configuration?")) return;
    setError(null);
    try {
      await apiFetch(`/api/v1/competitors/${id}/${action}`, {
        method: "POST",
        organizationId: orgId,
      });
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  }

  const maxTotal = availability?.max_total_competitors ?? 10;
  const maxAuto = availability?.max_auto_competitors ?? 5;
  const activeTotal = availability?.active_total_competitors ?? competitors.length;
  const activeManual = availability?.active_manual_competitors ?? 0;
  const activeAuto = availability?.active_auto_competitors ?? 0;
  const availAuto = availability?.available_auto_slots ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Competitor Management</h1>
          <p className="text-xs text-slate-500">
            Configure competitors manually or discover evidence-backed competitors automatically with
            Gemini.
          </p>
        </div>
        {canCreate ? (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowManualModal(true)}
              disabled={(availability?.available_total_slots ?? 1) <= 0}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50 disabled:opacity-50"
            >
              <Plus className="h-4 w-4" />
              Add Manually
            </button>
            <button
              type="button"
              onClick={() => {
                setInspectJobId(availability?.active_job_id || null);
                setShowAIModal(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white shadow-sm hover:bg-brand-600"
            >
              <Sparkles className="h-4 w-4" />
              {availability?.discovery_job_running ? "View Discovery Progress" : "Discover with AI"}
            </button>
          </div>
        ) : null}
      </div>

      {/* Active Background Discovery Banner (survives reload) */}
      {availability?.discovery_job_running && availability?.active_job_id ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-xs text-brand-900">
          <div className="flex items-center gap-2">
            <Loader2 className="h-4 w-4 animate-spin text-brand-700" />
            <span>
              <strong>AI Competitor Discovery is running in the background.</strong> You can
              continue using the dashboard while Gemini researches your market.
            </span>
          </div>
          <button
            type="button"
            onClick={() => {
              setInspectJobId(availability.active_job_id);
              setShowAIModal(true);
            }}
            className="rounded-lg bg-brand-700 px-3 py-1.5 font-medium text-white hover:bg-brand-600"
          >
            View Live Progress
          </button>
        </div>
      ) : null}

      {/* Segmented Workspace Capacity Indicator (M03E.43) */}
      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="font-semibold text-slate-800">Workspace Competitor Capacity</div>
          <div className="flex flex-wrap items-center gap-4 text-slate-600">
            <span>
              Total:{" "}
              <strong className="text-slate-900">
                {activeTotal}/{maxTotal}
              </strong>
            </span>
            <span>
              AI-Discovered:{" "}
              <strong className="text-brand-700">
                {activeAuto}/{maxAuto}
              </strong>
            </span>
            <span>
              Manual: <strong className="text-slate-800">{activeManual}</strong>
            </span>
            <span>
              Auto Slots Left: <strong className="text-emerald-700">{availAuto}</strong>
            </span>
          </div>
        </div>
        <div className="mt-2.5 flex h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className="bg-brand-600 transition-all"
            style={{ width: `${Math.min(100, (activeAuto / maxTotal) * 100)}%` }}
            title={`AI-Discovered: ${activeAuto}`}
          />
          <div
            className="bg-slate-500 transition-all"
            style={{ width: `${Math.min(100, (activeManual / maxTotal) * 100)}%` }}
            title={`Manual: ${activeManual}`}
          />
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-4 text-[11px] text-slate-500">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-brand-600" /> AI-Discovered (max {maxAuto})
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-slate-500" /> Manual
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-slate-200" /> Available ({availability?.available_total_slots ?? 0})
          </span>
        </div>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {/* View Switcher: Competitors vs Discovery History */}
      <div className="flex items-center gap-2 border-b border-slate-200 pb-2">
        <button
          type="button"
          onClick={() => setActiveTab("list")}
          className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
            activeTab === "list"
              ? "bg-brand-700 text-white"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          Competitors ({competitors.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab("history")}
          className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
            activeTab === "history"
              ? "bg-brand-700 text-white"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          <History className="h-3.5 w-3.5" />
          Discovery History ({discoveryHistory.length})
        </button>
      </div>

      {activeTab === "list" ? (
        <>
          {/* Filters */}
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search competitors..."
                className="w-full rounded-lg border border-slate-200 py-1.5 pl-9 pr-3 text-xs"
              />
            </div>
            <select
              value={methodFilter}
              onChange={(e) => setMethodFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All sources</option>
              <option value="ai_discovery">AI-Discovered</option>
              <option value="manual">Manual</option>
            </select>
            <select
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All priorities</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All active statuses</option>
              <option value="configured">Configured</option>
              <option value="pending_review">Pending Review</option>
              <option value="paused">Paused</option>
            </select>
          </div>

          {/* Table */}
          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50/70 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-3">Brand</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Relevance</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Market</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-xs text-slate-500">
                      Loading competitors...
                    </td>
                  </tr>
                ) : competitors.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-xs text-slate-500">
                      No competitors configured yet. Add one manually or click{" "}
                      <strong>Discover with AI</strong>.
                    </td>
                  </tr>
                ) : (
                  competitors.map((c) => (
                    <tr key={c.id} className="hover:bg-slate-50/60">
                      <td className="px-4 py-3">
                        <Link
                          href={`/dashboard/competitors/${c.id}`}
                          className="font-semibold text-brand-700 hover:underline"
                        >
                          {c.brand_name}
                        </Link>
                        <div className="text-xs text-slate-400">
                          {c.primary_domain || "No domain"}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        {c.addition_method === "ai_discovery" ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700">
                            <Sparkles className="h-3 w-3" />
                            AI-Discovered
                          </span>
                        ) : (
                          <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                            Manual
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs">
                        {c.addition_method === "ai_discovery" && c.relevance_score !== null ? (
                          <div>
                            <span className="font-semibold text-emerald-700">
                              {c.relevance_score}/100
                            </span>
                            {c.discovered_at ? (
                              <div className="text-[11px] text-slate-400">
                                {new Date(c.discovered_at).toLocaleDateString()}
                              </div>
                            ) : null}
                          </div>
                        ) : (
                          <span className="text-slate-400">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-xs capitalize text-slate-700">
                        {c.competitor_type}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">{c.market_country_code}</td>
                      <td className="px-4 py-3">
                        <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium capitalize text-brand-700">
                          {c.tracking_status.replace("_", " ")}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          {canUpdate && c.tracking_status !== "paused" ? (
                            <button
                              type="button"
                              onClick={() => handleAction(c.id, "pause")}
                              title="Pause"
                              className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
                            >
                              <Pause className="h-3.5 w-3.5" />
                            </button>
                          ) : null}
                          {canUpdate && c.tracking_status === "paused" ? (
                            <button
                              type="button"
                              onClick={() => handleAction(c.id, "resume")}
                              title="Resume"
                              className="rounded-md p-1.5 text-emerald-600 hover:bg-emerald-50"
                            >
                              <Play className="h-3.5 w-3.5" />
                            </button>
                          ) : null}
                          {canArchive ? (
                            <button
                              type="button"
                              onClick={() => handleAction(c.id, "archive")}
                              title="Archive"
                              className="rounded-md p-1.5 text-rose-600 hover:bg-rose-50"
                            >
                              <Archive className="h-3.5 w-3.5" />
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
        </>
      ) : (
        /* Discovery History Tab (M03E.49) */
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50/70 uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Market</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Candidates</th>
                <th className="px-4 py-3">Added</th>
                <th className="px-4 py-3">Notes / Error</th>
                <th className="px-4 py-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {discoveryHistory.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                    No AI discovery runs yet for this workspace.
                  </td>
                </tr>
              ) : (
                discoveryHistory.map((job) => (
                  <tr key={job.job_id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-3 text-slate-700">
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5 text-slate-400" />
                        {new Date(job.created_at).toLocaleString()}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-700">
                      {job.market_country_code || "—"}
                    </td>
                    <td className="px-4 py-3">
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 font-medium capitalize text-slate-700">
                        {job.status.replaceAll("_", " ")}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-700">{job.candidate_count}</td>
                    <td className="px-4 py-3 font-semibold text-emerald-700">
                      {job.added_competitor_count}
                    </td>
                    <td className="px-4 py-3 text-slate-500">{job.error_message || "—"}</td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => {
                          setInspectJobId(job.job_id);
                          setShowAIModal(true);
                        }}
                        className="font-medium text-brand-700 hover:underline"
                      >
                        View Results
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}

      {/* AI Discovery Modal */}
      <AIDiscoveryModal
        open={showAIModal}
        onClose={() => {
          setShowAIModal(false);
          setInspectJobId(null);
          loadData();
        }}
        orgId={orgId}
        availability={availability}
        businessProfile={businessProfile}
        markets={markets}
        initialJobId={inspectJobId}
        onCompleted={loadData}
      />

      {/* Manual Add Competitor Modal */}
      {showManualModal ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-base font-semibold text-slate-900">Add Competitor Manually</h2>
              <button type="button" onClick={() => setShowManualModal(false)}>
                <X className="h-4 w-4 text-slate-400" />
              </button>
            </div>

            <div className="mt-4 flex gap-2">
              <button
                type="button"
                onClick={() => setMode("directory")}
                className={`flex-1 rounded-lg px-3 py-1.5 text-xs font-medium ${
                  mode === "directory"
                    ? "bg-brand-700 text-white"
                    : "border border-slate-200 text-slate-600"
                }`}
              >
                Approved Directory
              </button>
              <button
                type="button"
                onClick={() => setMode("custom")}
                className={`flex-1 rounded-lg px-3 py-1.5 text-xs font-medium ${
                  mode === "custom"
                    ? "bg-brand-700 text-white"
                    : "border border-slate-200 text-slate-600"
                }`}
              >
                Private Custom Brand
              </button>
            </div>

            <form onSubmit={handleCreate} className="mt-4 space-y-3">
              {mode === "directory" ? (
                <div>
                  <label className="block text-xs font-medium text-slate-700">Approved Brand</label>
                  <select
                    required
                    value={brandId}
                    onChange={(e) => setBrandId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="">-- Choose brand --</option>
                    {approvedBrands.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name} ({b.primary_domain || "no domain"})
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">Brand Name</label>
                    <input
                      required
                      value={customName}
                      onChange={(e) => setCustomName(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-700">
                      Website URL (optional)
                    </label>
                    <input
                      value={customUrl}
                      onChange={(e) => setCustomUrl(e.target.value)}
                      placeholder="https://competitor.com"
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </>
              )}

              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700">Market</label>
                  <select
                    required
                    value={marketId}
                    onChange={(e) => setMarketId(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
                  >
                    {markets.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.country_code} ({m.currency_code})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Type</label>
                  <select
                    value={compType}
                    onChange={(e) => setCompType(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
                  >
                    <option value="direct">Direct</option>
                    <option value="indirect">Indirect</option>
                    <option value="aspirational">Aspirational</option>
                    <option value="emerging">Emerging</option>
                    <option value="substitute">Substitute</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700">Priority</label>
                  <select
                    value={priority}
                    onChange={(e) => setPriority(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs"
                  >
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Private Workspace Notes
                </label>
                <textarea
                  rows={2}
                  value={privateNotes}
                  onChange={(e) => setPrivateNotes(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowManualModal(false)}
                  className="rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting || !marketId}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white hover:bg-brand-600 disabled:opacity-60"
                >
                  {submitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                  Save Competitor
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
