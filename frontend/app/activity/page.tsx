"use client";

import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Item = { id: string; action: string; detail: string; created_at: string; row_hash: string };

export default function ActivityPage() {
  const [action, setAction] = useState("");
  const [items, setItems] = useState<Item[]>([]);
  const [chain, setChain] = useState("");

  async function load(filter = action) {
    const data = await api<{ chain_ok: boolean; items: Item[] }>(`/api/activity?action=${encodeURIComponent(filter)}`);
    setItems(data.items);
    setChain(data.chain_ok ? "Hash chain verified" : "Hash chain mismatch");
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load("").catch(() => setItems([]));
  }, []);

  return (
    <Shell>
      <p className="text-mute text-sm">Audit</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Activity</h1>
      <div className="mt-6 flex gap-3">
        <input className="px-3 py-2" value={action} onChange={(e) => setAction(e.target.value)} placeholder="Filter by action" />
        <button className="rounded-full border border-raised px-4 py-2" onClick={() => load()}>Filter</button>
        <a className="rounded-full bg-ink text-bg px-4 py-2" href="/api/activity.csv">Export CSV</a>
      </div>
      <p className="mt-3 text-sm text-mute">{chain}</p>
      <div className="mt-6 space-y-2">
        {items.map((item) => (
          <div key={item.id} className="panel p-4 text-sm">
            <div>{item.action}</div>
            <div className="text-mute">{item.detail}</div>
          </div>
        ))}
      </div>
    </Shell>
  );
}
