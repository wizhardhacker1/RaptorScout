"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Invoice = {
  id: string;
  status: string;
  amount_due_cents: number;
  due_at: string | null;
  installment_count: number | null;
  installment_cents: number | null;
  venmo_handle: string;
  venmo_link: string;
  venmo_qr_svg: string;
  zelle_destination: string;
  zelle_memo: string;
  payment_reference: string;
};

type BillingHome = {
  terms: { enabled: boolean; summary: string; future_note: string };
  accepted: boolean;
  warning: string;
  invoices: Invoice[];
};

export default function BillingPage() {
  const [data, setData] = useState<BillingHome | null>(null);
  const [error, setError] = useState("");

  async function load() {
    setData(await api<BillingHome>("/api/billing"));
  }

  useEffect(() => {
    api<BillingHome>("/api/billing")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load billing"));
  }, []);

  async function accept() {
    await api("/api/billing/terms/accept", { method: "POST" });
    await load();
  }

  async function sent(e: FormEvent<HTMLFormElement>, id: string) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    await api(`/api/billing/invoices/${id}/sent`, {
      method: "POST",
      body: JSON.stringify({ reference: String(form.get("reference") || "") }),
    });
    await load();
  }

  return (
    <Shell>
      <h1 className="font-display text-4xl">Billing</h1>
      <div className="panel mt-6 p-5 space-y-2">
        <h2 className="text-xl">Pay after you are hired</h2>
        <p className="text-sm text-mute">
          {data?.terms.enabled
            ? data.terms.summary
            : "Billing is off. You will not be invoiced unless the operator turns it on and you accept the terms."}
        </p>
        {data?.terms.future_note && <p className="text-sm text-mute">{data.terms.future_note}</p>}
        <p className="text-sm text-mute">An invoice appears only after a hire is recorded. Pay with the Venmo or Zelle details on that invoice, then mark the payment as sent.</p>
      </div>
      {data?.warning && <p className="mt-3 text-sm">{data.warning}</p>}
      {data?.terms.enabled && !data.accepted && (
        <button onClick={accept} className="mt-4 rounded-full bg-ink text-bg px-4 py-2 text-sm">
          Accept billing terms
        </button>
      )}
      <ul className="mt-8 space-y-4">
        {data?.invoices.map((invoice) => (
          <li key={invoice.id} className="panel p-4 space-y-2">
            <div className="font-medium">Invoice {invoice.id}</div>
            <div className="text-sm text-mute">
              ${(invoice.amount_due_cents / 100).toFixed(2)} · {invoice.status}
              {invoice.due_at ? ` · due ${invoice.due_at}` : ""}
              {invoice.installment_count ? ` · ${invoice.installment_count} installments of $${((invoice.installment_cents || 0) / 100).toFixed(2)}` : ""}
            </div>
            {invoice.venmo_handle && (
              <p className="text-sm">
                Venmo @{invoice.venmo_handle}: <a className="underline" href={invoice.venmo_link}>{invoice.venmo_link}</a>
              </p>
            )}
            {invoice.venmo_qr_svg && (
              <img
                className="w-40 h-40 bg-white p-2"
                alt=""
                src={`data:image/svg+xml;utf8,${encodeURIComponent(invoice.venmo_qr_svg)}`}
              />
            )}
            {invoice.status === "needs_salary" && (
              <form
                className="flex gap-2"
                onSubmit={async (e) => {
                  e.preventDefault();
                  const form = new FormData(e.currentTarget);
                  await api(`/api/billing/invoices/${invoice.id}/salary`, {
                    method: "POST",
                    body: JSON.stringify({ first_month_salary_cents: Math.round(Number(form.get("salary") || 0) * 100) }),
                  });
                  await load();
                }}
              >
                <input name="salary" type="number" min="1" required placeholder="First-month salary" className="auth-field" />
                <button className="auth-submit">Save salary</button>
              </form>
            )}
            {invoice.zelle_destination && (
              <p className="text-sm">Zelle {invoice.zelle_destination}. Memo: {invoice.zelle_memo}</p>
            )}
            {invoice.status !== "paid" && invoice.status !== "waived" && (
              <form onSubmit={(e) => sent(e, invoice.id)} className="flex gap-2">
                <input name="reference" placeholder="Optional payment reference" className="auth-field" defaultValue={invoice.payment_reference} />
                <button className="auth-submit">I sent payment</button>
              </form>
            )}
          </li>
        ))}
      </ul>
      {error && <p className="mt-4 text-sm">{error}</p>}
    </Shell>
  );
}
