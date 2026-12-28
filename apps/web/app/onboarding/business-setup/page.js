"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, ChevronLeft, ChevronRight, Loader2, Sparkles } from "lucide-react";
import { apiFetch } from "../../../lib/api-client";
import { useWorkspace } from "../../../contexts/workspace-context";

const STEPS = [
  { key: "business_info", label: "Business Info" },
  { key: "industry", label: "Industry" },
  { key: "market", label: "Market" },
  { key: "own_brand", label: "Own Brand" },
  { key: "competitors", label: "Competitors" },
  { key: "monitoring", label: "Monitoring" },
  { key: "data_sources", label: "Data Sources" },
  { key: "review", label: "Review" },
];

export default function BusinessOnboardingWizardPage() {
  const router = useRouter();
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;

  const [stepIdx, setStepIdx] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const [industries, setIndustries] = useState([]);
  const [approvedBrands, setApprovedBrands] = useState([]);
  const [approvedSources, setApprovedSources] = useState([]);
  const [categories, setCategories] = useState([]);
  const [markets, setMarkets] = useState([]);
  const [onboardingStatus, setOnboardingStatus] = useState(null);

  // Step form states
  const [bizName, setBizName] = useState("");
  const [bizWebsite, setBizWebsite] = useState("");
  const [bizDesc, setBizDesc] = useState("");
  const [bizModel, setBizModel] = useState("dtc_ecommerce");
  const [industryId, setIndustryId] = useState("");
  const [marketCountry, setMarketCountry] = useState("US");
  const [marketCurrency, setMarketCurrency] = useState("USD");
  const [marketLang, setMarketLang] = useState("en-US");
  const [marketTz, setMarketTz] = useState("America/New_York");
  const [ownBrandName, setOwnBrandName] = useState("");
  const [selectedCompBrandId, setSelectedCompBrandId] = useState("");
  const [customCompName, setCustomCompName] = useState("");
  const [selectedSourceId, setSelectedSourceId] = useState("");

  useEffect(() => {
    if (!orgId) return;
    setLoading(true);
    Promise.all([
      apiFetch("/api/v1/industries"),
      apiFetch("/api/v1/brands?page_size=50"),
      apiFetch("/api/v1/data-sources?page_size=50"),
      apiFetch("/api/v1/intelligence-categories"),
      apiFetch("/api/v1/markets", { organizationId: orgId }),
      apiFetch("/api/v1/business-profile", { organizationId: orgId }),
      apiFetch("/api/v1/onboarding/status", { organizationId: orgId }),
    ])
      .then(([indRes, brRes, srcRes, catRes, mktRes, bpRes, onbRes]) => {
        setIndustries(indRes.industries || []);
        setApprovedBrands(brRes.brands || []);
        setApprovedSources(srcRes.data_sources || []);
        setCategories(catRes.categories || []);
        setMarkets(mktRes.markets || []);
        setOnboardingStatus(onbRes.onboarding);

        if (bpRes.business_profile) {
          setBizName(bpRes.business_profile.business_name || "");
          setBizWebsite(bpRes.business_profile.website_url || "");
          setBizDesc(bpRes.business_profile.business_description || "");
          setBizModel(bpRes.business_profile.business_model || "dtc_ecommerce");
          setIndustryId(bpRes.business_profile.primary_industry_id || "");
        } else if (activeWorkspace?.name) {
          setBizName(activeWorkspace.name);
        }

        const resumeIdx = STEPS.findIndex((s) => s.key === onbRes.onboarding?.current_step);
        if (resumeIdx >= 0) setStepIdx(resumeIdx);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [orgId, activeWorkspace?.name]);

  async function saveAndNext() {
    if (!orgId) return;
    setSaving(true);
    setError(null);
    const current = STEPS[stepIdx].key;
    const next = STEPS[Math.min(stepIdx + 1, STEPS.length - 1)].key;

    try {
      if (current === "business_info" || current === "industry") {
        await apiFetch("/api/v1/business-profile", {
          method: "PUT",
          organizationId: orgId,
          body: {
            business_name: bizName || activeWorkspace.name,
            business_description: bizDesc,
            website_url: bizWebsite || null,
            primary_industry_id: industryId || null,
            business_model: bizModel,
            primary_market_country_code: marketCountry,
            business_objectives: ["monitor_competitors", "improve_pricing_strategy"],
          },
        });
      } else if (current === "market" && markets.length === 0) {
        const mRes = await apiFetch("/api/v1/markets", {
          method: "POST",
          organizationId: orgId,
          body: {
            country_code: marketCountry,
            currency_code: marketCurrency,
            language_code: marketLang,
            timezone: marketTz,
            is_primary: true,
          },
        });
        setMarkets([mRes.market]);
      } else if (current === "own_brand" && ownBrandName.trim()) {
        await apiFetch("/api/v1/organization-brands", {
          method: "POST",
          organizationId: orgId,
          body: { brand_name: ownBrandName.trim(), is_primary: true },
        }).catch(() => {});
      } else if (current === "competitors" && (selectedCompBrandId || customCompName.trim())) {
        const primaryMkt = markets.find((m) => m.is_primary) || markets[0];
        if (primaryMkt) {
          await apiFetch("/api/v1/competitors", {
            method: "POST",
            organizationId: orgId,
            body: selectedCompBrandId
              ? {
                  brand_id: selectedCompBrandId,
                  organization_market_id: primaryMkt.id,
                  competitor_type: "direct",
                  priority: "high",
                }
              : {
                  custom_brand_name: customCompName.trim(),
                  organization_market_id: primaryMkt.id,
                  competitor_type: "direct",
                  priority: "medium",
                },
          }).catch(() => {});
        }
      } else if (current === "data_sources" && selectedSourceId) {
        const primaryMkt = markets.find((m) => m.is_primary) || markets[0];
        if (primaryMkt) {
          await apiFetch("/api/v1/source-subscriptions", {
            method: "POST",
            organizationId: orgId,
            body: {
              data_source_id: selectedSourceId,
              organization_market_id: primaryMkt.id,
              desired_frequency: "weekly",
            },
          }).catch(() => {});
        }
      }

      const upd = await apiFetch(`/api/v1/onboarding/steps/${current}`, {
        method: "PUT",
        organizationId: orgId,
        body: { next_step: next },
      });
      setOnboardingStatus(upd.onboarding);
      setStepIdx((prev) => Math.min(prev + 1, STEPS.length - 1));
    } catch (err) {
      setError(err.message || "Could not save onboarding step.");
    } finally {
      setSaving(false);
    }
  }

  async function handleFinish() {
    setSaving(true);
    setError(null);
    try {
      await apiFetch("/api/v1/onboarding/complete", {
        method: "POST",
        organizationId: orgId,
      });
      router.push("/dashboard");
    } catch (err) {
      setError(err.message || "Complete all required steps before finishing.");
    } finally {
      setSaving(false);
    }
  }

  if (loading || !orgId) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  const stepKey = STEPS[stepIdx].key;

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-brand-700">
              <Sparkles className="h-3.5 w-3.5" />
              Business Setup Wizard
            </div>
            <h1 className="mt-1 text-2xl font-semibold text-slate-900">
              Step {stepIdx + 1} of {STEPS.length}: {STEPS[stepIdx].label}
            </h1>
          </div>
          <button
            type="button"
            onClick={() => router.push("/dashboard")}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Exit to Dashboard
          </button>
        </div>

        {/* Progress Bar */}
        <div className="grid grid-cols-4 gap-2 sm:grid-cols-8">
          {STEPS.map((s, idx) => (
            <button
              key={s.key}
              type="button"
              onClick={() => setStepIdx(idx)}
              className={`rounded-lg px-2 py-1.5 text-[11px] font-medium transition ${
                idx === stepIdx
                  ? "bg-brand-700 text-white"
                  : idx < stepIdx
                    ? "bg-brand-100 text-brand-800"
                    : "bg-slate-200/70 text-slate-500"
              }`}
            >
              {s.label}
            </button>
          ))}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          {error ? (
            <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
              {error}
            </div>
          ) : null}

          {stepKey === "business_info" ? (
            <div className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700">Business Name</label>
                <input
                  value={bizName}
                  onChange={(e) => setBizName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Website URL (optional)</label>
                <input
                  value={bizWebsite}
                  onChange={(e) => setBizWebsite(e.target.value)}
                  placeholder="https://yourbrand.com"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Business Model</label>
                <select
                  value={bizModel}
                  onChange={(e) => setBizModel(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="dtc_ecommerce">DTC Ecommerce</option>
                  <option value="retail">Retail</option>
                  <option value="wholesale">Wholesale</option>
                  <option value="b2b">B2B</option>
                  <option value="marketplace_seller">Marketplace Seller</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Description</label>
                <textarea
                  rows={3}
                  value={bizDesc}
                  onChange={(e) => setBizDesc(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>
          ) : null}

          {stepKey === "industry" ? (
            <div className="space-y-3">
              <label className="block text-xs font-medium text-slate-700">
                Select Primary Industry / Niche
              </label>
              <select
                value={industryId}
                onChange={(e) => setIndustryId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="">-- Choose Industry --</option>
                {industries.map((ind) => (
                  <option key={ind.id} value={ind.id}>
                    {"— ".repeat(Math.max(0, ind.hierarchy_level - 1))}
                    {ind.name}
                  </option>
                ))}
              </select>
            </div>
          ) : null}

          {stepKey === "market" ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700">Country (ISO-2)</label>
                <input
                  value={marketCountry}
                  onChange={(e) => setMarketCountry(e.target.value.toUpperCase())}
                  maxLength={2}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Currency (ISO-3)</label>
                <input
                  value={marketCurrency}
                  onChange={(e) => setMarketCurrency(e.target.value.toUpperCase())}
                  maxLength={3}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Language Tag</label>
                <input
                  value={marketLang}
                  onChange={(e) => setMarketLang(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Timezone</label>
                <input
                  value={marketTz}
                  onChange={(e) => setMarketTz(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>
          ) : null}

          {stepKey === "own_brand" ? (
            <div className="space-y-3">
              <label className="block text-xs font-medium text-slate-700">
                Your Brand Name (stored privately in your workspace)
              </label>
              <input
                value={ownBrandName}
                onChange={(e) => setOwnBrandName(e.target.value)}
                placeholder="e.g. GlowLab Essentials"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          ) : null}

          {stepKey === "competitors" ? (
            <div className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Option A: Select an Approved Brand from Directory
                </label>
                <select
                  value={selectedCompBrandId}
                  onChange={(e) => setSelectedCompBrandId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="">-- Select Approved Brand --</option>
                  {approvedBrands.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.primary_domain || "no domain"})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Option B: Or Add a Private Custom Competitor
                </label>
                <input
                  value={customCompName}
                  onChange={(e) => setCustomCompName(e.target.value)}
                  placeholder="Custom competitor brand name"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>
          ) : null}

          {stepKey === "monitoring" ? (
            <div className="space-y-2">
              <p className="text-xs text-slate-500">
                All {categories.length} intelligence categories default to Weekly monitoring. You can
                fine-tune them anytime under Settings &rarr; Monitoring.
              </p>
              <div className="grid gap-2 sm:grid-cols-2">
                {categories.map((c) => (
                  <div key={c.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                    <div className="text-xs font-semibold text-slate-800">{c.name}</div>
                    <div className="text-[11px] text-slate-500">{c.description}</div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}

          {stepKey === "data_sources" ? (
            <div className="space-y-3">
              <label className="block text-xs font-medium text-slate-700">
                Configure an Approved Data Source (optional — you can skip if pending review)
              </label>
              <select
                value={selectedSourceId}
                onChange={(e) => setSelectedSourceId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="">-- Skip / Configure Later --</option>
                {approvedSources.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.source_name} ({s.current_policy?.access_policy_status || "unknown"})
                  </option>
                ))}
              </select>
            </div>
          ) : null}

          {stepKey === "review" ? (
            <div className="space-y-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                Configuration Summary
              </div>
              <div className="grid gap-3 text-xs sm:grid-cols-2">
                <div className="rounded-lg bg-slate-50 p-3">
                  Profile Completeness:{" "}
                  <strong>{onboardingStatus?.readiness?.summary?.profile_completeness_pct ?? 0}%</strong>
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  Competitors Configured:{" "}
                  <strong>{onboardingStatus?.readiness?.summary?.competitor_count ?? 0}</strong>
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  Collection Config Ready:{" "}
                  <strong>
                    {onboardingStatus?.readiness?.collection_config_ready ? "Yes" : "Pending sources"}
                  </strong>
                </div>
                <div className="rounded-lg bg-slate-50 p-3">
                  Live Collection Engine: <strong>Scheduled for Milestone 04</strong>
                </div>
              </div>
            </div>
          ) : null}

          <div className="mt-6 flex items-center justify-between border-t border-slate-100 pt-4">
            <button
              type="button"
              disabled={stepIdx === 0 || saving}
              onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3.5 py-2 text-xs font-medium text-slate-700 disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
              Back
            </button>

            {stepKey === "review" ? (
              <button
                type="button"
                disabled={saving}
                onClick={handleFinish}
                className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Complete Onboarding
              </button>
            ) : (
              <button
                type="button"
                disabled={saving}
                onClick={saveAndNext}
                className="inline-flex items-center gap-1 rounded-lg bg-brand-700 px-4 py-2 text-xs font-medium text-white shadow-sm hover:bg-brand-600 disabled:opacity-60"
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Save &amp; Continue
                <ChevronRight className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
