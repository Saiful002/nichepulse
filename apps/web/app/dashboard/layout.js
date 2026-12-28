"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Building2,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  Plus,
  Shield,
  User,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../../contexts/auth-context";
import { useWorkspace } from "../../contexts/workspace-context";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/dashboard/settings/profile", label: "Profile", icon: User },
  { href: "/dashboard/settings/workspace", label: "Workspace", icon: Building2 },
  { href: "/dashboard/settings/team", label: "Team", icon: Users },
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

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 flex-col border-r border-slate-200 bg-white lg:flex">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-200 px-5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-700 text-white">
            <Activity className="h-4 w-4" />
          </div>
          <span className="text-base font-semibold text-slate-900">NichePulse</span>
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

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-brand-50 text-brand-800"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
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

      {/* Main Content */}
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
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </div>
        ) : null}

        <main className="mx-auto w-full max-w-5xl flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
