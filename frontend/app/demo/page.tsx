import Script from "next/script";

export const metadata = { title: "Loja Demo — site de exemplo com o chat do Nexora" };

const PRODUCTS = [
  { name: "Cafeteira Italiana", price: "R$ 189,90" },
  { name: "Moedor Manual", price: "R$ 249,00" },
  { name: "Café Especial 500 g", price: "R$ 64,90" },
];

/**
 * A fake company site that embeds the widget exactly as a customer would.
 * /demo?key=wc_... — the key comes from Canais → Chat do site.
 */
export default async function DemoPage({ searchParams }: { searchParams: Promise<{ key?: string }> }) {
  const { key } = await searchParams;
  return (
    <div className="min-h-screen bg-amber-50 text-stone-800">
      <header className="border-b border-amber-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <span className="text-xl font-bold tracking-tight">☕ Loja Demo</span>
          <nav className="flex gap-6 text-sm text-stone-600">
            <span>Produtos</span>
            <span>Entregas</span>
            <span>Contato</span>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-6 py-12">
        <h1 className="text-3xl font-bold">Café bom, entregue em casa.</h1>
        <p className="mt-2 max-w-xl text-stone-600">
          Este é um site fictício. O botão no canto da tela é o chat do Nexora, instalado com uma
          única linha de código. Escreva algo e veja a mensagem chegar em <em>Conversas</em> no painel.
        </p>
        {!key && (
          <p className="mt-6 rounded-lg bg-white p-4 text-sm text-red-700">
            Abra esta página pelo botão &quot;Testar na página demo&quot; em Canais, ou adicione{" "}
            <code>?key=wc_…</code> à URL.
          </p>
        )}
        <div className="mt-10 grid gap-6 sm:grid-cols-3">
          {PRODUCTS.map((p) => (
            <div key={p.name} className="rounded-xl bg-white p-5 shadow-sm">
              <div className="mb-4 h-32 rounded-lg bg-amber-100" />
              <p className="font-medium">{p.name}</p>
              <p className="text-sm text-stone-500">{p.price}</p>
            </div>
          ))}
        </div>
      </main>
      {key && <Script src="/widget.js" data-nexora-key={key} strategy="afterInteractive" />}
    </div>
  );
}
