"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert, AuthShell, Button, Field } from "@/components/ui";
import { parseApiError } from "@/lib/errors";

export default function RegisterPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setLoading(true);
    const form = new FormData(e.currentTarget);
    const res = await fetch("/api/session/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        company_name: form.get("company_name"),
        full_name: form.get("full_name"),
        email: form.get("email"),
        password: form.get("password"),
      }),
    });
    setLoading(false);
    if (res.ok) {
      router.replace("/dashboard");
      router.refresh();
      return;
    }
    setError(parseApiError(res.status, await res.json().catch(() => null)));
  }

  return (
    <AuthShell title="Cadastre sua empresa" subtitle="Crie o espaço da sua empresa e a conta de proprietário.">
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Nome da empresa" name="company_name" required minLength={2} />
        <Field label="Seu nome" name="full_name" autoComplete="name" required minLength={2} />
        <Field label="E-mail" name="email" type="email" autoComplete="email" required />
        <Field label="Senha" name="password" type="password" autoComplete="new-password" required minLength={8} />
        <Alert>{error}</Alert>
        <Button type="submit" disabled={loading} className="w-full">
          {loading ? "Criando…" : "Criar conta"}
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        Já tem conta?{" "}
        <Link href="/login" className="font-medium text-brand-600 hover:underline">
          Entrar
        </Link>
      </p>
    </AuthShell>
  );
}
