import { Layers, ShieldCheck, Sparkles, Workflow } from "lucide-react";
import TopNav from "../components/TopNav";
import StatusPanel from "../components/StatusPanel";

const FOUNDATION_PILLARS = [
  {
    title: "Modular FastAPI Core",
    description:
      "Typed Pydantic v2 settings, structured JSON logging, Request ID tracing, and standardized API error envelopes.",
    icon: Layers,
  },
  {
    title: "PostgreSQL & Alembic",
    description:
      "SQLAlchemy 2.x session lifecycle and version-controlled migrations ready for tenant-isolated business schemas.",
    icon: ShieldCheck,
  },
  {
    title: "Evidence-First AI Ready",
    description:
      "Architected for bounded Google Gemini intelligence extraction and verifiable weekly DTC skincare reports.",
    icon: Sparkles,
  },
  {
    title: "Async & Orchestration Ready",
    description:
      "Redis connectivity and containerized service topology prepared for Celery workers and n8n workflows.",
    icon: Workflow,
  },
];

export default function HomePage() {
  return (
    <div className="flex min-h-screen flex-col">
      <TopNav />

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-10 px-4 py-10 sm:px-6 lg:px-8">
        <section className="rounded-2xl border border-slate-200 bg-gradient-to-br from-slate-900 via-slate-900 to-brand-900 p-8 text-white shadow-sm sm:p-10">
          <div className="max-w-2xl">
            <span className="inline-flex items-center rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium text-brand-100">
              Milestone 01 · Project Foundation
            </span>
            <h1 className="mt-4 text-3xl font-semibold tracking-tight sm:text-4xl">
              Evidence-Backed Competitive Intelligence for Skincare &amp; Beauty
              DTC Brands
            </h1>
            <p className="mt-4 text-sm leading-relaxed text-slate-300 sm:text-base">
              SignalIntel monitors approved competitor sources, preserves
              append-only price and product history, and delivers verified
              weekly intelligence powered by Google Gemini. This shell verifies
              core runtime infrastructure before onboarding and workspace
              features begin in Milestone 02.
            </p>
          </div>
        </section>

        <StatusPanel />

        <section id="architecture" className="space-y-4">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Foundation Architecture
            </h2>
            <p className="text-sm text-slate-500">
              Core building blocks established in Milestone 01.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {FOUNDATION_PILLARS.map((pillar) => {
              const Icon = pillar.icon;
              return (
                <div
                  key={pillar.title}
                  className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-700">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="mt-4 text-sm font-semibold text-slate-900">
                    {pillar.title}
                  </h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-500">
                    {pillar.description}
                  </p>
                </div>
              );
            })}
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 py-5 text-xs text-slate-500 sm:flex-row sm:px-6 lg:px-8">
          <span>SignalIntel — AI Business Intelligence Platform</span>
          <span>Foundation Shell · Next.js (JavaScript) + FastAPI</span>
        </div>
      </footer>
    </div>
  );
}
