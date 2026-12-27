"use client";

import { Activity, ExternalLink } from "lucide-react";
import { getApiBaseUrl } from "../lib/api";

export default function TopNav() {
  const apiDocsUrl = `${getApiBaseUrl()}/docs`;

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200/80 bg-white/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6 lg:px-8">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-700 text-white shadow-sm">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-base font-semibold tracking-tight text-slate-900">
                NichePulse
              </span>
              <span className="rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700">
                v0.1.0 Foundation
              </span>
            </div>
            <p className="text-xs text-slate-500">
              AI Competitive Intelligence Platform
            </p>
          </div>
        </div>

        <nav className="flex items-center gap-4 text-sm">
          <a
            href="#status"
            className="hidden font-medium text-slate-600 transition hover:text-slate-900 sm:inline"
          >
            System Status
          </a>
          <a
            href="#architecture"
            className="hidden font-medium text-slate-600 transition hover:text-slate-900 sm:inline"
          >
            Architecture
          </a>
          <a
            href={apiDocsUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-sm transition hover:border-slate-300 hover:bg-slate-50"
          >
            API Docs
            <ExternalLink className="h-3.5 w-3.5 text-slate-400" />
          </a>
        </nav>
      </div>
    </header>
  );
}
