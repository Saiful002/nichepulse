"use client";

import Link from "next/link";
import { ExternalLink } from "lucide-react";
import BrandMark from "./BrandMark";
import { getApiBaseUrl } from "../lib/api";
import { useAuth } from "../contexts/auth-context";

export default function TopNav() {
  const apiDocsUrl = `${getApiBaseUrl()}/docs`;
  const { user, loading } = useAuth();

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6 lg:px-8">
        <Link href="/" aria-label="SignalIntel Home" className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-700 text-white shadow-sm">
            <BrandMark className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-base font-semibold tracking-tight text-slate-900">
                SignalIntel
              </span>
              <span className="rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700">
                v0.2.0
              </span>
            </div>
            <p className="text-xs text-slate-500">Turn Market Signals Into Business Intelligence</p>
          </div>
        </Link>

        <nav className="flex items-center gap-3 text-sm">
          <a
            href={apiDocsUrl}
            target="_blank"
            rel="noreferrer"
            className="hidden items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-sm transition hover:border-slate-300 hover:bg-slate-50 sm:inline-flex"
          >
            API Docs
            <ExternalLink className="h-3.5 w-3.5 text-slate-400" />
          </a>

          {!loading && user ? (
            <Link
              href="/dashboard"
              className="rounded-lg bg-brand-700 px-3.5 py-1.5 text-xs font-medium text-white shadow-sm transition hover:bg-brand-600"
            >
              Open Dashboard
            </Link>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-lg px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
              >
                Sign In
              </Link>
              <Link
                href="/register"
                className="rounded-lg bg-brand-700 px-3.5 py-1.5 text-xs font-medium text-white shadow-sm transition hover:bg-brand-600"
              >
                Get Started
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
