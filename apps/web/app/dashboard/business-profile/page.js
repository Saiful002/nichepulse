"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { apiFetch } from "../../../lib/api-client";
import { PERMISSIONS, hasPermission } from "../../../lib/permissions";
import { useWorkspace } from "../../../contexts/workspace-context";

export default function BusinessProfilePage() {
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;
  const canEdit = hasPermission(activeWorkspace, PERMISSIONS.BUSINESS_PROFILE_UPDATE);

  const [industries, setIndustries] = useState([]);
  const [completeness, setCompleteness] = useState(null);
  const [businessName, setBusinessName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [description, setDescription] = useState("");
  const [industryId, setIndustryId] = useState("");
  const [businessModel, setBusinessModel] = useState("dtc_ecommerce");
  const [companySize, setCompanySize] = useState("1-10");
  const [revenueRange, setRevenueRange] = useState("");
  const [primaryCountry, setPrimaryCountry] = useState("US");
  const [objectivesText, setObjectivesText] = useState("monitor_competitors, improve_pricing_strategy");
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!orgId) return;
    Promise.all([
      apiFetch("/api/v1/industries"),
      apiFetch("/api/v1/business-profile", { organizationId: orgId }),
      apiFetch("/api/v1/business-profile/completeness", { organizationId: orgId }),
    ])
      .then(([indRes, bpRes, compRes]) => {
        setIndustries(indRes.industries || []);
        setCompleteness(compRes.completeness);
        const bp = bpRes.business_profile;
        if (bp) {
          setBusinessName(bp.business_name || "");
          setWebsiteUrl(bp.website_url || "");
          setDescription(bp.business_description || "");
          setIndustryId(bp.primary_industry_id || "");
          setBusinessModel(bp.business_model || "dtc_ecommerce");
          setCompanySize(bp.company_size_range || "1-10");
          setRevenueRange(bp.revenue_range || "");
          setPrimaryCountry(bp.primary_market_country_code || "US");
          setObjectivesText((bp.business_objectives_json || []).join(", "));
        }
      })
      .catch((err) => setError(err.message));
  }, [orgId]);

  async function handleSave(e) {
    e.preventDefault();
    if (!orgId || !canEdit) return;
    setSaving(true);
    setError(null);
    setFeedback(null);
    try {
      await apiFetch("/api/v1/business-profile", {
        method: "PUT",
        organizationId: orgId,
        body: {
          business_name: businessName,
          business_description: description,
          website_url: websiteUrl || null,
          primary_industry_id: industryId || null,
          business_model: businessModel,
          company_size_range: companySize,
          revenue_range: revenueRange || null,
          primary_market_country_code: primaryCountry,
          business_objectives: objectivesText
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        },
      });
      const compRes = await apiFetch("/api/v1/business-profile/completeness", {
        organizationId: orgId,
      });
      setCompleteness(compRes.completeness);
      setFeedback("Business profile saved.");
    } catch (err) {
      setError(err.message || "Could not save business profile.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="max-w-3xl space-y-6">
      <div className="flex items-center justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Business Profile</h1>
          <p className="text-xs text-slate-500">
            Private workspace configuration used to personalize future intelligence reports.
          </p>
        </div>
        <div className="text-right">
          <div className="text-xl font-semibold text-brand-700">
            {completeness?.completion_percentage ?? 0}%
          </div>
          <div className="text-[11px] text-slate-500">Completeness</div>
        </div>
      </div>

      <form
        onSubmit={handleSave}
        className="space-y-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        {feedback ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-800">
            {feedback}
          </div>
        ) : null}
        {error ? (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs text-rose-700">
            {error}
          </div>
        ) : null}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-700">Business Name</label>
            <input
              required
              disabled={!canEdit}
              value={businessName}
              onChange={(e) => setBusinessName(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Website URL</label>
            <input
              disabled={!canEdit}
              value={websiteUrl}
              onChange={(e) => setWebsiteUrl(e.target.value)}
              placeholder="https://yourbrand.com"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-700">Primary Industry</label>
            <select
              disabled={!canEdit}
              value={industryId}
              onChange={(e) => setIndustryId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm disabled:bg-slate-50"
            >
              <option value="">-- Select --</option>
              {industries.map((ind) => (
                <option key={ind.id} value={ind.id}>
                  {"— ".repeat(Math.max(0, ind.hierarchy_level - 1))}
                  {ind.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Business Model</label>
            <select
              disabled={!canEdit}
              value={businessModel}
              onChange={(e) => setBusinessModel(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm disabled:bg-slate-50"
            >
              <option value="dtc_ecommerce">DTC Ecommerce</option>
              <option value="retail">Retail</option>
              <option value="wholesale">Wholesale</option>
              <option value="b2b">B2B</option>
              <option value="marketplace_seller">Marketplace Seller</option>
              <option value="service_based">Service-Based</option>
              <option value="other">Other</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Primary Market (ISO-2)</label>
            <input
              disabled={!canEdit}
              maxLength={2}
              value={primaryCountry}
              onChange={(e) => setPrimaryCountry(e.target.value.toUpperCase())}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase disabled:bg-slate-50"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-700">Company Size</label>
            <input
              disabled={!canEdit}
              value={companySize}
              onChange={(e) => setCompanySize(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Revenue Range (Optional)</label>
            <input
              disabled={!canEdit}
              value={revenueRange}
              onChange={(e) => setRevenueRange(e.target.value)}
              placeholder="Optional"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-700">
            Business Objectives (comma-separated)
          </label>
          <input
            disabled={!canEdit}
            value={objectivesText}
            onChange={(e) => setObjectivesText(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-slate-700">Business Description</label>
          <textarea
            rows={3}
            disabled={!canEdit}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-50"
          />
        </div>

        {canEdit ? (
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
          >
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
            Save Business Profile
          </button>
        ) : null}
      </form>
    </div>
  );
}
