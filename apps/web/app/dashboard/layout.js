"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Brain,
  Briefcase,
  Building2,
  CreditCard,
  Database,
  FileText,
  Globe,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  Plus,
  Shield,
  ShieldCheck,
  Sliders,
  Sparkles,
  Tag,
  Target,
  User,
  Users,
  X,
} from "lucide-react";
import BrandMark from "../../components/BrandMark";
import { useAuth } from "../../contexts/auth-context";
import { useWorkspace } from "../../contexts/workspace-context";

const PRIMARY_NAV = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/dashboard/business-profile", label: "Business Profile", icon: Briefcase },
  { href: "/dashboard/brands", label: "Own Brands", icon: Tag },
  { href: "/dashboard/competitors", label: "Competitors", icon: Target },
  { href: "/dashboard/data-sources", label: "Data Sources", icon: Database },
  { href: "/dashboard/collection", label: "Collection & Intel", icon: Activity },
  { href: "/dashboard/intelligence", label: "Intelligence", icon: Brain },
  { href: "/dashboard/reports", label: "Reports", icon: FileText },
];

const SETTINGS_NAV = [
  { href: "/dashboard/settings/markets", label: "Markets", icon: Globe },
  { href: "/dashboard/settings/monitoring", label: "Monitoring", icon: Sliders },
  { href: "/dashboard/settings/workspace", label: "Workspace", icon: Building2 },
  { href: "/dashboard/billing", label: "Billing & Plan", icon: CreditCard },
  { href: "/dashboard/settings/team", label: "Team", icon: Users },
  { href: "/dashboard/settings/profile", label: "Profile", icon: User },
  { href: "/dashboard/settings/security", label: "Security", icon: Shield },
];

export default function DashboardLayout({ children }) {
  const router = useRouter();
  const pathname = usePathname();
  const { user, memberships, loading, logout } = useAuth();
  const { activeWorkspace, switchWorkspace } = useWorkspace();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (loading) return;
    if (!user) {
      router.replace("/login");
    } else if (memberships.length === 0) {
      router.replace("/onboarding/create-workspace");
    }
  }, [loading, user, memberships, router]);

  async function handleLogout() {
    await logout();
    router.replace("/login");
  }

  async function handleWorkspaceChange(e) {
    const nextOrgId = e.target.value;
    if (nextOrgId === "__create_new__") {
      router.push("/onboarding/create-workspace");
      return;
    }
    if (nextOrgId && nextOrgId !== activeWorkspace?.id) {
      await switchWorkspace(nextOrgId);
    }
  }

  if (loading || !user || memberships.length === 0) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  const isSuperAdmin = user.platform_role === "super_admin";

  const renderLinks = (items, onSelect) =>
    items.map((item) => {
      const Icon = item.icon;
      const active =
        item.href === "/dashboard"
          ? pathname === "/dashboard"
          : pathname.startsWith(item.href);
      return (
        <Link
          key={item.href}
          href={item.href}
          onClick={onSelect}
          className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
            active
              ? "bg-brand-50 text-brand-800"
              : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
          }`}
        >
          <Icon className="h-4 w-4 shrink-0" />
          {item.label}
        </Link>
      );
    });

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="hidden w-64 flex-col border-r border-slate-200 bg-white lg:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-200 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-700 text-white">
            <BrandMark className="h-4 w-4" />
          </div>
          <span className="text-base font-semibold text-slate-900">SignalIntel</span>
        </div>

        <div className="border-b border-slate-100 p-4">
          <label
            htmlFor="workspace-switcher"
            className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400"
          >
            Workspace
          </label>
          <select
            id="workspace-switcher"
            value={activeWorkspace?.id || ""}
            onChange={handleWorkspaceChange}
            className="mt-1.5 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-xs font-medium text-slate-800 focus:border-brand-600 focus:bg-white focus:outline-none"
          >
            {memberships.map((m) => (
              <option key={m.organization_id} value={m.organization_id}>
                {m.organization_name} ({m.role})
              </option>
            ))}
            <option value="__create_new__">+ Create new workspace</option>
          </select>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto p-3">
          <div className="space-y-1">
            <div className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Configuration
            </div>
            {renderLinks(PRIMARY_NAV)}
            <Link
              href="/onboarding/business-setup"
              className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-brand-700 hover:bg-brand-50"
            >
              <Sparkles className="h-4 w-4 shrink-0" />
              Setup Wizard
            </Link>
          </div>

          <div className="space-y-1">
            <div className="px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Settings
            </div>
            {renderLinks(SETTINGS_NAV)}
          </div>

          {isSuperAdmin ? (
            <div className="space-y-1 border-t border-slate-100 pt-3">
              <div className="px-3 text-[11px] font-semibold uppercase tracking-wider text-amber-600">
                Platform Admin
              </div>
              <Link
                href="/admin/review-queue"
                className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium text-amber-800 hover:bg-amber-50"
              >
                <ShieldCheck className="h-4 w-4 shrink-0" />
                Admin Portal
              </Link>
            </div>
          ) : null}
        </nav>

        <div className="border-t border-slate-200 p-4">
          <div className="truncate text-xs font-medium text-slate-900">{user.full_name}</div>
          <div className="truncate text-[11px] text-slate-500">{user.email}</div>
          <button
            type="button"
            onClick={handleLogout}
            className="mt-3 inline-flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      <div className="flex flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-4 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen((prev) => !prev)}
              aria-label="Toggle navigation"
              className="rounded-lg border border-slate-200 p-2 text-slate-600 lg:hidden"
            >
              {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
            <div>
              <div className="text-sm font-semibold text-slate-900">
                {activeWorkspace?.name || "Loading workspace..."}
              </div>
              {activeWorkspace?.current_user_role ? (
                <div className="text-xs text-slate-500">
                  Role:{" "}
                  <span className="font-medium capitalize text-brand-700">
                    {activeWorkspace.current_user_role}
                  </span>
                </div>
              ) : null}
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Link
              href="/onboarding/create-workspace"
              className="hidden items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 sm:inline-flex"
            >
              <Plus className="h-3.5 w-3.5" />
              New Workspace
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 lg:hidden"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        </header>

        {mobileOpen ? (
          <div className="border-b border-slate-200 bg-white p-4 lg:hidden">
            <select
              value={activeWorkspace?.id || ""}
              onChange={handleWorkspaceChange}
              className="mb-3 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-xs font-medium text-slate-800"
            >
              {memberships.map((m) => (
                <option key={m.organization_id} value={m.organization_id}>
                  {m.organization_name} ({m.role})
                </option>
              ))}
              <option value="__create_new__">+ Create new workspace</option>
            </select>
            <nav className="space-y-1">
              {renderLinks([...PRIMARY_NAV, ...SETTINGS_NAV], () => setMobileOpen(false))}
            </nav>
          </div>
        ) : null}

        <main className="mx-auto w-full max-w-6xl flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
