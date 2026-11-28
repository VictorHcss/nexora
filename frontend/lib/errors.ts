type ValidationIssue = { loc?: (string | number)[]; msg?: string };

const FIELD_LABELS: Record<string, string> = {
  email: "E-mail",
  password: "Senha",
  full_name: "Nome",
  company_name: "Empresa",
  company_slug: "Identificador",
  name: "Nome",
  description: "Descrição",
  role: "Papel",
};

/** Turns any backend error payload into a single human-readable message. */
export function parseApiError(status: number, body: unknown): string {
  if (body && typeof body === "object") {
    const b = body as { error?: { message?: string }; detail?: unknown };
    if (b.error?.message) return b.error.message;
    if (Array.isArray(b.detail) && b.detail.length > 0) {
      return (b.detail as ValidationIssue[])
        .map((issue) => {
          const field = String(issue.loc?.[issue.loc.length - 1] ?? "");
          const label = FIELD_LABELS[field] ?? field;
          return label ? `${label}: ${issue.msg ?? "inválido"}` : (issue.msg ?? "inválido");
        })
        .join(" · ");
    }
    if (typeof b.detail === "string") return b.detail;
  }
  if (status === 401) return "Sessão expirada. Entre novamente.";
  if (status === 403) return "Você não tem permissão para esta ação.";
  if (status >= 500) return "Erro no servidor. Tente novamente em instantes.";
  return `Erro inesperado (${status}).`;
}
