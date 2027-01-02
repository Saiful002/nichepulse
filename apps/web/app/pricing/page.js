"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Check, Loader2 } from "lucide-react";
import BrandMark from "../../components/BrandMark";

export default function PublicPricingPage() {
  const [plans, setPlans] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    fetch("/api/v1/billing/plans")
      .then((r) => r.json())
      .then((d) => {
        if (active) setPlans(d.plans || []);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-700 text-white">
              <BrandMark className="h-4 w-4" />
            </div>
            <span className="text-base font-semibold text-slate-900">SignalIntel</span>
          </Link>
          <div className="flex items-center gap-3">
            <Link href="/login" className="text-xs font-medium text-slate-600 hover:text-slate-900">
              Sign In
            </Link>
            <Link
              href="/register"
              className="rounded-lg bg-brand-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-800"
            >
              Get Started
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="text-center">
          <span className="rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-800">
            Transparent SaaS Pricing
          </span>
          <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            Turn Market Signals Into Business Intelligence
          </h1>
          <p className="mx-auto mt-3 max-w-2xl text-sm text-slate-600">
            Choose the SignalIntel plan that matches your competitor coverage, AI intelligence
            frequency, and automated executive reporting needs.
          </p>
        </div>

        {loading ? (
          <div className="flex justify-center py-16">
            <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
          </div>
        ) : (
          <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {plans.map((p) => {
              const monthly = (p.prices || []).find((pr) => pr.billing_interval === "monthly");
              const dollars = monthly ? (monthly.amount_minor / 100).toFixed(0) : "0";
              const popular = p.code === "professional";
              return (
                <div
                  key={p.id}
                  className={`flex flex-col justify-between rounded-2xl border bg-white p-6 shadow-xs ${
                    popular ? "border-brand-600 ring-2 ring-brand-600/20" : "border-slate-200"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-bold text-slate-900">{p.name}</h2>
                      {popular ? (
                        <span className="rounded-full bg-brand-700 px-2 py-0.5 text-[10px] font-semibold text-white">
                          Popular
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-1.5 text-xs text-slate-500">{p.description}</p>
                    <div className="mt-4 flex items-baseline gap-1">
                      <span className="text-3xl font-bold text-slate-900">${dollars}</span>
                      <span className="text-xs text-slate-500">/ month</span>
                    </div>

                    <ul className="mt-5 space-y-2 text-xs text-slate-700">
                      <li className="flex items-center gap-2">
                        <Check className="h-3.5 w-3.5 text-brand-700" />
                        Up to <strong>{p.limits?.competitors_per_workspace}</strong> competitors (
                        {p.limits?.auto_competitors_per_workspace} AI-discovered)
                      </li>
                      <li className="flex items-center gap-2">
                        <Check className="h-3.5 w-3.5 text-brand-700" />
                        <strong>{p.limits?.on_demand_analysis_per_period}</strong> AI intelligence
                        runs / mo
                      </li>
                      <li className="flex items-center gap-2">
                        <Check className="h-3.5 w-3.5 text-brand-700" />
                        <strong>{p.limits?.reports_per_period}</strong> automated reports / mo
                      </li>
                      <li className="flex items-center gap-2">
                        <Check className="h-3.5 w-3.5 text-brand-700" />
                        <strong>{p.limits?.historical_access_days}</strong> days historical access
                      </li>
                      <li className="flex items-center gap-2">
                        <Check className="h-3.5 w-3.5 text-brand-700" />
                        <strong>{p.limits?.team_members_per_org}</strong> team member(s)
                      </li>
                    </ul>
                  </div>

                  <Link
                    href={`/dashboard/billing?select=${p.code}`}
                    className={`mt-6 inline-flex w-full items-center justify-center rounded-lg px-4 py-2 text-xs font-semibold transition ${
                      popular
                        ? "bg-brand-700 text-white hover:bg-brand-800"
                        : "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50"
                    }`}
                  >
                    Select {p.name}
                  </Link>
                </div>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
