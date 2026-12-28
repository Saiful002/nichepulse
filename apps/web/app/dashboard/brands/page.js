"use client";

import { useCallback, useEffect, useState } from "react";
import { Archive, Loader2, Plus, Star } from "lucide-react";
import { apiFetch } from "../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../lib/permissions";
import { useWorkspace } from "../../../contexts/workspace-context";

export default function OwnBrandsPage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canManage = hasPermission(activeWorkspace, PERMISSIONS.ORGANIZATION_BRANDS_MANAGE);

  const [brands, setBrands] = useState([]);
  const [brandName, setBrandName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [requestReview, setRequestReview] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const loadBrands = useCallback(async () => {
    if (!orgId) return;
    const res = await apiFetch("/api/v1/organization-brands", { organizationId: orgId });
    setBrands(res.organization_brands || []);
  }, [orgId]);

  useEffect(() => {
    loadBrands().catch((e) => setError(e.message));
  }, [loadBrands]);

  async function handleAdd(e) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiFetch("/api/v1/organization-brands", {
        method: "POST",
        organizationId: orgId,
        body: {
          brand_name: brandName,
          website_url: websiteUrl || null,
          request_global_review: requestReview,
        },
      });
      setBrandName("");
      setWebsiteUrl("");
      setRequestReview(false);
      await loadBrands();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  async function handleSetPrimary(id) {
    await apiFetch(`/api/v1/organization-brands/${id}/set-primary`, {
      method: "POST",
      organizationId: orgId,
    });
    await loadBrands();
  }

  async function handleArchive(id) {
    if (!window.confirm("Archive this own brand?")) return;
    await apiFetch(`/api/v1/organization-brands/${id}/archive`, {
      method: "POST",
      organizationId: orgId,
    });
    await loadBrands();
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">Own Brands</h1>
        <p className="text-xs text-slate-500">
          Register your own brands privately to prevent accidentally tracking yourself as a
          competitor.
        </p>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {error}
        </div>
      ) : null}

      {canManage ? (
        <form
          onSubmit={handleAdd}
          className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <input
              required
              value={brandName}
              onChange={(e) => setBrandName(e.target.value)}
              placeholder="Your brand name"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              value={websiteUrl}
              onChange={(e) => setWebsiteUrl(e.target.value)}
              placeholder="https://yourbrand.com (optional)"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="inline-flex items-center gap-2 text-xs text-slate-600">
              <input
                type="checkbox"
                checked={requestReview}
                onChange={(e) => setRequestReview(e.target.checked)}
              />
              Optionally submit for global directory review
            </label>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
            >
              {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
              Add Own Brand
            </button>
          </div>
        </form>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2">
        {brands.map((b) => (
          <div key={b.id} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2 font-semibold text-slate-900">
                  {b.brand_name}
                  {b.is_primary ? (
                    <span className="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700">
                      Primary
                    </span>
                  ) : null}
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  {b.website_url || "No public website yet"}
                </div>
                <div className="mt-2 text-[11px] uppercase tracking-wider text-slate-400">
                  Status: {b.association_status.replace("_", " ")}
                </div>
              </div>
              {canManage ? (
                <div className="flex items-center gap-1">
                  {!b.is_primary ? (
                    <button
                      type="button"
                      onClick={() => handleSetPrimary(b.id)}
                      title="Set as primary"
                      className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
                    >
                      <Star className="h-4 w-4" />
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => handleArchive(b.id)}
                    title="Archive"
                    className="rounded-md p-1.5 text-rose-600 hover:bg-rose-50"
                  >
                    <Archive className="h-4 w-4" />
                  </button>
                </div>
              ) : null}
            </div>
          </div>
        ))}
        {brands.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-6 text-xs text-slate-500">
            No own brands registered yet.
          </div>
        ) : null}
      </div>
    </div>
  );
}
