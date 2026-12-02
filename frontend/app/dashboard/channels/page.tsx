"use client";

import { useEffect, useState, type FormEvent } from "react";

import { useMe } from "@/components/me-context";
import { Alert, Badge, Button, Card, Field } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { formatPhone } from "@/lib/format";
import { PROVIDER_LABELS, can, type Provider, type WhatsAppIntegration } from "@/lib/types";

import { WebChatSection } from "@/components/webchat-section";

export default function ChannelsPage() {
  const me = useMe();
  if (!can(me, "channels:manage")) {
    return (
      <p className="text-sm text-slate-500">
        Apenas proprietários e administradores configuram os canais de atendimento.
      </p>
    );
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Canais</h1>
        <p className="text-sm text-slate-500">
          Por onde os clientes falam com a sua empresa. Todas as mensagens chegam em Conversas.
        </p>
      </div>
      <WhatsAppSection />
      <WebChatSection />
    </div>
  );
}

function WhatsAppSection() {
  const [integration, setIntegration] = useState<WhatsAppIntegration | null | undefined>(undefined);
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    api<WhatsAppIntegration>("whatsapp/integration")
      .then(setIntegration)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 404) setIntegration(null);
      });
  }, []);

  if (integration === undefined) return null;
  return integration === null || editing ? (
    <IntegrationForm
      current={integration}
      onSaved={(saved) => {
        setIntegration(saved);
        setEditing(false);
      }}
      onCancel={integration ? () => setEditing(false) : undefined}
    />
  ) : (
    <IntegrationSummary integration={integration} onEdit={() => setEditing(true)} />
  );
}

function IntegrationSummary({
  integration,
  onEdit,
}: {
  integration: WhatsAppIntegration;
  onEdit: () => void;
}) {
  return (
    <Card
      title="WhatsApp"
      actions={
        <Button variant="ghost" onClick={onEdit}>
          Editar
        </Button>
      }
    >
      <dl className="grid gap-4 text-sm sm:grid-cols-5">
        <Item label="Provedor">{PROVIDER_LABELS[integration.provider]}</Item>
        <Item label="Número">
          {integration.display_phone_number ? formatPhone(integration.display_phone_number) : "—"}
        </Item>
        <Item label="Phone number ID">
          <span className="font-mono">{integration.phone_number_id}</span>
        </Item>
        <Item label="Token">
          <span className="font-mono">{integration.access_token_hint}</span>
        </Item>
        <Item label="Status">
          <Badge tone={integration.is_active ? "green" : "slate"}>
            {integration.is_active ? "Ativo" : "Pausado"}
          </Badge>
        </Item>
      </dl>
      <WebhookHint integration={integration} />
    </Card>
  );
}

function Item({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-slate-500">{label}</dt>
      <dd className="mt-1 font-medium">{children}</dd>
    </div>
  );
}

function WebhookHint({ integration }: { integration: WhatsAppIntegration }) {
  const code = "rounded bg-white px-1.5 py-0.5 font-mono";
  return (
    <div className="mt-5 space-y-2 rounded-lg bg-slate-50 p-4 text-sm text-slate-600">
      <p className="font-medium text-slate-700">Webhook</p>
      {integration.provider === "meta" ? (
        <>
          <p>
            No app da Meta, em <em>WhatsApp → Configuração → Webhook</em>, use como URL de
            retorno a URL pública (HTTPS) do backend seguida de{" "}
            <code className={`${code} break-all`}>{integration.webhook_path}</code> e como token
            de verificação <code className={`${code} break-all`}>{integration.verify_token}</code>.
            Depois, assine o campo <code className={code}>messages</code>.
          </p>
        </>
      ) : (
        <p>
          Na aba <em>Webhooks</em> do número no painel da Datafy, cadastre a URL pública (HTTPS) do
          backend seguida de <code className={code}>{integration.webhook_path}</code> com o evento{" "}
          <code className={code}>messages</code>.
        </p>
      )}
      <p>
        Em desenvolvimento, exponha o backend com um túnel:{" "}
        <code className={code}>cloudflared tunnel --url http://localhost:8000</code>.
      </p>
    </div>
  );
}

