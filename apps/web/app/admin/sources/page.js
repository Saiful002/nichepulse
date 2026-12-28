"use client";

import { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { apiFetch } from "../../../lib/api-client";

export default function AdminSourcesPage() {
  const [sources, setSources] = useState([]);
  const [sourceName, setSourceName] = useState("");
  const [canonicalUrl, setCanonicalUrl] = useState("");
  const [sourceType, setSourceType] = useState("ecommerce_catalog");
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    const res = await apiFetch("/api/v1/admin/data-sources?page_size=50");
    setSources(res.data_sources || []);
  }, []);

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, [load]);

  async function handleCreate(e) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/api/v1/admin/data-sources", {
        method: "POST",
        body: {
          source_name: sourceName,
          canonical_url: canonicalUrl,
          source_type: sourceType,
          lifecycle_status: "pending",
        },
      });
      setSourceName("");
      setCanonicalUrl("");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-lg font-semibold text-slate-900">Admin — Global Data Source Registry</h1>
      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      <form
        onSubmit={handleCreate}
        className="flex flex-wrap gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
      >
        <input
          required
          value={sourceName}
          onChange={(e) => setSourceName(e.target.value)}
          placeholder="Source name"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs"
        />
        <input
          required
          type="url"
          value={canonicalUrl}
          onChange={(e) => setCanonicalUrl(e.target.value)}
          placeholder="https://brand.example/products"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs"
        />
        <select
          value={sourceType}
          onChange={(e) => setSourceType(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
        >
          <option value="ecommerce_catalog">Ecommerce Catalog</option>
          <option value="official_website">Official Website</option>
          <option value="pricing_page">Pricing Page</option>
          <option value="rss_feed">RSS Feed</option>
        </select>
        <button
          type="submit"
          className="inline-flex items-center gap-1 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white"
        >
          <Plus className="h-3.5 w-3.5" />
          Register Source
        </button>
      </form>

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Source</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Lifecycle</th>
              <th className="px-4 py-3">Policy Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {sources.map((s) => (
              <tr key={s.id}>
                <td className="px-4 py-3">
                  <div className="font-semibold text-slate-900">{s.source_name}</div>
                  <div className="text-slate-400">{s.canonical_url}</div>
                </td>
                <td className="px-4 py-3">{s.source_type}</td>
                <td className="px-4 py-3 capitalize">{s.lifecycle_status}</td>
                <td className="px-4 py-3 capitalize">
                  {s.current_policy?.access_policy_status || "unknown"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
