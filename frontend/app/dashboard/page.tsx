import { cookies } from "next/headers";

import { Badge, Card } from "@/components/ui";
import { requireMe } from "@/lib/server";
import { SESSION_COOKIE, backendUrl } from "@/lib/session";
import type { Conversation, Department, Member } from "@/lib/types";

async function load<T>(path: string): Promise<T> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  const res = await fetch(backendUrl(path), {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Failed to load ${path}: ${res.status}`);
  return res.json() as Promise<T>;
}

const ROADMAP = [
  { phase: "Fase 1", title: "Fundação: empresas, usuários, departamentos", done: true },
  { phase: "Fase 2", title: "Integração WhatsApp (API oficial)", done: true },
  { phase: "Fase 3", title: "Central de conversas multicanal + WebChat", done: true },
  { phase: "Fase 4", title: "Interpretação com Google Gemini", done: false },
  { phase: "Fase 5", title: "Tickets e encaminhamento", done: false },
];

export default async function DashboardHome() {
  const me = await requireMe();
  const [departments, members, openConversations] = await Promise.all([
    load<Department[]>("departments"),
    load<Member[]>("users"),
    load<Conversation[]>("conversations?status=open&limit=200"),
  ]);
  const activeDepartments = departments.filter((d) => d.is_active).length;
  const activeMembers = members.filter((m) => m.is_active).length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Olá, {me.user.full_name.split(" ")[0]}</h1>
        <p className="text-sm text-slate-500">
          Espaço <span className="font-mono">{me.tenant.slug}</span> de {me.tenant.name}.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Departamentos ativos" value={activeDepartments} />
        <Stat label="Usuários ativos" value={activeMembers} />
        <Stat
          label="Conversas abertas"
          value={openConversations.length >= 200 ? "200+" : openConversations.length}
        />
        <Stat label="Tickets pendentes" value="—" hint="Disponível na Fase 5" />
      </div>

      <Card title="Roteiro do MVP">
        <ul className="divide-y divide-slate-100">
          {ROADMAP.map((item) => (
            <li key={item.phase} className="flex items-center justify-between py-2.5 text-sm">
              <span>
                <span className="mr-3 font-mono text-xs text-slate-400">{item.phase}</span>
                {item.title}
              </span>
              <Badge tone={item.done ? "green" : "slate"}>{item.done ? "Concluída" : "Planejada"}</Badge>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: number | string; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-2 text-3xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-400">{hint}</p>}
    </div>
  );
}