function IntegrationForm({
  current,
  onSaved,
  onCancel,
}: {
  current: WhatsAppIntegration | null;
  onSaved: (i: WhatsAppIntegration) => void;
  onCancel?: () => void;
}) {
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [provider, setProvider] = useState<Provider>(current?.provider ?? "meta");
  const isMeta = provider === "meta";
  // Changing provider needs fresh credentials; otherwise blank keeps the stored ones.
  const needSecrets = !current || current.provider !== provider;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setError("");
    setSaving(true);
    try {
      onSaved(
        await api<WhatsAppIntegration>("whatsapp/integration", {
          method: "PUT",
          body: JSON.stringify({
            provider,
            phone_number_id: form.get("phone_number_id"),
            display_phone_number: form.get("display_phone_number") || null,
            access_token: form.get("access_token") || null,
            webhook_secret: form.get("webhook_secret") || null,
            is_active: form.get("is_active") === "on",
          }),
        }),
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao salvar.");
    } finally {
      setSaving(false);
    }
  }

  const keep = needSecrets ? undefined : "Deixe em branco para manter o atual";
  return (
    <Card title={current ? "WhatsApp · editar conexão" : "WhatsApp · conectar número"}>
      <div className="mb-4 flex flex-wrap gap-2">
        {(Object.keys(PROVIDER_LABELS) as Provider[]).map((p) => (
          <button
            key={p}
            type="button"
            onClick={() => setProvider(p)}
            className={`rounded-lg border px-3 py-1.5 text-sm transition ${
              provider === p
                ? "border-brand-500 bg-brand-50 font-medium text-brand-700"
                : "border-slate-300 text-slate-600 hover:bg-slate-50"
            }`}
          >
            {PROVIDER_LABELS[p]}
          </button>
        ))}
      </div>
      <p className="mb-4 text-sm text-slate-500">
        {isMeta ? (
          <>
            Grátis com o número de teste da Meta. Em{" "}
            <a className="text-brand-600 underline" href="https://developers.facebook.com/apps" target="_blank" rel="noreferrer">
              developers.facebook.com
            </a>
            , crie um app do tipo Empresa, adicione o produto WhatsApp e copie da página{" "}
            <em>Configuração da API</em> o <em>phone number ID</em> e o token de acesso. A chave
            secreta do app fica em <em>Configurações do app → Básico</em>.
          </>
        ) : (
          <>
            No painel da Datafy, abra o canal do número e copie o token <code>sk_live_…</code>, o{" "}
            <em>phone number ID</em> e o segredo do webhook <code>whsec_…</code>.
          </>
        )}{" "}
        Os segredos ficam criptografados e nunca mais são exibidos.
      </p>
      <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2">
        <Field
          label="Phone number ID"
          name="phone_number_id"
          required
          pattern="\d{5,64}"
          defaultValue={current?.phone_number_id}
        />
        <Field
          label="Número (com DDI e DDD)"
          name="display_phone_number"
          placeholder="5511988887777"
          defaultValue={current?.display_phone_number ?? ""}
        />
        <Field
          label={isMeta ? "Token de acesso" : "Token de acesso (sk_live_…)"}
          name="access_token"
          type="password"
          autoComplete="off"
          required={needSecrets}
          placeholder={keep}
        />
        <Field
          label={isMeta ? "Chave secreta do app (app secret)" : "Segredo do webhook (whsec_…)"}
          name="webhook_secret"
          type="password"
          autoComplete="off"
          required={needSecrets}
          placeholder={keep}
        />
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" name="is_active" defaultChecked={current?.is_active ?? true} />
          Ativo (receber e enviar mensagens)
        </label>
        <div className="flex justify-end gap-2 sm:col-span-2">
          {onCancel && (
            <Button type="button" variant="ghost" onClick={onCancel}>
              Cancelar
            </Button>
          )}
          <Button type="submit" disabled={saving}>
            {saving ? "Salvando…" : "Salvar"}
          </Button>
        </div>
        <div className="sm:col-span-2">
          <Alert>{error}</Alert>
        </div>
      </form>
    </Card>
  );
}
