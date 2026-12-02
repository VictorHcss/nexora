"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { Alert, Badge, Button, Card, Field } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { Widget } from "@/lib/types";

function parseOrigins(text: string): string[] {
  return text
    .split(/[\s,]+/)
    .map((o) => o.trim())
    .filter(Boolean);
}

export function WebChatSection() {
  const [widgets, setWidgets] = useState<Widget[] | null>(null);
  const [editing, setEditing] = useState<Widget | "new" | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    try {
      setWidgets(await api<Widget[]>("webchat/widgets"));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Falha ao carregar widgets.");
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  return (
    <Card
      title="Chat do site (WebChat)"
      actions={
        editing === null && (
          <Button variant="ghost" onClick={() => setEditing("new")}>
            Novo widget
          </Button>
        )
      }
    >
      <p className="mb-4 text-sm text-slate-500">
        Uma janela de chat para o site da sua empresa. O visitante conversa sem cadastro e a
        conversa aparece junto com as do WhatsApp.
      </p>
      <Alert>{error}</Alert>
      {editing !== null && (
        <WidgetForm
          current={editing === "new" ? null : editing}
          onDone={async () => {
            setEditing(null);
            await reload();
          }}
          onCancel={() => setEditing(null)}
        />
      )}
      {widgets?.length === 0 && editing === null && (
        <p className="text-sm text-slate-500">Nenhum widget criado ainda.</p>
      )}
      <ul className="space-y-4">
        {widgets?.map((w) => (
          <WidgetItem key={w.id} widget={w} onEdit={() => setEditing(w)} />
        ))}
      </ul>
    </Card>
  );
}

function WidgetItem({ widget: w, onEdit }: { widget: Widget; onEdit: () => void }) {
  const [copied, setCopied] = useState(false);
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  const snippet = `<script src="${origin}/widget.js" data-nexora-key="${w.public_key}" async></script>`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(snippet);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard unavailable: the snippet is still selectable */
    }
  }

  return (
    <li className="rounded-lg border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="h-3 w-3 rounded-full" style={{ background: w.accent_color }} />
          <span className="font-medium">{w.name}</span>
          <Badge tone={w.is_active ? "green" : "slate"}>{w.is_active ? "Ativo" : "Pausado"}</Badge>
        </div>
        <div className="flex gap-2">
          <a
            href={`/demo?key=${w.public_key}`}
            target="_blank"
            rel="noreferrer"
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
          >
            Testar na página demo
          </a>
          <Button variant="ghost" className="px-3 py-1.5" onClick={onEdit}>
            Editar
          </Button>
        </div>
      </div>
      <p className="mt-3 text-sm text-slate-500">
        Sites autorizados:{" "}
        {w.allowed_origins.length ? (
          w.allowed_origins.map((o) => (
            <code key={o} className="mr-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs">
              {o}
            </code>
          ))
        ) : (
          <span>nenhum (o chat só abre na página demo do Nexora)</span>
        )}
      </p>
      <div className="mt-3">
        <p className="mb-1 text-sm font-medium text-slate-700">
          Cole antes do <code>&lt;/body&gt;</code> do site:
        </p>
        <div className="flex gap-2">
          <code className="block min-w-0 flex-1 overflow-x-auto whitespace-nowrap rounded-lg bg-slate-900 px-3 py-2 text-xs text-slate-100">
            {snippet}
          </code>
          <Button variant="ghost" className="shrink-0 px-3 py-1.5" onClick={copy}>
            {copied ? "Copiado" : "Copiar"}
          </Button>
        </div>
      </div>
    </li>
  );
}

function WidgetForm({
  current,
  onDone,
  onCancel,
}: {
  current: Widget | null;
  onDone: () => void;
  onCancel: () => void;
}) {
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setError("");
    setSaving(true);
    const body = JSON.stringify({
      name: form.get("name"),
      allowed_origins: parseOrigins(String(form.get("allowed_origins") ?? "")),
      greeting: form.get("greeting") || null,
      accent_color: form.get("accent_color"),
      is_active: form.get("is_active") === "on",
    });
    try {
      await api(current ? `webchat/widgets/${current.id}` : "webchat/widgets", {
        method: current ? "PUT" : "POST",
        body,
      });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao salvar.");
    } finally {
      setSaving(false);
    }
  }

  async function onDelete() {
    if (!current || !confirm(`Excluir o widget "${current.name}"? O chat deixa de funcionar no site.`)) return;
    try {
      await api(`webchat/widgets/${current.id}`, { method: "DELETE" });
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao excluir.");
    }
  }

  return (
    <form onSubmit={onSubmit} className="mb-6 grid gap-4 rounded-lg bg-slate-50 p-4 sm:grid-cols-2">
      <Field label="Nome" name="name" required minLength={2} maxLength={80} defaultValue={current?.name ?? "Site"} />
      <label className="block text-sm">
        <span className="mb-1 block font-medium text-slate-700">Cor</span>
        <input
          type="color"
          name="accent_color"
          defaultValue={current?.accent_color ?? "#3b54d9"}
          className="h-10 w-20 cursor-pointer rounded-lg border border-slate-300 bg-white"
        />
      </label>
      <label className="block text-sm sm:col-span-2">
        <span className="mb-1 block font-medium text-slate-700">
          Sites autorizados (um por linha, ex.: https://www.minhaloja.com.br)
        </span>
        <textarea
          name="allowed_origins"
          rows={3}
          defaultValue={current?.allowed_origins.join("\n") ?? ""}
          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-xs"
        />
        <span className="mt-1 block text-xs text-slate-500">
          O navegador só deixa estes sites exibirem o chat. A página demo do Nexora é sempre permitida.
        </span>
      </label>
      <label className="block text-sm sm:col-span-2">
        <span className="mb-1 block font-medium text-slate-700">Mensagem de boas-vindas</span>
        <input
          name="greeting"
          maxLength={300}
          defaultValue={current?.greeting ?? "Olá! Como podemos ajudar?"}
          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2"
        />
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" name="is_active" defaultChecked={current?.is_active ?? true} />
        Ativo
      </label>
      <div className="flex justify-end gap-2">
        {current && (
          <Button type="button" variant="danger" onClick={onDelete}>
            Excluir
          </Button>
        )}
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancelar
        </Button>
        <Button type="submit" disabled={saving}>
          {saving ? "Salvando…" : "Salvar"}
        </Button>
      </div>
      <div className="sm:col-span-2">
        <Alert>{error}</Alert>
      </div>
    </form>
  );
}
