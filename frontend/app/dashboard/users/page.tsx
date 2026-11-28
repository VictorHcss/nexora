"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { useMe } from "@/components/me-context";
import { Alert, Badge, Button, Card, Field } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { ROLE_LABELS, can, type Member, type Role } from "@/lib/types";

const ASSIGNABLE: Record<Role, Role[]> = { owner: ["admin", "agent"], admin: ["agent"], agent: [] };

export default function UsersPage() {
  const me = useMe();
  const canManage = can(me, "users:manage");
  const assignable = ASSIGNABLE[me.role];
  const [items, setItems] = useState<Member[] | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    try {
      setItems(await api<Member[]>("users"));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Falha ao carregar usuários.");
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
      await reload();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Algo deu errado.");
    }
  }

  async function onCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formEl = e.currentTarget;
    const form = new FormData(formEl);
    await run(async () => {
      await api("users", {
        method: "POST",
        body: JSON.stringify({
          full_name: form.get("full_name"),
          email: form.get("email"),
          password: form.get("password"),
          role: form.get("role"),
        }),
      });
      formEl.reset();
    });
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Usuários</h1>
        <p className="text-sm text-slate-500">Pessoas com acesso ao espaço de {me.tenant.name}.</p>
      </div>

      <Alert>{error}</Alert>

      {canManage && assignable.length > 0 && (
        <Card title="Novo usuário">
          <form onSubmit={onCreate} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_1fr_auto_auto] lg:items-end">
            <Field label="Nome" name="full_name" required minLength={2} />
            <Field label="E-mail" name="email" type="email" required />
            <Field label="Senha inicial" name="password" type="password" required minLength={8} autoComplete="new-password" />
            <label className="block text-sm">
              <span className="mb-1 block font-medium text-slate-700">Papel</span>
              <select name="role" defaultValue="agent" className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2">
                {assignable.map((r) => (
                  <option key={r} value={r}>
                    {ROLE_LABELS[r]}
                  </option>
                ))}
              </select>
            </label>
            <Button type="submit">Adicionar</Button>
          </form>
        </Card>
      )}

      <Card>
        {items === null ? (
          <p className="text-sm text-slate-500">Carregando…</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {items.map((m) => {
              const isSelf = m.user_id === me.user.id;
              const manageable = canManage && !isSelf && assignable.includes(m.role);
              return (
                <li key={m.membership_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div>
                    <p className="font-medium">
                      {m.full_name} {isSelf && <span className="text-xs text-slate-400">(você)</span>}
                    </p>
                    <p className="text-sm text-slate-500">{m.email}</p>
                  </div>
                  <div className="flex items-center gap-3">
                    <Badge tone="brand">{ROLE_LABELS[m.role]}</Badge>
                    {!m.is_active && <Badge>Inativo</Badge>}
                    {manageable && (
                      <Button
                        variant={m.is_active ? "danger" : "ghost"}
                        onClick={() =>
                          run(() =>
                            api(`users/${m.membership_id}`, {
                              method: "PATCH",
                              body: JSON.stringify({ is_active: !m.is_active }),
                            }),
                          )
                        }
                      >
                        {m.is_active ? "Desativar" : "Reativar"}
                      </Button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </div>
  );
}
