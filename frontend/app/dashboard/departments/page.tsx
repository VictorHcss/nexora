"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { useMe } from "@/components/me-context";
import { Alert, Badge, Button, Card, Field } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { can, type Department } from "@/lib/types";

export default function DepartmentsPage() {
  const me = useMe();
  const canManage = can(me, "departments:manage");
  const [items, setItems] = useState<Department[] | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    try {
      setItems(await api<Department[]>("departments"));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Falha ao carregar departamentos.");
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
      await api("departments", {
        method: "POST",
        body: JSON.stringify({ name: form.get("name"), description: form.get("description") || null }),
      });
      formEl.reset();
    });
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Departamentos</h1>
        <p className="text-sm text-slate-500">
          Para onde a IA encaminhará as solicitações dos clientes nas próximas fases.
        </p>
      </div>

      <Alert>{error}</Alert>

      {canManage && (
        <Card title="Novo departamento">
          <form onSubmit={onCreate} className="grid gap-4 sm:grid-cols-[1fr_2fr_auto] sm:items-end">
            <Field label="Nome" name="name" required minLength={2} maxLength={80} />
            <Field label="Descrição" name="description" maxLength={500} />
            <Button type="submit">Adicionar</Button>
          </form>
        </Card>
      )}

      <Card>
        {items === null ? (
          <p className="text-sm text-slate-500">Carregando…</p>
        ) : items.length === 0 ? (
          <p className="text-sm text-slate-500">Nenhum departamento cadastrado.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {items.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <p className="font-medium">
                    {d.name} {!d.is_active && <Badge>Inativo</Badge>}
                  </p>
                  {d.description && <p className="text-sm text-slate-500">{d.description}</p>}
                </div>
                {canManage && (
                  <div className="flex gap-2">
                    <Button
                      variant="ghost"
                      onClick={() =>
                        run(() =>
                          api(`departments/${d.id}`, {
                            method: "PATCH",
                            body: JSON.stringify({ is_active: !d.is_active }),
                          }),
                        )
                      }
                    >
                      {d.is_active ? "Desativar" : "Ativar"}
                    </Button>
                    <Button
                      variant="danger"
                      onClick={() => {
                        if (confirm(`Excluir o departamento "${d.name}"?`)) {
                          void run(() => api(`departments/${d.id}`, { method: "DELETE" }));
                        }
                      }}
                    >
                      Excluir
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
