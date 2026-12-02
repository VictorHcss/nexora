"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { useMe } from "@/components/me-context";
import { Alert, Badge, Button, Card } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { STATUS_LABELS, formatPhone, formatTime } from "@/lib/format";
import {
  CHANNEL_LABELS,
  can,
  type ChatMessage,
  type Conversation,
  type Member,
} from "@/lib/types";

const POLL_MS = 4000;

type Filter = "open" | "mine" | "closed";
const FILTERS: { id: Filter; label: string }[] = [
  { id: "open", label: "Abertas" },
  { id: "mine", label: "Minhas" },
  { id: "closed", label: "Encerradas" },
];

function query(filter: Filter) {
  if (filter === "mine") return "conversations?status=open&mine=true";
  return `conversations?status=${filter}`;
}

function title(c: Conversation) {
  if (c.customer.name) return c.customer.name;
  return c.channel === "whatsapp" ? formatPhone(c.contact) : c.contact;
}

export default function ConversationsPage() {
  const me = useMe();
  const canSend = can(me, "messages:send");
  const [filter, setFilter] = useState<Filter>("open");
  const [list, setList] = useState<Conversation[] | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selected, setSelected] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [error, setError] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  const refresh = useCallback(async () => {
    try {
      setList(await api<Conversation[]>(query(filter)));
      if (selectedId) {
        const [conv, msgs] = await Promise.all([
          api<Conversation>(`conversations/${selectedId}`),
          api<ChatMessage[]>(`conversations/${selectedId}/messages`),
        ]);
        setSelected(conv);
        setMessages(msgs);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Falha ao carregar conversas.");
    }
  }, [filter, selectedId]);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), POLL_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  useEffect(() => {
    api<Member[]>("users")
      .then((all) => setMembers(all.filter((m) => m.is_active)))
      .catch(() => setMembers([]));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length, selectedId]);

  async function run(action: () => Promise<unknown>) {
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Algo deu errado.");
    }
    await refresh();
  }

  function select(id: string) {
    setSelectedId(id);
    setSelected(null);
    setMessages([]);
  }

  async function onReply(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formEl = e.currentTarget;
    const body = String(new FormData(formEl).get("body") ?? "").trim();
    if (!selectedId || !body) return;
    await run(async () => {
      await api(`conversations/${selectedId}/messages`, { method: "POST", body: JSON.stringify({ body }) });
      formEl.reset();
    });
  }

  const assign = (membershipId: string | null) =>
    run(() =>
      api(`conversations/${selectedId}/assign`, {
        method: "POST",
        body: JSON.stringify({ membership_id: membershipId }),
      }),
    );

  const memberName = (id: string | null) =>
    members.find((m) => m.membership_id === id)?.full_name ?? "outro atendente";
  const myMembership = members.find((m) => m.user_id === me.user.id)?.membership_id ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Conversas</h1>
          <p className="text-sm text-slate-500">WhatsApp e chat do site, numa só caixa de entrada.</p>
        </div>
        {canSend && <NewWhatsApp onStarted={(id) => { setFilter("open"); select(id); }} />}
      </div>
      <Alert>{error}</Alert>

      <Card>
        <div className="grid min-h-[480px] gap-4 md:grid-cols-[300px_1fr]">
          <aside className="min-w-0 space-y-3 border-slate-100 md:border-r md:pr-4">
            <div className="flex gap-1">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  onClick={() => setFilter(f.id)}
                  className={`rounded-lg px-3 py-1.5 text-sm transition ${
                    filter === f.id ? "bg-brand-50 font-medium text-brand-700" : "text-slate-600 hover:bg-slate-100"
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>
            {list === null ? (
              <p className="text-sm text-slate-500">Carregando…</p>
            ) : list.length === 0 ? (
              <p className="text-sm text-slate-500">
                Nenhuma conversa aqui. Mensagens do WhatsApp e do chat do site aparecem nesta lista.
              </p>
            ) : (
              <ul className="space-y-1">
                {list.map((c) => (
                  <li key={c.id}>
                    <button
                      onClick={() => select(c.id)}
                      className={`w-full rounded-lg px-3 py-2 text-left transition ${
                        selectedId === c.id ? "bg-brand-50" : "hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="truncate text-sm font-medium">{title(c)}</span>
                        <span className="shrink-0 text-xs text-slate-400">{formatTime(c.last_message_at)}</span>
                      </div>
                      <div className="mt-0.5 flex items-center gap-2">
                        <ChannelBadge channel={c.channel} />
                        <p className="truncate text-xs text-slate-500">{c.last_message_preview ?? "—"}</p>
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </aside>

          <section className="flex min-w-0 flex-col">
            {!selectedId ? (
              <p className="m-auto text-sm text-slate-400">Selecione uma conversa.</p>
            ) : !selected ? (
              <p className="m-auto text-sm text-slate-400">Carregando…</p>
            ) : (
              <>
                <header className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-3">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 font-medium">
                      {title(selected)} <ChannelBadge channel={selected.channel} />
                    </p>
                    <p className="text-xs text-slate-500">
                      {selected.channel === "whatsapp" ? formatPhone(selected.contact) : "Visitante do site"}
                      {" · "}
                      {selected.status === "closed"
                        ? "Encerrada"
                        : selected.mode === "human"
                          ? `Em atendimento por ${
                              selected.assigned_membership_id === myMembership
                                ? "você"
                                : memberName(selected.assigned_membership_id)
                            }`
                          : "Aguardando atendimento"}
                    </p>
                  </div>
                  {canSend && selected.status === "open" && (
                    <div className="flex flex-wrap items-center gap-2">
                      {selected.assigned_membership_id !== myMembership && myMembership && (
                        <Button variant="ghost" className="px-3 py-1.5" onClick={() => assign(myMembership)}>
                          Assumir
                        </Button>
                      )}
                      <select
                        aria-label="Transferir para"
                        value=""
                        onChange={(e) => e.target.value && assign(e.target.value)}
                        className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm"
                      >
                        <option value="">Transferir…</option>
                        {members
                          .filter((m) => m.membership_id !== selected.assigned_membership_id)
                          .map((m) => (
                            <option key={m.membership_id} value={m.membership_id}>
                              {m.full_name}
                            </option>
                          ))}
                      </select>
                      {selected.mode === "human" && (
                        <Button variant="ghost" className="px-3 py-1.5" onClick={() => assign(null)}>
                          Devolver à automação
                        </Button>
                      )}
                      <Button
                        variant="danger"
                        className="px-3 py-1.5"
                        onClick={() => run(() => api(`conversations/${selected.id}/close`, { method: "POST" }))}
                      >
                        Encerrar
                      </Button>
                    </div>
                  )}
                </header>
                <div className="flex-1 space-y-2 overflow-y-auto py-4" style={{ maxHeight: 460 }}>
                  {messages.map((m) => (
                    <Bubble key={m.id} message={m} />
                  ))}
                  <div ref={bottomRef} />
                </div>
                {canSend && selected.status === "open" && (
                  <form onSubmit={onReply} className="flex gap-2 border-t border-slate-100 pt-3">
                    <input
                      name="body"
                      maxLength={4096}
                      autoComplete="off"
                      placeholder="Escreva uma resposta…"
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                    <Button type="submit">Enviar</Button>
                  </form>
                )}
              </>
            )}
          </section>
        </div>
      </Card>
    </div>
  );
}

