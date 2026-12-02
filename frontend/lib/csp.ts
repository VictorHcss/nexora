/**
 * frame-ancestors for the embedded chat iframe: the browser itself refuses to render the
 * widget inside any site that is not on the widget's allow-list (plus Nexora's own demo page).
 */
export function frameAncestors(allowedOrigins: string[]): string {
  const safe = allowedOrigins.filter((o) => /^https?:\/\/[a-z0-9.-]+(:\d+)?$/i.test(o));
  return `frame-ancestors ${["'self'", ...safe].join(" ")}`;
}
