"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Row = { id: string; source: string; slug: string };

export default function WatchlistPage() {
  const [rows, setRows] = useState<Row[]>([]);
  const [source, setSource] = useState("greenhouse");
  const [slug, setSlug] = useState("");

  async function load() {
    setRows(await api<Row[]>("/api/watchlist"));
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load().catch(() => setRows([]));
  }, []);

  async function add(e: FormEvent) {
    e.preventDefault();
    await api("/api/watchlist", { method: "POST", body: JSON.stringify({ source, slug }) });
    setSlug("");
    await load();
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Boards</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Company watchlist</h1>
      <form onSubmit={add} className="panel mt-8 p-6 flex gap-3">
        <select className="px-3 py-2" value={source} onChange={(e) => setSource(e.target.value)}>
          <option>greenhouse</option>
          <option>lever</option>
          <option>ashby</option>
          <option>smartrecruiters</option>
        </select>
        <input className="px-3 py-2 flex-1" value={slug} onChange={(e) => setSlug(e.target.value)} placeholder="Board slug" />
        <button className="rounded-full bg-ink text-bg px-4 py-2">Add</button>
      </form>
      <div className="mt-6 space-y-2">
        {rows.map((row) => (
          <div key={row.id} className="panel p-4">{row.source} / {row.slug}</div>
        ))}
      </div>
    </Shell>
  );
}
