"use client";

import { use, useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { parseApiError } from "@/lib/errors";

type Config = { name: string; greeting: string | null; accent_color: string };
type VisitorMessage = {
  id: string;
  direction: "inbound" | "outbound";
  sender_type: "customer" | "agent" | "bot";
  body: string | null;
  occurred_at: string;
};

const POLL_MS = 3000;
const storageKey = (key: string) => `nexora_visitor_${key}`;

function readToken(key: string): string | null {
  try {
    return localStorage.getItem(storageKey(key));
  } catch {
    return null; // storage blocked (e.g. third-party iframe in strict mode): session lasts the page
  }
}

function writeToken(key: string, token: string | null) {
  try {
    if (token) localStorage.setItem(storageKey(key), token);
    else localStorage.removeItem(storageKey(key));
  } catch {
    /* ignore */
  }
}

export default function WidgetPage({ params }: { params: Promise<{ key: string }> }) {
  const { key } = use(params);
  const [config, setConfig] = useState<Config | null | "unavailable">(null);
  const [token, setToken] = useState<string | null>(null);
  const [messages, setMessages] = useState<VisitorMessage[]>([]);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setToken(readToken(key));
    fetch(`/api/webchat/public/${encodeURIComponent(key)}/config`)
      .then(async (r) => setConfig(r.ok ? await r.json() : "unavailable"))
      .catch(() => setConfig("unavailable"));
  }, [key]);

  const call = useCallback(
    async <T,>(path: string, init: RequestInit = {}, auth = true): Promise<T> => {
      const res = await fetch(`/api/webchat/${path}`, {
        ...init,
        headers: {
          "Content-Type": "application/json",
          ...(auth && token ? { "x-visitor-token": token } : {}),
        },
      });
      const body = await res.json().catch(() => null);
      if (res.status === 401 && auth) {
        writeToken(key, null); // session ended (widget disabled or token expired)
        setToken(null);
      }
      if (!res.ok) throw new Error(parseApiError(res.status, body));
      return body as T;
    },
    [key, token],
  );

  const poll = useCallback(async () => {
    if (!token) return;
    try {
      setMessages(await call<VisitorMessage[]>("visitor/messages"));
    } catch {
      /* transient; next poll retries */
    }
  }, [call, token]);

  useEffect(() => {
    void poll();
    const timer = setInterval(() => void poll(), POLL_MS);
    return () => clearInterval(timer);
  }, [poll]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length]);

  async function start(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const name = String(new FormData(e.currentTarget).get("name") ?? "").trim();
    setError("");
    try {
      const session = await call<{ token: string }>(
        `public/${encodeURIComponent(key)}/sessions`,
        { method: "POST", body: JSON.stringify({ name: name || null }) },
        false,
      );
      writeToken(key, session.token);
      setToken(session.token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível iniciar o chat.");
    }
  }

  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formEl = e.currentTarget;
    const body = String(new FormData(formEl).get("body") ?? "").trim();
    if (!body) return;
    setError("");
    setSending(true);
    try {
      await call("visitor/messages", { method: "POST", body: JSON.stringify({ body }) });
      formEl.reset();
      await poll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falha ao enviar.");
    } finally {
      setSending(false);
    }
  }

  if (config === null) return <Shell color="#3b54d9" title="Carregando…" />;
  if (config === "unavailable") {
    return (
      <Shell color="#64748b" title="Chat indisponível">
        <p className="m-auto p-6 text-center text-sm text-slate-500">
          Este chat não está disponível no momento.
        </p>
      </Shell>
    );
  }

  return (
    <Shell color={config.accent_color} title={config.name}>
      <div className="flex-1 space-y-2 overflow-y-auto p-4">
        {config.greeting && <Bubble mine={false} color={config.accent_color} text={config.greeting} />}
        {messages.map((m) => (
          <Bubble
            key={m.id}
            mine={m.direction === "inbound"}
            color={config.accent_color}
            text={m.body ?? ""}
            time={m.occurred_at}
          />
        ))}
        <div ref={bottomRef} />
      </div>
      {error && <p className="px-4 pb-2 text-xs text-red-600">{error}</p>}
      {token ? (
        // Distinct keys: otherwise React reuses the <input> and the typed name leaks into the
        // message box.
        <form key="send" onSubmit={send} className="flex gap-2 border-t border-slate-200 p-3">
          <input
            name="body"
            maxLength={2000}
            autoComplete="off"
            placeholder="Digite sua mensagem…"
            aria-label="Mensagem"
            className="min-w-0 flex-1 rounded-full border border-slate-300 px-4 py-2 text-sm outline-none focus:border-slate-400"
          />
          <button
            type="submit"
            disabled={sending}
            className="rounded-full px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            style={{ background: config.accent_color }}
          >
            Enviar
          </button>
        </form>
      ) : (
        <form key="start" onSubmit={start} className="space-y-2 border-t border-slate-200 p-3">
          <input
            name="name"
            maxLength={80}
            placeholder="Seu nome (opcional)"
            aria-label="Seu nome"
            className="w-full rounded-full border border-slate-300 px-4 py-2 text-sm outline-none"
          />
          <button
            type="submit"
            className="w-full rounded-full px-4 py-2 text-sm font-medium text-white"
            style={{ background: config.accent_color }}
          >
            Iniciar conversa
          </button>
        </form>
      )}
      <p className="pb-2 text-center text-[10px] text-slate-400">Atendimento por Nexora</p>
    </Shell>
  );
}

function Shell({ color, title, children }: { color: string; title: string; children?: React.ReactNode }) {
  return (
    <div className="flex h-screen flex-col bg-white">
      <header className="px-4 py-3 text-white" style={{ background: color }}>
        <p className="font-semibold">{title}</p>
        <p className="text-xs opacity-80">Normalmente respondemos em poucos minutos</p>
      </header>
      {children}
    </div>
  );
}

function Bubble({ mine, color, text, time }: { mine: boolean; color: string; text: string; time?: string }) {
  return (
    <div className={`flex ${mine ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[80%] rounded-2xl px-3.5 py-2 text-sm ${mine ? "text-white" : "bg-slate-100 text-slate-800"}`}
        style={mine ? { background: color } : undefined}
      >
        <p className="whitespace-pre-wrap break-words">{text}</p>
        {time && (
          <p className={`mt-1 text-[10px] ${mine ? "text-white/70" : "text-slate-400"}`}>
            {new Date(time).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}
          </p>
        )}
      </div>
    </div>
  );
}
