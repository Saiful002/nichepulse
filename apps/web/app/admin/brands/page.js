"use client";

import { useCallback, useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { apiFetch } from "../../../lib/api-client";

export default function AdminBrandsPage() {
  const [brands, setBrands] = useState([]);
  const [name, setName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [status, setStatus] = useState("approved");
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    const res = await apiFetch("/api/v1/admin/brands?page_size=50");
    setBrands(res.brands || []);
  }, []);

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, [load]);

  async function handleCreate(e) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/api/v1/admin/brands", {
        method: "POST",
        body: {
          name,
          official_website_url: websiteUrl || null,
          status,
          verification_status: status === "approved" ? "verified" : "unverified",
        },
      });
      setName("");
      setWebsiteUrl("");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-lg font-semibold text-slate-900">Admin — Global Brand Directory</h1>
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
          placeholder="Canonical brand name"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs"
        />
        <input
          value={websiteUrl}
          onChange={(e) => setWebsiteUrl(e.target.value)}
          placeholder="https://brand.example"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-xs"
        />
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
        >
          <option value="approved">Approved</option>
          <option value="pending">Pending</option>
        </select>
        <button
          type="submit"
          className="inline-flex items-center gap-1 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white"
        >
          <Plus className="h-3.5 w-3.5" />
          Add Brand
        </button>
      </form>

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Brand</th>
              <th className="px-4 py-3">Primary Domain</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Verification</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {brands.map((b) => (
              <tr key={b.id}>
                <td className="px-4 py-3 font-semibold text-slate-900">{b.name}</td>
                <td className="px-4 py-3 text-slate-500">{b.primary_domain || "—"}</td>
                <td className="px-4 py-3 capitalize">{b.status}</td>
                <td className="px-4 py-3 capitalize">{b.verification_status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
