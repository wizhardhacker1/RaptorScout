"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Settings = {
  enabled: boolean;
  fee_type: string;
  fee_flat_cents: number | null;
  fee_percent: number | null;
  grace_days: number;
  installment_count: number | null;
  venmo_handle: string;
  zelle_destination: string;
  summary: string;
  future_note: string;
  staff_role: string;
};

type Invoice = {
  id: string;
  email: string;
  status: string;
  amount_due_cents: number;
  due_at: string | null;
  payment_reference: string;
};

export default function AdminBillingPage() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [note, setNote] = useState("");

  async function loadInvoices(nextStatus = status, nextQuery = query) {
    const data = await api<{ invoices: Invoice[]; staff_role: string }>(
      `/api/admin/billing/invoices?status=${encodeURIComponent(nextStatus)}&q=${encodeURIComponent(nextQuery)}`,
    );
    setInvoices(data.invoices);
  }

  useEffect(() => {
    api<Settings>("/api/admin/billing/settings")
      .then(setSettings)
      .catch((err) => setNote(err instanceof Error ? err.message : "Unable to load billing"));
    api<{ invoices: Invoice[] }>("/api/admin/billing/invoices?status=&q=")
      .then((data) => setInvoices(data.invoices))
      .catch((err) => setNote(err instanceof Error ? err.message : "Unable to load invoices"));
  }, []);

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const feeType = String(form.get("fee_type") || "flat");
    await api("/api/admin/billing/settings", {
      method: "PUT",
      body: JSON.stringify({
        fee_type: feeType,
        fee_flat_cents: feeType === "flat" ? Math.round(Number(form.get("fee_flat") || 0) * 100) : null,
        fee_percent: feeType === "percent" ? Number(form.get("fee_percent") || 0) : null,
        grace_days: Number(form.get("grace_days") || 30),
        installment_count: Number(form.get("installment_count") || 0) || null,
        venmo_handle: String(form.get("venmo_handle") || ""),
        zelle_destination: String(form.get("zelle_destination") || ""),
      }),
    });
    setSettings(await api<Settings>("/api/admin/billing/settings"));
    setNote("Billing settings saved.");
  }

  async function act(path: string, body: object = {}) {
    await api(path, { method: "POST", body: JSON.stringify(body) });
    await loadInvoices();
  }

  return (
    <Shell>
      <h1 className="font-display text-4xl">Billing</h1>
      <div className="panel mt-6 p-5 space-y-2">
        <h2 className="text-xl">Pay-after-hire setup</h2>
        <p className="text-sm text-mute">{settings?.summary || "Load the current fee and payment details."}</p>
        {settings?.future_note && <p className="text-sm text-mute">{settings.future_note}</p>}
        <p className="text-sm text-mute">Set the fee, then add Venmo or Zelle so hired users know where to pay. Invoices are created after a hire.</p>
      </div>
      {settings?.staff_role === "admin" && (
        <form onSubmit={save} className="panel mt-6 p-4 grid grid-cols-2 gap-3">
          <label className="text-sm text-mute">Fee type
            <select name="fee_type" defaultValue={settings.fee_type || "flat"} className="mt-1 block w-full px-3 py-2">
              <option value="flat">Flat fee</option>
              <option value="percent">Percent of first-month salary</option>
            </select>
          </label>
          <label className="text-sm text-mute">Flat fee in dollars
            <input name="fee_flat" type="number" step="0.01" defaultValue={settings.fee_flat_cents ? settings.fee_flat_cents / 100 : ""} className="mt-1 block w-full px-3 py-2" />
          </label>
          <label className="text-sm text-mute">Percent of first-month salary
            <input name="fee_percent" type="number" defaultValue={settings.fee_percent || ""} className="mt-1 block w-full px-3 py-2" />
          </label>
          <label className="text-sm text-mute">Grace days
            <input name="grace_days" type="number" defaultValue={settings.grace_days || 30} className="mt-1 block w-full px-3 py-2" />
          </label>
          <label className="text-sm text-mute">Installments
            <input name="installment_count" type="number" placeholder="Optional" defaultValue={settings.installment_count || ""} className="mt-1 block w-full px-3 py-2" />
          </label>
          <label className="text-sm text-mute">Venmo handle
            <input name="venmo_handle" defaultValue={settings.venmo_handle} className="mt-1 block w-full px-3 py-2" />
          </label>
          <label className="text-sm text-mute col-span-2">Zelle email or phone
            <input name="zelle_destination" defaultValue={settings.zelle_destination} className="mt-1 block w-full px-3 py-2" />
          </label>
          <button className="col-span-2 rounded-full bg-ink text-bg py-2">Save billing settings</button>
        </form>
      )}
      {settings?.enabled && settings.staff_role === "admin" && (
        <button
          className="mt-4 text-sm underline"
          onClick={async () => {
            const result = await api<{ created: string[]; skipped_no_terms: string[] }>("/api/admin/billing/invoice-hired", { method: "POST", body: "{}" });
            setNote(`Created ${result.created.length} invoices. Skipped ${result.skipped_no_terms.length} hired users who never accepted terms.`);
            await loadInvoices();
          }}
        >
          Invoice hired users who accepted terms
        </button>
      )}
      <form
        className="mt-6 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          loadInvoices().catch((err) => setNote(err instanceof Error ? err.message : "Filter failed"));
        }}
      >
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="px-3 py-2">
          <option value="">All</option>
          <option value="outstanding">Outstanding</option>
          <option value="paid">Paid</option>
          <option value="overdue">Overdue</option>
        </select>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Invoice or email" className="auth-field" />
        <button className="auth-submit">Filter</button>
        <a className="underline self-center text-sm" href={`/api/admin/billing/invoices.csv?status=${encodeURIComponent(status)}&q=${encodeURIComponent(query)}`}>
          Export CSV
        </a>
      </form>
      {note && <p className="mt-3 text-sm">{note}</p>}
      <ul className="mt-6 space-y-3">
        {invoices.map((invoice) => (
          <li key={invoice.id} className="panel p-4 text-sm">
            <div>{invoice.email} · {invoice.status} · ${(invoice.amount_due_cents / 100).toFixed(2)}</div>
            <div className="text-mute">{invoice.id}{invoice.payment_reference ? ` · ${invoice.payment_reference}` : ""}</div>
            <div className="mt-2 flex flex-wrap gap-3">
              <button className="underline" onClick={() => act(`/api/admin/billing/invoices/${invoice.id}/paid`)}>Mark paid</button>
              <button className="underline" onClick={() => act(`/api/admin/billing/invoices/${invoice.id}/disputed`)}>Mark disputed</button>
              {settings?.staff_role === "admin" && (
                <>
                  <button className="underline" onClick={() => act(`/api/admin/billing/invoices/${invoice.id}/waive`)}>Waive</button>
                  <button
                    className="underline"
                    onClick={() => {
                      const raw = window.prompt("Discount in dollars");
                      if (!raw) return;
                      act(`/api/admin/billing/invoices/${invoice.id}/discount`, { discount_cents: Math.round(Number(raw) * 100) });
                    }}
                  >
                    Discount
                  </button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
    </Shell>
  );
}