function ChannelBadge({ channel }: { channel: Conversation["channel"] }) {
  return <Badge tone={channel === "whatsapp" ? "green" : "brand"}>{CHANNEL_LABELS[channel]}</Badge>;
}

function Bubble({ message: m }: { message: ChatMessage }) {
  const out = m.direction === "outbound";
  return (
    <div className={`flex ${out ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[75%] rounded-2xl px-3.5 py-2 text-sm ${
          out ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-800"
        } ${m.status === "failed" ? "ring-2 ring-red-300" : ""}`}
      >
        <p className="whitespace-pre-wrap break-words">{m.body ?? `[${m.message_type}]`}</p>
        <p className={`mt-1 text-[11px] ${out ? "text-brand-100" : "text-slate-400"}`}>
          {formatTime(m.occurred_at)}
          {out && ` · ${STATUS_LABELS[m.status] ?? m.status}`}
        </p>
        {m.error && <p className="mt-1 text-[11px] text-red-200">{m.error}</p>}
      </div>
    </div>
  );
}

function NewWhatsApp({ onStarted }: { onStarted: (conversationId: string) => void }) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setError("");
    try {
      const conv = await api<Conversation>("conversations/whatsapp", {
        method: "POST",
        body: JSON.stringify({ to: form.get("to"), body: form.get("body") }),
      });
      setOpen(false);
      onStarted(conv.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao enviar.");
    }
  }

  if (!open) {
    return (
      <Button variant="ghost" onClick={() => setOpen(true)}>
        Nova conversa no WhatsApp
      </Button>
    );
  }
  return (
    <form onSubmit={onSubmit} className="flex w-full flex-wrap items-start gap-2 sm:w-auto">
      <input name="to" required placeholder="5511999999999" className="w-40 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
      <input name="body" required placeholder="Mensagem" className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm sm:w-64" />
      <Button type="submit">Enviar</Button>
      <Button type="button" variant="ghost" onClick={() => setOpen(false)}>
        Cancelar
      </Button>
      {error && <p className="w-full text-sm text-red-600">{error}</p>}
    </form>
  );
}
