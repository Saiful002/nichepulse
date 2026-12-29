"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, ExternalLink, Loader2 } from "lucide-react";
import { apiFetch } from "../../../../../lib/api-client";
import { useWorkspace } from "../../../../../contexts/workspace-context";

export default function ProductPriceHistoryPage({ params }) {
  const { id } = use(params);
  const { activeWorkspace } = useWorkspace();
  const orgId = activeWorkspace?.id;

  const [detail, setDetail] = useState(null);
  const [priceData, setPriceData] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!orgId || !id) return;
    setLoading(true);
    Promise.all([
      apiFetch(`/api/v1/collection/products/${id}`, { organizationId: orgId }),
      apiFetch(`/api/v1/collection/products/${id}/price-history`, { organizationId: orgId }),
      apiFetch(`/api/v1/collection/products/${id}/history`, { organizationId: orgId }),
    ])
      .then(([dRes, pRes, hRes]) => {
        setDetail(dRes);
        setPriceData(pRes);
        setHistory(hRes.snapshots || []);
      })
      .finally(() => setLoading(false));
  }, [orgId, id]);

  if (loading) {
    return (
      <div className="flex justify-center py-12">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  if (!detail?.product) {
    return <div className="text-sm text-slate-600">Product not found.</div>;
  }

  const product = detail.product;
  const snapshots = priceData?.snapshots || [];
  const points = snapshots
    .map((s) => ({ price: Number(s.current_price), ts: s.observed_at }))
    .filter((pt) => !Number.isNaN(pt.price));

  const minP = points.length ? Math.min(...points.map((p) => p.price)) : 0;
  const maxP = points.length ? Math.max(...points.map((p) => p.price)) : 100;
  const span = maxP - minP || 1;

  const svgPoints = points
    .map((pt, idx) => {
      const x = points.length === 1 ? 300 : 40 + (idx / (points.length - 1)) * 520;
      const y = 160 - ((pt.price - minP) / span) * 120;
      return `${x},${y}`;
    })
    .join(" ");

  return (
    <div className="space-y-6">
      <Link
        href="/dashboard/collection"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Data Collection
      </Link>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold text-slate-900">{product.product_name}</h1>
            <a
              href={product.product_url}
              target="_blank"
              rel="noreferrer"
              className="mt-1 inline-flex items-center gap-1 text-xs text-brand-700 hover:underline"
            >
              {product.product_url}
              <ExternalLink className="h-3 w-3" />
            </a>
          </div>
          <div className="text-right">
            <div className="text-lg font-semibold text-slate-900">
              {product.current_price !== null
                ? `${product.currency || ""} ${product.current_price}`
                : "Price Unavailable"}
            </div>
            <div className="text-xs capitalize text-slate-500">
              {product.availability_status.replaceAll("_", " ")}
            </div>
          </div>
        </div>

        {/* Observed Price Summary */}
        <div className="mt-5 grid gap-3 sm:grid-cols-4 text-xs">
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
            <div className="text-slate-400">Latest Observed</div>
            <div className="mt-0.5 font-semibold text-slate-900">
              {priceData?.summary?.latest_observed_price
                ? `${priceData.currency} ${priceData.summary.latest_observed_price}`
                : "—"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
            <div className="text-slate-400">Lowest Observed</div>
            <div className="mt-0.5 font-semibold text-emerald-700">
              {priceData?.summary?.lowest_observed_price
                ? `${priceData.currency} ${priceData.summary.lowest_observed_price}`
                : "—"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
            <div className="text-slate-400">Highest Observed</div>
            <div className="mt-0.5 font-semibold text-rose-700">
              {priceData?.summary?.highest_observed_price
                ? `${priceData.currency} ${priceData.summary.highest_observed_price}`
                : "—"}
            </div>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-3">
            <div className="text-slate-400">Observations</div>
            <div className="mt-0.5 font-semibold text-slate-900">
              {priceData?.summary?.observation_count ?? 0}
            </div>
          </div>
        </div>

        {/* SVG Price History Chart (M04.55) */}
        <div className="mt-6">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Observed Price History ({priceData?.currency || "N/A"})
            </h2>
            <span className="text-[11px] text-slate-400">{priceData?.coverage_note}</span>
          </div>

          {points.length === 0 ? (
            <div className="mt-3 rounded-xl border border-slate-100 bg-slate-50 p-6 text-center text-xs text-slate-500">
              No price observations recorded for this product yet.
            </div>
          ) : (
            <div className="mt-3 overflow-x-auto rounded-xl border border-slate-100 bg-slate-50/60 p-4">
              <svg viewBox="0 0 600 190" className="h-44 w-full">
                <polyline
                  fill="none"
                  stroke="#0f766e"
                  strokeWidth="2.5"
                  points={svgPoints}
                />
                {points.map((pt, idx) => {
                  const x = points.length === 1 ? 300 : 40 + (idx / (points.length - 1)) * 520;
                  const y = 160 - ((pt.price - minP) / span) * 120;
                  return (
                    <g key={idx}>
                      <circle cx={x} cy={y} r="4" fill="#0f766e" />
                      <text x={x} y={y - 10} textAnchor="middle" fontSize="10" fill="#334155">
                        {pt.price.toFixed(2)}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
          )}
        </div>

        {/* Snapshot History */}
        <div className="mt-6">
          <h2 className="text-sm font-semibold text-slate-900">Historical Product Snapshots</h2>
          <div className="mt-2 divide-y divide-slate-100 text-xs">
            {history.map((h) => (
              <div key={h.id} className="flex items-center justify-between py-2.5">
                <div>
                  <span className="font-medium text-slate-800">{h.product_name}</span>
                  <span className="ml-2 text-slate-400">
                    ({h.availability_status.replaceAll("_", " ")})
                  </span>
                </div>
                <span className="text-slate-500">
                  {new Date(h.observed_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
