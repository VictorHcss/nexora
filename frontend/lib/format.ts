/** 5511999999999 -> +55 (11) 99999-9999. Falls back to +digits for other formats. */
export function formatPhone(digits: string): string {
  const d = digits.replace(/\D/g, "");
  if (d.startsWith("55") && (d.length === 12 || d.length === 13)) {
    const area = d.slice(2, 4);
    const rest = d.slice(4);
    const split = rest.length - 4;
    return `+55 (${area}) ${rest.slice(0, split)}-${rest.slice(split)}`;
  }
  return `+${d}`;
}

export const STATUS_LABELS: Record<string, string> = {
  received: "Recebida",
  accepted: "Enviando",
  sent: "Enviada",
  delivered: "Entregue",
  read: "Lida",
  failed: "Falhou",
};

export function formatTime(iso: string): string {
  return new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
