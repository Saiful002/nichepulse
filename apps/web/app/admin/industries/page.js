"use client";

import { useCallback, useEffect, useState } from "react";
import { Archive, Plus } from "lucide-react";
import { apiFetch } from "../../../lib/api-client";

export default function AdminIndustriesPage() {
  const [industries, setIndustries] = useState([]);
  const [name, setName] = useState("");
  const [parentId, setParentId] = useState("");
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    const res = await apiFetch("/api/v1/admin/industries?include_archived=true");
    setIndustries(res.industries || []);
  }, []);

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, [load]);

  async function handleCreate(e) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/api/v1/admin/industries", {
        method: "POST",
        body: { name, parent_id: parentId || null },
      });
      setName("");
      setParentId("");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleArchive(id) {
    setError(null);
    try {
      await apiFetch(`/api/v1/admin/industries/${id}/archive`, { method: "POST" });
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-lg font-semibold text-slate-900">Admin — Industry Taxonomy</h1>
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
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="New industry / niche name"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs"
        />
        <select
          value={parentId}
          onChange={(e) => setParentId(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
        >
          <option value="">Top-level (Level 1)</option>
          {industries
            .filter((i) => i.hierarchy_level < 3 && i.status === "active")
            .map((i) => (
              <option key={i.id} value={i.id}>
                L{i.hierarchy_level}: {i.name}
              </option>
            ))}
        </select>
        <button
          type="submit"
          className="inline-flex items-center gap-1 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Industry
        </button>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="divide-y divide-slate-100">
          {industries.map((i) => (
            <div key={i.id} className="flex items-center justify-between px-4 py-3 text-xs">
              <div>
                <span className="font-semibold text-slate-900">
                  {"— ".repeat(Math.max(0, i.hierarchy_level - 1))}
                  {i.name}
                </span>{" "}
                <span className="text-slate-400">({i.slug})</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="rounded-full bg-slate-100 px-2 py-0.5 capitalize text-slate-600">
                  {i.status}
                </span>
                {i.status === "active" ? (
                  <button
                    type="button"
                    onClick={() => handleArchive(i.id)}
                    className="rounded p-1 text-rose-600 hover:bg-rose-50"
                  >
                    <Archive className="h-3.5 w-3.5" />
                  </button>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
