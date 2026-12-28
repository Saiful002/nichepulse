"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Loader2, Plus, Send, Trash2, X } from "lucide-react";
import { apiFetch } from "../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../lib/permissions";
import { useWorkspace } from "../../../contexts/workspace-context";

export default function DataSourcesPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canConfigure = hasPermission(activeWorkspace, PERMISSIONS.SOURCES_CONFIGURE);
  const canRequest = hasPermission(activeWorkspace, PERMISSIONS.SOURCES_REQUEST);

  const [subs, setSubs] = useState([]);
  const [approvedSources, setApprovedSources] = useState([]);
  const [markets, setMarkets] = useState([]);
  const [requests, setRequests] = useState([]);
  const [error, setError] = useState(null);
  const [feedback, setFeedback] = useState(null);

  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [selectedMarketId, setSelectedMarketId] = useState("");
  const [showRequestModal, setShowRequestModal] = useState(false);
  const [reqName, setReqName] = useState("");
  const [reqUrl, setReqUrl] = useState("");
  const [reqType, setReqType] = useState("ecommerce_catalog");
  const [submitting, setSubmitting] = useState(false);

  const loadAll = useCallback(async () => {
    if (!orgId) return;
    const [subRes, srcRes, mktRes, reqRes] = await Promise.all([
      apiFetch("/api/v1/source-subscriptions", { organizationId: orgId }),
      apiFetch("/api/v1/data-sources?page_size=50"),
      apiFetch("/api/v1/markets", { organizationId: orgId }),
      apiFetch("/api/v1/review-requests", { organizationId: orgId }),
    ]);
    setSubs(subRes.source_subscriptions || []);
    setApprovedSources(srcRes.data_sources || []);
    const mList = mktRes.markets || [];
    setMarkets(mList);
    if (!selectedMarketId && mList.length > 0) {
      setSelectedMarketId((mList.find((m) => m.is_primary) || mList[0]).id);
    }
    setRequests(reqRes.review_requests || []);
  }, [orgId, selectedMarketId]);

  useEffect(() => {
    loadAll().catch((e) => setError(e.message));
  }, [loadAll]);

  async function handleAddSub(e) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      await apiFetch("/api/v1/source-subscriptions", {
        method: "POST",
        organizationId: orgId,
        body: {
          data_source_id: selectedSourceId,
          organization_market_id: selectedMarketId,
          desired_frequency: "weekly",
        },
      });
      setSelectedSourceId("");
      setFeedback("Approved source added to workspace configuration.");
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRemoveSub(id) {
    if (!window.confirm("Remove this source configuration?")) return;
    await apiFetch(`/api/v1/source-subscriptions/${id}`, {
      method: "DELETE",
      organizationId: orgId,
    });
    await loadAll();
  }

  async function handleSubmitRequest(e) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await apiFetch("/api/v1/review-requests", {
        method: "POST",
        organizationId: orgId,
        body: {
          request_type: "new_data_source",
          submitted_payload: {
            source_name: reqName,
            url: reqUrl,
            source_type: reqType,
          },
        },
      });
      setShowRequestModal(false);
      setReqName("");
      setReqUrl("");
      setFeedback("Custom source request submitted for platform review (pending approval).");
      await loadAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  const eligibleCount = subs.filter((s) => s.eligible).length;
  const pendingReqs = requests.filter((r) => r.status === "pending").length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Data Source Governance</h1>
          <p className="text-xs text-slate-500">
            Configure approved sources or request a policy review for new public sources.
          </p>
        </div>
        {canRequest ? (
          <button
            type="button"
            onClick={() => setShowRequestModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 shadow-sm hover:bg-slate-50"
          >
            <Send className="h-3.5 w-3.5" />
            Request New Source
          </button>
        ) : null}
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs text-slate-500">Configured Sources</div>
          <div className="mt-1 text-2xl font-semibold text-slate-900">{subs.length}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs text-slate-500">Policy-Eligible Sources</div>
          <div className="mt-1 text-2xl font-semibold text-emerald-700">{eligibleCount}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs text-slate-500">Pending Review Requests</div>
          <div className="mt-1 text-2xl font-semibold text-amber-700">{pendingReqs}</div>
        </div>
      </div>

      {feedback ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800">
          {feedback}
        </div>
      ) : null}
      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {canConfigure ? (
        <form
          onSubmit={handleAddSub}
          className="flex flex-wrap gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <select
            required
            value={selectedSourceId}
            onChange={(e) => setSelectedSourceId(e.target.value)}
            className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            <option value="">-- Select Approved Global Data Source --</option>
            {approvedSources.map((s) => (
              <option key={s.id} value={s.id}>
                {s.source_name} ({s.domain})
              </option>
            ))}
          </select>
          <select
            required
            value={selectedMarketId}
            onChange={(e) => setSelectedMarketId(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            {markets.map((m) => (
              <option key={m.id} value={m.id}>
                {m.country_code} ({m.currency_code})
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={submitting || !selectedSourceId || !selectedMarketId}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white hover:bg-brand-600 disabled:opacity-60"
          >
            <Plus className="h-3.5 w-3.5" />
            Configure Source
          </button>
        </form>
      ) : null}

      <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Source</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Method</th>
              <th className="px-4 py-3">Policy</th>
              <th className="px-4 py-3">Eligibility</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {subs.map((s) => (
              <tr key={s.id}>
                <td className="px-4 py-3">
                  <Link
                    href={`/dashboard/data-sources/${s.data_source_id}`}
                    className="font-semibold text-brand-700 hover:underline"
                  >
                    {s.source_name}
                  </Link>
                  <div className="text-slate-400">{s.domain}</div>
                </td>
                <td className="px-4 py-3">{s.source_type}</td>
                <td className="px-4 py-3">{s.collection_method}</td>
                <td className="px-4 py-3 capitalize">{s.policy_status}</td>
                <td className="px-4 py-3">
                  <span
                    className={`rounded-full px-2 py-0.5 font-medium ${
                      s.eligible ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
                    }`}
                  >
                    {s.eligible ? "Eligible" : "Ineligible"}
                  </span>
                </td>
                <td className="px-4 py-3 text-right">
                  {canConfigure ? (
                    <button
                      type="button"
                      onClick={() => handleRemoveSub(s.id)}
                      className="rounded-md p-1.5 text-rose-600 hover:bg-rose-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  ) : null}
                </td>
              </tr>
            ))}
            {subs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                  No sources configured yet.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>

      {showRequestModal ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h2 className="text-base font-semibold text-slate-900">Request New Data Source</h2>
              <button type="button" onClick={() => setShowRequestModal(false)}>
                <X className="h-4 w-4 text-slate-400" />
              </button>
            </div>
            <form onSubmit={handleSubmitRequest} className="mt-4 space-y-3">
              <input
                required
                value={reqName}
                onChange={(e) => setReqName(e.target.value)}
                placeholder="Source name (e.g. Brand Official Catalog)"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                required
                type="url"
                value={reqUrl}
                onChange={(e) => setReqUrl(e.target.value)}
                placeholder="https://brand.com/products"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <select
                value={reqType}
                onChange={(e) => setReqType(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="ecommerce_catalog">Ecommerce Catalog</option>
                <option value="official_website">Official Website</option>
                <option value="pricing_page">Pricing Page</option>
                <option value="blog">Blog</option>
                <option value="rss_feed">RSS Feed</option>
              </select>
              <p className="text-[11px] text-slate-500">
                Requests remain private and uncollected until reviewed and approved by a platform
                administrator.
              </p>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowRequestModal(false)}
                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-4 py-1.5 text-xs font-medium text-white"
                >
                  {submitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                  Submit Request
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
