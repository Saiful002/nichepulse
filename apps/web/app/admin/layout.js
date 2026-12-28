"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ArrowLeft, Database, FolderTree, Inbox, Loader2, ShieldCheck, Tag } from "lucide-react";
import { useAuth } from "../../contexts/auth-context";

const ADMIN_NAV = [
  { href: "/admin/review-queue", label: "Review Queue", icon: Inbox },
  { href: "/admin/industries", label: "Industries", icon: FolderTree },
  { href: "/admin/brands", label: "Brand Directory", icon: Tag },
  { href: "/admin/sources", label: "Source Governance", icon: Database },
];

export default function AdminLayout({ children }) {
  const router = useRouter();
  const pathname = usePathname();
  const { user, loading } = useAuth();

  useEffect(() => {
    if (!loading && (!user || user.platform_role !== "super_admin")) {
      router.replace("/dashboard");
    }
  }, [loading, user, router]);

  if (loading || !user || user.platform_role !== "super_admin") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <Loader2 className="h-6 w-6 animate-spin text-brand-700" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="hidden w-60 flex-col border-r border-slate-200 bg-slate-900 text-slate-200 md:flex">
        <div className="flex h-16 items-center gap-2 border-b border-slate-800 px-5">
          <ShieldCheck className="h-5 w-5 text-brand-500" />
          <span className="text-sm font-semibold text-white">Platform Admin</span>
        </div>
        <nav className="flex-1 space-y-1 p-3">
          {ADMIN_NAV.map((item) => {
            const Icon = item.icon;
            const active = pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium ${
                  active ? "bg-brand-700 text-white" : "text-slate-300 hover:bg-slate-800"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-slate-800 p-4">
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Workspace
          </Link>
        </div>
      </aside>
      <main className="mx-auto w-full max-w-6xl flex-1 p-6">{children}</main>
    </div>
  );
}
