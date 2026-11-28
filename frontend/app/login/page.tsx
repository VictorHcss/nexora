"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert, AuthShell, Button, Field } from "@/components/ui";
import { parseApiError } from "@/lib/errors";

type TenantChoice = { slug: string; name: string };

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [tenants, setTenants] = useState<TenantChoice[]>([]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setLoading(true);
    const form = new FormData(e.currentTarget);
    const res = await fetch("/api/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: form.get("email"),
        password: form.get("password"),
        tenant_slug: form.get("tenant_slug") || null,
      }),
    });
    setLoading(false);
    if (res.ok) {
      router.replace("/dashboard");
      router.refresh();
      return;
    }
    const body = await res.json().catch(() => null);
    if (res.status === 409 && body?.error?.tenants) {
      setTenants(body.error.tenants);
      setError("Sua conta pertence a mais de uma empresa. Escolha qual acessar.");
      return;
    }
    setError(parseApiError(res.status, body));
  }

  return (
    <AuthShell title="Entrar" subtitle="Acesse a central de atendimento da sua empresa.">
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="E-mail" name="email" type="email" autoComplete="email" required />
        <Field label="Senha" name="password" type="password" autoComplete="current-password" required />
        {tenants.length > 0 && (
          <label className="block text-sm">
            <span className="mb-1 block font-medium text-slate-700">Empresa</span>
            <select name="tenant_slug" className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2">
              {tenants.map((t) => (
                <option key={t.slug} value={t.slug}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
        )}
        <Alert>{error}</Alert>
        <Button type="submit" disabled={loading} className="w-full">
          {loading ? "Entrando…" : "Entrar"}
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        Ainda não tem conta?{" "}
        <Link href="/register" className="font-medium text-brand-600 hover:underline">
          Cadastre sua empresa
        </Link>
      </p>
    </AuthShell>
  );
}
