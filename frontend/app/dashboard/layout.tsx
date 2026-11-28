import type { ReactNode } from "react";

import { MeProvider } from "@/components/me-context";
import { Nav } from "@/components/nav";
import { requireMe } from "@/lib/server";
import { ROLE_LABELS } from "@/lib/types";

export default async function DashboardLayout({ children }: { children: ReactNode }) {
  const me = await requireMe();
  return (
    <MeProvider me={me}>
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-3">
          <div className="flex items-center gap-6">
            <span className="text-lg font-bold tracking-tight text-brand-700">Nexora</span>
            <Nav />
          </div>
          <div className="flex items-center gap-4 text-sm">
            <div className="text-right">
              <p className="font-medium">{me.user.full_name}</p>
              <p className="text-xs text-slate-500">
                {me.tenant.name} · {ROLE_LABELS[me.role]}
              </p>
            </div>
            {/* Plain link on purpose: logout is a full navigation that clears the cookie. */}
            <a href="/api/session/logout" className="text-slate-500 hover:text-slate-900">
              Sair
            </a>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
    </MeProvider>
  );
}
